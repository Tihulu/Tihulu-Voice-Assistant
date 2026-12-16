// SPDX-License-Identifier: AGPL-3.0-only
use crate::common::*;
use rusqlite::{functions::FunctionFlags, params, types::ValueRef, Connection, OpenFlags};
pub fn db_path() -> PathBuf {
    data().join("journal.sqlite3")
}
pub fn db(ro: bool) -> Result<Connection> {
    let file = db_path();
    ensure!(!file.is_symlink(), "Unsafe journal path");
    let c = if ro {
        Connection::open_with_flags(file, OpenFlags::SQLITE_OPEN_READ_ONLY)?
    } else {
        Connection::open(file)?
    };
    c.busy_timeout(Duration::from_secs(5))?;
    c.execute_batch("PRAGMA foreign_keys=ON;PRAGMA trusted_schema=OFF;")?;
    c.create_scalar_function(
        "fold",
        1,
        FunctionFlags::SQLITE_DETERMINISTIC | FunctionFlags::SQLITE_UTF8,
        |ctx| Ok(fold(&ctx.get::<String>(0)?)),
    )?;
    Ok(c)
}
pub fn init() -> Result<()> {
    private(data())?;
    let c = db(false)?;
    c.execute_batch("PRAGMA journal_mode=WAL;")?;
    c.execute_batch(include_str!("schema.sql"))?;
    c.execute(
        "UPDATE sessions SET state='interrupted' WHERE state='active'",
        [],
    )?;
    Ok(())
}
pub fn rows(c: &Connection, sql: &str, p: impl rusqlite::Params) -> Result<Vec<V>> {
    let mut st = c.prepare(sql)?;
    let cols: Vec<String> = st.column_names().iter().map(|s| s.to_string()).collect();
    let mut rs = st.query(p)?;
    let mut result = vec![];
    while let Some(row) = rs.next()? {
        let mut v = json!({});
        for (i, col) in cols.iter().enumerate() {
            v[col] = match row.get_ref(i)? {
                ValueRef::Integer(n) => json!(n),
                ValueRef::Real(x) => json!(x),
                ValueRef::Text(s) => json!(std::str::from_utf8(s)?),
                _ => V::Null,
            }
        }
        result.push(v)
    }
    Ok(result)
}
pub fn prefs(changes: &V, save: bool) -> Result<V> {
    let mut cfg = json!({"folder":home().join("Hex-Notlar"),"title":"","fmt":"txt","timestamps":true,"device":"","mode":"auto","language":"","stt":"","port":1337,"model":"","ui":"en","documentLanguage":"en","liveLanguage":"en",
 "input":"mic","monitor":"","speech":"hex","chunk":4,"delay":0,"mediaModel":"","englishModel":"","captionTranslator":"offline","compute":"auto","captionStyle":{}});
    if crate::media::hex().is_none() && !crate::media::api().is_file() {
        cfg["speech"] = json!("media");
    }
    let mut c = db(false)?;
    let tx = c.transaction_with_behavior(if save {
        rusqlite::TransactionBehavior::Immediate
    } else {
        rusqlite::TransactionBehavior::Deferred
    })?;
    for row in rows(&tx, "SELECT * FROM preferences", [])? {
        let k = row.s("name");
        if !cfg[k].is_null() {
            cfg[k] = serde_json::from_str(row.s("value"))?;
        }
    }
    if let Some(fields) = changes.as_object() {
        for (k, v) in fields {
            ensure!(
                !cfg[k].is_null()
                    && std::mem::discriminant(&cfg[k]) == std::mem::discriminant(v)
                    && (k != "captionStyle" || v.to_string().len() <= 1024)
                    && v.as_str().is_none_or(|s| s.len() <= 8192),
                "Invalid setting {k}"
            );
            cfg[k] = v.clone();
        }
    }
    ensure!(
        matches!(cfg.s("fmt"), "txt" | "md" | "srt")
            && matches!(cfg.s("mode"), "auto" | "stream" | "clips")
            && matches!(cfg.s("ui"), "tr" | "en"),
        "Invalid preferences"
    );
    ensure!(
        matches!(cfg.s("input"), "mic" | "system" | "mix")
            && matches!(cfg.s("speech"), "hex" | "media")
            && matches!(
                cfg.s("captionTranslator"),
                "offline" | "whisper" | "argos" | "nllb" | "madlad" | "local"
            )
            && matches!(cfg.s("compute"), "auto" | "cpu" | "gpu")
            && (1..=12).contains(&cfg.n("chunk"))
            && (0..=30).contains(&cfg.n("delay")),
        "Invalid capture options"
    );
    port(&cfg)?;
    lang(cfg.s("documentLanguage"))?;
    lang(cfg.s("liveLanguage"))?;
    ensure!(
        regex::Regex::new(r"^[A-Za-z-]{0,20}$")?.is_match(cfg.s("language"))
            && regex::Regex::new(r"^(\w[\w.-]{0,149})?$")?.is_match(cfg.s("stt")),
        "Invalid model or language"
    );
    ensure!(
        cfg.s("speech") != "hex"
            || cfg.s("mode") != "stream"
            || (cfg.s("stt").is_empty() && cfg.s("language").is_empty()),
        "Choose language in Hex, or use automatic mode."
    );
    // 0.8.x exposed canonical version directories as model IDs. An upgrade
    // preserves bundled weights under current/ so future selections stay valid.
    for field in ["mediaModel", "englishModel"] {
        let old = Path::new(cfg.s(field));
        if let Ok(rel) = old.strip_prefix(data().join("versions")) {
            let mut pieces = rel.components();
            if let Some(std::path::Component::Normal(version)) = pieces.next() {
                let tail = pieces.as_path();
                let selected = data().join("current").join(tail);
                if tail.starts_with("models")
                    && tail
                        .components()
                        .all(|c| matches!(c, std::path::Component::Normal(_)))
                    && data()
                        .join("versions")
                        .join(version)
                        .join(".hex-helper")
                        .is_file()
                    && selected.is_file()
                {
                    cfg[field] = json!(selected);
                }
            }
        }
    }
    cfg["title"] = json!(plain(cfg.s("title"), 90));
    if save {
        for (k, v) in cfg.as_object().unwrap() {
            tx.execute(
                "INSERT OR REPLACE INTO preferences VALUES (?,?)",
                params![k, v.to_string()],
            )?;
        }
    }
    tx.commit()?;
    Ok(cfg)
}
pub fn get(id: &str, after: i64, limit: usize) -> Result<V> {
    let c = db(true)?;
    c.execute_batch("BEGIN")?;
    let s=rows(&c,"SELECT *, (SELECT model FROM memory WHERE session=sessions.id LIMIT 1) AS embedding FROM sessions WHERE id=?",[id])?.pop().context("Session not found")?;
    let mut entries=rows(&c,"SELECT seq,start,end,kind,text FROM entries WHERE session=? AND seq>? ORDER BY seq LIMIT ?",params![id,after,limit+1])?;
    let more = entries.len() > limit;
    entries.truncate(limit);
    Ok(json!({"session":s,"rows":entries,"more":more}))
}
pub fn all(id: &str) -> Result<V> {
    get(id, 0, 1_000_000)
}
pub fn list(a: &V) -> Result<V> {
    let q = fold(a.s("query"));
    Ok(V::Array(rows(&db(true)?,"SELECT * FROM sessions s WHERE ?1='' OR instr(fold(title),?1)>0 OR EXISTS (SELECT 1 FROM entries WHERE session=s.id AND instr(fold(text),?1)>0) ORDER BY created DESC LIMIT 100 OFFSET ?2",params![q,a.n("offset").max(0)])?))
}
fn line(row: &V, fmt: &str, timestamps: bool, count: usize) -> String {
    let start = row.n("start");
    let end = row.n("end");
    let text = row.s("text");
    let mark = row["kind"] == "mark";
    if fmt == "srt" {
        if mark {
            return String::new();
        }
        return format!(
            "{count}\n{},{:03} --> {},{:03}\n{text}\n\n",
            clock(start),
            start % 1000,
            clock(end),
            end % 1000
        );
    }
    let prefix = match (mark, fmt) {
        (true, "md") => "\n> ★ ",
        (true, _) => "★ ",
        _ => "",
    };
    let stamp = if !timestamps {
        String::new()
    } else if !mark && fmt == "md" {
        format!("**{}**  ", clock(start))
    } else {
        format!("[{}] ", clock(start))
    };
    format!(
        "{prefix}{stamp}{text}{}",
        if fmt == "md" { "\n\n" } else { "\n" }
    )
}
pub struct Writer {
    pub id: String,
    pub path: PathBuf,
    out: File,
    fmt: String,
    stamps: bool,
    pub count: usize,
    c: Connection,
}
impl Writer {
    pub fn start(cfg: &V, file: bool) -> Result<Self> {
        let fmt = cfg.s("fmt");
        ensure!(!file || fmt != "srt", "File import has no timestamps");
        let title = cfg.req("title").unwrap_or(if cfg["ui"] == "tr" {
            "Ses notu"
        } else {
            "Voice note"
        });
        let (mut out, path) = new_file(
            &folder(cfg.s("folder"), true)?,
            &format!(
                "{} {}",
                title,
                chrono::Local::now().format("%Y-%m-%d %H.%M.%S")
            ),
            fmt,
        )?;
        if fmt == "md" {
            writeln!(out, "# {title}\n")?
        }
        let id = hex_id(10);
        let c = db(false)?;
        let stamps = cfg.yes("timestamps");
        c.execute("INSERT INTO sessions(id,title,created,path,format,stamps,source,state) VALUES (?,?,?,?,?,?,?,'active')",params![id,title,now(),path.to_string_lossy(),fmt,stamps,if file{"file"}else{"mic"}])?;
        Ok(Self {
            id,
            path,
            out,
            fmt: fmt.into(),
            stamps,
            count: 0,
            c,
        })
    }
    pub fn backend(&self, name: &str) -> Result<()> {
        self.c.execute(
            "UPDATE sessions SET backend=? WHERE id=?",
            params![name, self.id],
        )?;
        Ok(())
    }
    pub fn add(&mut self, start: i64, end: i64, text: &str, mark: bool) -> Result<()> {
        let text = plain(text, 8_000_000);
        if text.is_empty() {
            return Ok(());
        }
        let start = start.max(0);
        let end = end.max(start.saturating_add(1));
        let kind = if mark { "mark" } else { "speech" };
        let tx = self.c.transaction()?;
        tx.execute(
            "INSERT INTO entries(session,start,end,kind,text) VALUES (?,?,?,?,?)",
            params![self.id, start, end, kind, text],
        )?;
        tx.execute(
            "UPDATE sessions SET duration=max(duration,?) WHERE id=?",
            params![end, self.id],
        )?;
        tx.commit()?;
        if !mark {
            self.count += 1;
        }
        let row = json!({"text":text,"kind":kind,"start":start,"end":end});
        self.out
            .write_all(line(&row, &self.fmt, self.stamps, self.count).as_bytes())?;
        self.out.flush()?;
        Ok(())
    }
    pub fn finish(&mut self, error: &str, duration: i64) -> Result<()> {
        self.c.execute(
            "UPDATE sessions SET state=?,error=?,duration=max(duration,?) WHERE id=?",
            params![
                if error.is_empty() { "done" } else { "error" },
                error,
                duration,
                self.id
            ],
        )?;
        self.out.sync_data()?;
        Ok(())
    }
}
pub fn export(a: &V) -> Result<V> {
    let data = all(a.req("id")?)?;
    let info = &data["session"];
    let fmt = a.req("fmt")?;
    ensure!(
        matches!(fmt, "txt" | "md" | "srt" | "json") && (fmt != "srt" || info["source"] != "file"),
        "Unsupported format for this recording"
    );
    ensure!(a["report"].is_null() || fmt == "md", "Reports use Markdown");
    let title = plain(a.req("title").unwrap_or(info.s("title")), 120);
    let (mut out, path) = new_file(&folder(a.req("folder")?, true)?, &title, fmt)?;
    if let Some(t) = a["report"].as_str() {
        writeln!(out, "{t}")?
    } else if fmt == "json" {
        serde_json::to_writer_pretty(
            out,
            &json!({"entries":data["rows"],"created":info["created"],"title":info["title"]}),
        )?
    } else {
        if fmt == "md" {
            writeln!(out, "# {title}\n")?
        }
        let mut n = 0;
        for row in data["rows"].rows() {
            if row["kind"] != "mark" {
                n += 1;
            }
            out.write_all(line(row, fmt, a["timestamps"] != false, n).as_bytes())?;
        }
    }
    Ok(json!({"path":path}))
}
pub fn excerpt(a: &V, state: &V) -> Result<V> {
    let sid = a.req("id").or_else(|_| state.req("id"))?;
    let sec = a.n("seconds");
    ensure!((1..=300).contains(&sec), "Choose 1–300 seconds");
    let item = all(sid)?;
    let info = &item["session"];
    ensure!(info["source"] == "mic", "Choose a timed session");
    let end = a["until"].as_i64().unwrap_or(
        if state["id"] == sid && matches!(state.s("state"), "recording" | "paused") {
            state.n("elapsed")
        } else {
            info.n("duration")
        },
    );
    ensure!(end >= 0, "Invalid end time");
    let start = (end - sec * 1000).max(0);
    let rs: Vec<_> = item["rows"]
        .rows()
        .iter()
        .filter(|r| r["kind"] == "speech" && r.n("start") < end && r.n("end") > start)
        .collect();
    let last = rs.last().context("No finalized speech in this range")?;
    let text = rs
        .iter()
        .map(|r| format!("[{}] {}", clock(r.n("start")), r.s("text")))
        .collect::<Vec<_>>()
        .join("\n");
    let mut result = json!({"start":start,"end":end,"text":text,"last_final":last["end"]});
    if a.yes("save") {
        let (mut f, p) = tail_file(Path::new(info.s("path")), start, end, "txt")?;
        writeln!(f, "{text}")?;
        result["path"] = json!(p);
    }
    Ok(result)
}
pub fn tail_file(path: &Path, start: i64, end: i64, ext: &str) -> Result<(File, PathBuf)> {
    let stem = format!(
        "{} {}-{}",
        path.file_stem().context("File name")?.to_string_lossy(),
        clock(start).replace(':', "."),
        clock(end).replace(':', ".")
    );
    new_file(path.parent().context("Folder")?, &stem, ext)
}

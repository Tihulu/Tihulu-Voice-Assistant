// SPDX-License-Identifier: AGPL-3.0-only
use crate::{
    accounts::Accounts,
    audio,
    common::*,
    documents, mcp, media, memory,
    providers::{self, Hub},
    store, studio,
};
#[cfg(unix)]
use std::os::fd::AsRawFd;
use tiny_http::{Header, Method, Request, Response, Server};
struct Service {
    origin: String,
    auth: String,
    link: crate::browser_link::Link,
    desktop: bool,
    engine: audio::Engine,
    hub: Arc<Hub>,
    queue: Arc<studio::Queue>,
    closing: Arc<AtomicBool>,
    windows: Mutex<(usize, Instant)>,
}
fn static_file(route: &str) -> Option<(&'static str, &'static str)> {
    Some(match route {
        "/" => (include_str!("../ui/index.html"), "text/html"),
        // A Chromium cold start opens up to six sockets at once. Keep the
        // initial fetches below the local HTTP pool's four persistent readers.
        // Preserve the same-origin CSP and original JS/CSS evaluation order.
        "/desktop.js" => (
            concat!(
                "\"use strict\";\n",
                include_str!("../extension/appearance.js"),
                "\n;\n",
                include_str!("../ui/create.js"),
                "\n;\n",
                include_str!("../ui/studio.js"),
                "\n;\n",
                include_str!("../ui/market.js"),
                "\n;\n",
                include_str!("../ui/app.js")
            ),
            "text/javascript",
        ),
        "/desktop.css" => (
            concat!(
                include_str!("../ui/style.css"),
                "\n",
                include_str!("../ui/create.css"),
                "\n",
                include_str!("../extension/appearance.css")
            ),
            "text/css",
        ),
        "/appearance.js" => (
            include_str!("../extension/appearance.js"),
            "text/javascript",
        ),
        "/appearance.css" => (include_str!("../extension/appearance.css"), "text/css"),
        "/market.js" => (include_str!("../ui/market.js"), "text/javascript"),
        "/app.js" => (include_str!("../ui/app.js"), "text/javascript"),
        "/studio.js" => (include_str!("../ui/studio.js"), "text/javascript"),
        "/create.js" => (include_str!("../ui/create.js"), "text/javascript"),
        "/style.css" => (include_str!("../ui/style.css"), "text/css"),
        "/create.css" => (include_str!("../ui/create.css"), "text/css"),
        "/icon.svg" => (include_str!("../ui/icon.svg"), "image/svg+xml"),
        _ => return None,
    })
}
pub fn discovery() -> PathBuf {
    run().join("engine.json")
}
fn choose(a: &V) -> Result<V> {
    let dir = a["kind"] == "directory";
    let start = folder(a.s("path"), false).unwrap_or_else(|_| home());
    let mut c = if let Some(exe) = exe("zenity") {
        let mut c = Command::new(exe);
        c.arg("--file-selection")
            .arg(format!("--filename={}/", start.display()));
        if dir {
            c.arg("--directory");
        }
        c
    } else if let Some(exe) = exe("kdialog") {
        let mut c = Command::new(exe);
        c.arg(if dir {
            "--getexistingdirectory"
        } else {
            "--getopenfilename"
        })
        .arg(&start);
        c
    } else {
        return Ok(json!({"fallback":true,"path":start}));
    };
    let (code, path, _) = command(&mut c, 300, None)?;
    Ok(json!({"path":if code==0{path}else{String::new()}}))
}
fn browse(a: &V) -> Result<V> {
    let p = if a.s("path").is_empty() {
        home()
    } else {
        folder(a.s("path"), false)?
    };
    let mut items = vec![];
    for dir in fs::read_dir(&p)?.flatten() {
        let path = dir.path();
        let name = dir.file_name().to_string_lossy().to_string();
        let is_dir = path.is_dir();
        if !name.starts_with('.')
            && (is_dir
                || path.is_file()
                    && match a.s("kind") {
                        "gguf" => name.to_lowercase().ends_with(".gguf"),
                        "file" => audio::is_media(&path),
                        _ => false,
                    })
        {
            items.push(json!({"name":name,"dir":is_dir,"path":path}))
        }
    }
    items.sort_by_key(|r| (!r.yes("dir"), fold(r.s("name"))));
    Ok(json!({"path":p,"parent":p.parent().unwrap_or(&p),"home":home(),"items":items}))
}
pub(crate) fn archive(a: &V) -> Result<V> {
    let entries = a["cues"].rows();
    ensure!(
        (1..=12000).contains(&entries.len()),
        "No captions or video too long"
    );
    let cfg = store::prefs(
        &json!({"title":plain(a.req("title").unwrap_or("Browser captions"),90)}),
        false,
    )?;
    let mut w = store::Writer::start(&cfg, false)?;
    w.backend("Browser · local")?;
    let mut end = 0;
    for cue in entries {
        let t = cue.n("start").clamp(0, 604800000);
        let to = cue.n("end").clamp(t + 1, t + 30000);
        w.add(t, to, &plain(cue.s("text"), 1200), false)?;
        end = end.max(to)
    }
    w.finish("", end)?;
    Ok(json!({"id":w.id,"saved":w.count}))
}
impl Service {
    fn dispatch(&self, op: &str, a: V) -> Result<V> {
        let e = &self.engine;
        let h = &self.hub;
        match op {
            "status" => {
                let mut s = e.status();
                s["desktop"] = json!(self.desktop);
                let sessions = self.link.session_count();
                s["captionSessions"] = json!(sessions);
                s["busy"] = json!(
                    e.active() || sessions > 0 || self.queue.active() || crate::market::busy()
                );
                s["version"] = json!(VERSION);
                s["engine"] = json!("rust");
                Ok(s)
            }
            "setup" => Ok(
                json!({"settings":store::prefs(&V::Null,false)?,"audio":audio::devices(),"home":home(),"opencode1":mcp::config(true),"opencode2":mcp::config(false),"media":media::inventory(),"gpu":media::gpu()}),
            ),
            "media" => Ok(json!({"media":media::inventory(),"gpu":media::gpu()})),
            "market-install" => crate::market::install(&a),
            "test-gpu" => media::test_gpu(&store::prefs(&a["settings"], false)?, a.yes("english")),
            "devices" => Ok(audio::devices()),
            "preferences" => store::prefs(&a["settings"], true),
            "start" => {
                ensure!(!self.closing.load(SeqCst), "Engine closing");
                e.start(&a)
            }
            "toggle" => {
                if e.active() {
                    e.control("stop", &a)
                } else {
                    e.start(&json!({"settings":{"input":"mic"}}))
                }
            }
            "clip" | "pause" | "resume" | "mark" | "stop" => e.control(op, &a),
            "excerpt" => store::excerpt(&a, &e.status()),
            "list" => store::list(&a),
            "read" => store::get(a.req("id")?, a.n("after").max(0), 500),
            "share" => {
                store::db(false)?.execute(
                    "UPDATE sessions SET shared=? WHERE id=?",
                    rusqlite::params![a.yes("enabled"), a.req("id")?],
                )?;
                Ok(json!({}))
            }
            "forget" => e.forget(a.req("id")?),
            "export" => store::export(&a),
            "archive-video" => archive(&a),
            "choose" => choose(&a),
            "browse" => browse(&a),
            "open" => {
                open_default(folder(a.req("folder")?, false)?)?;
                Ok(json!({}))
            }
            "models" => Ok(V::Array(
                providers::local(&a, "models", None)?["data"]
                    .rows()
                    .iter()
                    .map(|r| r["id"].clone())
                    .collect(),
            )),
            "assist" => memory::assist(h, &a),
            "live" => memory::live(h, &a),
            "index" => memory::index(&a),
            "unindex" => {
                store::db(false)?.execute("DELETE FROM memory WHERE session=?", [a.req("id")?])?;
                Ok(json!({}))
            }
            "search" => memory::search(&a),
            "answer" => memory::answer(h, &a),
            "connections" => Ok(h.info()),
            "link" => Accounts::sign_in(h.accounts.clone(), &a),
            "unlink" => h.accounts.lock().unwrap().unlink(&a),
            "catalog" => h.catalog(&a),
            "runtime-start" => h.runtime.lock().unwrap().start(&a),
            "runtime-stop" => Ok(h.runtime.lock().unwrap().stop()),
            "research" => providers::research(&a),
            "prepare" => studio::prepare(&a),
            "compose" => self.queue.start(h.clone(), a),
            "production" => self.queue.poll(&a),
            "draft" => studio::validate(&a["draft"]),
            "publish-file" => documents::save(&a),
            "shutdown" => {
                if a["ifIdle"] == true {
                    ensure!(
                        !e.active()
                            && !self.link.active()
                            && !self.queue.active()
                            && !crate::market::busy(),
                        "Finish the current session before upgrading."
                    );
                }
                self.closing.store(true, SeqCst);
                Ok(json!({}))
            }
            _ => bail!("Unknown command"),
        }
    }
    fn window(&self, req: Request) -> io::Result<()> {
        let mut w = req.into_writer();
        write!(w,"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n")?;
        self.windows.lock().unwrap().0 += 1;
        while !self.closing.load(SeqCst) {
            if w.write_all(b": alive\n\n").and_then(|_| w.flush()).is_err() {
                break;
            }
            thread::sleep(Duration::from_secs(2))
        }
        let mut clients = self.windows.lock().unwrap();
        clients.0 -= 1;
        clients.1 = Instant::now();
        Ok(())
    }
    fn handle(&self, mut req: Request) -> io::Result<()> {
        let get = |key: &str| {
            req.headers()
                .iter()
                .find(|h| h.field.as_str().as_str().eq_ignore_ascii_case(key))
                .map(|h| h.value.as_str())
        };
        let url = req.url().to_owned();
        let (route, query) = url.split_once('?').unwrap_or((&url, ""));
        let valid_host = get("Host").is_some_and(|v| format!("http://{v}") == self.origin);
        let allowed = valid_host && get("Origin").is_none_or(|v| v == self.origin);
        if req.method() == &Method::Get {
            if valid_host && matches!(route, "/auth/callback" | "/router/callback") {
                let ok = self
                    .hub
                    .accounts
                    .lock()
                    .unwrap()
                    .callback(route, query)
                    .is_ok();
                return send(
                    req,
                    if ok { 200 } else { 400 },
                    "text/plain",
                    if ok {
                        "Account connected. Return to Hex Helper."
                    } else {
                        "Authorization failed. Return to Hex Helper."
                    },
                );
            }
            if allowed {
                if let Some((text, kind)) = static_file(&url) {
                    return send(req, 200, kind, text);
                }
            }
            return send(req, 404, "application/json", "{}");
        }
        let auth = get("Authorization").unwrap_or("");
        if url == "/browser/captions" {
            let client = self.link.authorize(get("Origin"), auth);
            if !valid_host
                || client.is_none()
                || req.method() != &Method::Post
                || !get("Content-Type")
                    .is_some_and(|v| v.split(';').next() == Some("application/json"))
            {
                return send(req, 403, "application/json", r#"{"error":"Access denied"}"#);
            }
            if !req.body_length().is_some_and(|n| n <= 1_000_000) {
                return send(req, 413, "application/json", "{}");
            }
            let mut buf = Vec::new();
            req.as_reader().take(1_000_001).read_to_end(&mut buf)?;
            let result = serde_json::from_slice::<V>(&buf)
                .map_err(anyhow::Error::from)
                .and_then(|v| self.link.post(client.unwrap(), &v));
            return match result {
                Ok(data) => send(req, 200, "application/json", &data.to_string()),
                Err(e) => send(
                    req,
                    400,
                    "application/json",
                    &json!({"error":plain(&e.to_string(),350)}).to_string(),
                ),
            };
        }
        let exact = auth.len() == self.auth.len()
            && auth
                .bytes()
                .zip(self.auth.bytes())
                .fold(0u8, |d, (a, b)| d | (a ^ b))
                == 0;
        if !allowed
            || !exact
            || req.method() != &Method::Post
            || !get("Content-Type").is_some_and(|s| s.split(';').next() == Some("application/json"))
            || !route.starts_with("/api/")
        {
            return send(req, 403, "application/json", r#"{"error":"Access denied"}"#);
        }
        if !req.body_length().is_some_and(|n| n <= 3_000_000) {
            return send(
                req,
                413,
                "application/json",
                r#"{"error":"Request too large"}"#,
            );
        }
        let mut buf = vec![];
        req.as_reader().take(3_000_001).read_to_end(&mut buf)?;
        if route == "/api/window" {
            return self.window(req);
        }
        let result = serde_json::from_slice::<V>(&buf)
            .map_err(anyhow::Error::from)
            .and_then(|obj| {
                ensure!(obj.is_object(), "Expected an object");
                self.dispatch(&route[5..], obj)
            });
        match result {
            Ok(data) => send(req, 200, "application/json", &data.to_string()),
            Err(e) => send(
                req,
                400,
                "application/json",
                &json!({"error":plain(&e.to_string(),480)}).to_string(),
            ),
        }
    }
}
fn send(req: Request, status: u16, kind: &str, text: &str) -> io::Result<()> {
    let mut res = Response::from_data(text.as_bytes().to_vec()).with_status_code(status);
    for(k,v)in [("Content-Type",format!("{kind}; charset=utf-8")),("Cache-Control","no-store".into()),("X-Content-Type-Options","nosniff".into()),("Referrer-Policy","no-referrer".into()),("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'".into())]{res.add_header(Header::from_bytes(k,v).unwrap())}
    req.respond(res)
}
pub fn serve(desktop: bool) -> Result<()> {
    private(data())?;
    private(run())?;
    #[cfg(not(target_os = "linux"))]
    crate::registration::prepare()?;
    #[cfg(windows)]
    let _lock = {
        use std::os::windows::fs::OpenOptionsExt;
        let path = run().join("lock");
        ensure!(!path.is_symlink(), "Unsafe lock file");
        OpenOptions::new()
            .append(true)
            .create(true)
            .share_mode(0)
            .open(path)
            .context("Hex Helper is already running or locked")?
    };
    #[cfg(unix)]
    let lock = OpenOptions::new()
        .create(true)
        .append(true)
        .custom_flags(libc::O_NOFOLLOW)
        .open(run().join("lock"))?;
    #[cfg(unix)]
    // SAFETY: this descriptor stays open for the entire server lifetime.
    ensure!(
        unsafe { libc::flock(lock.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } == 0,
        "Hex Helper is already running"
    );
    store::init()?;
    let http = Server::http("127.0.0.1:0").map_err(|e| anyhow!("{e}"))?;
    let port = http.server_addr().to_ip().unwrap().port();
    let origin = format!("http://127.0.0.1:{port}");
    let token = token();
    let closing = Arc::new(AtomicBool::new(false));
    #[cfg(unix)]
    let signals = [libc::SIGINT, libc::SIGTERM];
    #[cfg(windows)]
    let signals = [libc::SIGINT];
    for sig in signals {
        signal_hook::flag::register(sig, closing.clone())?;
    }
    let server = Arc::new(Service {
        origin: origin.clone(),
        desktop,
        auth: format!("Bearer {token}"),
        link: crate::browser_link::Link::new(port),
        engine: audio::Engine::default(),
        hub: Arc::new(Hub::new(origin.clone())?),
        queue: Arc::new(studio::Queue::default()),
        closing: closing.clone(),
        windows: Mutex::new((0, Instant::now())),
    });
    atomic(
        &discovery(),
        &serde_json::to_vec(&json!({"port":port,"token":token}))?,
    )?;
    println!("Hex Helper {VERSION} · Rust · {origin} · microphone off");
    let mut last = Instant::now();
    while !closing.load(SeqCst) {
        if let Some(req) = http.recv_timeout(Duration::from_millis(150))? {
            let s = server.clone();
            thread::spawn(move || {
                let _ = s.handle(req);
            });
        }
        if last.elapsed().as_millis() > 500 {
            last = Instant::now();
            let captions_active = server.link.active();
            let (clients, since) = *server.windows.lock().unwrap();
            if clients == 0 && since.elapsed().as_secs() >= 12 {
                let state = server.engine.status();
                if state["owner"] == "ui"
                    && matches!(
                        state.s("state"),
                        "starting" | "recording" | "paused" | "pausing"
                    )
                {
                    let _ = server.engine.control("stop", &json!({}));
                }
                if desktop
                    && !captions_active
                    && since.elapsed().as_secs() >= 45
                    && !server.engine.active()
                    && !server.queue.active()
                    && !crate::market::busy()
                    && server.hub.accounts.lock().unwrap().info()["pending"]
                        .rows()
                        .is_empty()
                {
                    closing.store(true, SeqCst)
                }
            }
        }
    }
    server.link.close();
    let _ = fs::remove_file(discovery());
    let _ = fs::remove_file(run().join("open.html"));
    if server.engine.active() {
        let _ = server.engine.control("stop", &json!({}));
        while server.engine.active() {
            thread::sleep(Duration::from_millis(50))
        }
    }
    server.hub.runtime.lock().unwrap().stop();
    Ok(())
}

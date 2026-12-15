# SPDX-License-Identifier: AGPL-3.0-only
"""Private per-user journal. The user-facing files are never used as instructions or MCP input."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import quote

HOME = Path.home()
DATA = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "jarvis/hex-helper"
RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or DATA) / "hex-helper-run"
DB = DATA / "journal.sqlite3"
FORMATS = ("txt", "md", "srt", "json")
DEFAULTS = dict(folder=str(HOME / "Hex-Notlar"), title="", fmt="txt", timestamps=True,
                device="", mode="auto", language="", stt="", port=1337, model="",
                ui="tr" if os.environ.get("LANG", "").startswith("tr") else "en")
LOCK = threading.RLock()


def private(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.stat().st_uid != os.getuid():
        raise ValueError("Unsafe application directory")
    path.chmod(0o700)
    return path


def connect(readonly=False):
    uri = "file:" + quote(str(DB)) + ("?mode=ro" if readonly else "")
    con = sqlite3.connect(uri, uri=True, timeout=5, check_same_thread=False)
    con.create_function("fold", 1, lambda text: text.casefold().replace("i\u0307","i"), deterministic=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def clock(ms, precise=False):
    whole, frac = divmod(int(ms), 1000)
    stamp = f"{whole//3600:02}:{whole//60%60:02}:{whole%60:02}"
    return stamp + f",{frac:03}" if precise else stamp


def plain(value, limit=120):
    return " ".join(str(value).replace("\x00", "").split())[:limit]


def folder_path(name, create=True):
    path = Path(name).expanduser()
    if not path.is_absolute():
        raise ValueError("Choose an absolute folder or use ~/")
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise ValueError("Choose a folder")
    return path


def new_file(folder, stem, fmt, *, audio=False, document=False):
    allowed = ("txt","md","json","html","docx","pptx") if document else (("wav",) if audio else FORMATS)
    if fmt not in allowed:
        raise ValueError("Unsupported format")
    safe = re.sub(r"[^\w .()-]+", "-", stem, flags=re.UNICODE).strip(" .-") or "Transcript"
    safe = safe.encode()[:170].decode(errors="ignore")
    for number in range(1000):
        name = f"{safe}{' (' + str(number) + ')' if number else ''}.{fmt}"
        try:
            fd = os.open(folder / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            if audio or document:
                return os.fdopen(fd, "wb"), str(folder / name)
            return os.fdopen(fd, "w", encoding="utf-8"), str(folder / name)
        except FileExistsError:
            continue
    raise FileExistsError("Choose another name")


def line(row, fmt, stamps, count):
    text = row["text"]
    if fmt == "srt":
        if row["kind"] == "mark":
            return ""
        return f'{count}\n{clock(row["start"], True)} --> {clock(row["end"], True)}\n{text}\n\n'
    prefix = f'[{clock(row["start"])}] ' if stamps else ""
    if row["kind"] == "mark":
        prefix = ("\n> ★ " if fmt == "md" else "★ ") + prefix
    elif fmt == "md" and stamps:
        prefix = f'**{clock(row["start"])}**  '
    return prefix + text + ("\n\n" if fmt == "md" else "\n")


def validate(settings):
    if set(settings) != set(DEFAULTS):
        raise ValueError("Invalid preferences")
    for k, v in settings.items():
        if type(v) is not type(DEFAULTS[k]) or (isinstance(v, str) and len(v) > 4096):
            raise ValueError("Invalid setting " + k)
    if settings["fmt"] not in FORMATS[:3] or settings["mode"] not in ("auto","stream","clips"):
        raise ValueError("Invalid transcription options")
    if not 1 <= settings["port"] <= 65535 or settings["ui"] not in ("en", "tr"):
        raise ValueError("Check the port and language")
    if not re.fullmatch(r"[a-zA-Z-]{0,20}", settings["language"]):
        raise ValueError("Invalid language")
    if settings["stt"] and not re.fullmatch(r"[\w][\w.-]{0,149}", settings["stt"]):
        raise ValueError("Check Hex model ID")
    if settings["mode"]=="stream" and (settings["stt"] or settings["language"]):
        raise ValueError("Select the model and language in Hex, or use automatic mode.")
    settings["title"] = plain(settings["title"], 90)
    return settings


class Journal:
    def __init__(self):
        private(DATA)
        self.db = connect()
        # A long history search must not delay writes from the microphone.
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, title TEXT, created INTEGER, path TEXT, format TEXT,
          stamps INTEGER, source TEXT, state TEXT, shared INTEGER DEFAULT 0,
          duration INTEGER DEFAULT 0, error TEXT DEFAULT '', backend TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS entries (
          seq INTEGER PRIMARY KEY, session TEXT REFERENCES sessions(id) ON DELETE CASCADE,
          start INTEGER, end INTEGER, kind TEXT, text TEXT);
        CREATE INDEX IF NOT EXISTS idx_entries ON entries(session,seq);
        CREATE TABLE IF NOT EXISTS memory (
          session TEXT REFERENCES sessions(id) ON DELETE CASCADE,
          seq INTEGER REFERENCES entries(seq) ON DELETE CASCADE,
          pos INTEGER,size INTEGER,port INTEGER,model TEXT,vector BLOB,
          PRIMARY KEY(session,seq,pos));
        CREATE INDEX IF NOT EXISTS idx_mem_model ON memory(port,model);
        CREATE TABLE IF NOT EXISTS preferences (name TEXT PRIMARY KEY, value TEXT);
        """)
        with self.db:
            self.db.execute("UPDATE sessions SET state='interrupted' WHERE state='active'")

    def preferences(self, changes=None):
        with LOCK:
            cfg = DEFAULTS.copy()
            cfg.update({k: json.loads(v) for k,v in self.db.execute("SELECT * FROM preferences")
                        if k in DEFAULTS})
            if changes is not None:
                cfg.update(changes)
                validate(cfg)
                with self.db:
                    self.db.executemany("INSERT OR REPLACE INTO preferences VALUES (?,?)",
                                        [(k, json.dumps(v)) for k,v in cfg.items()])
            return cfg

    def begin(self, cfg, source):
        now = dt.datetime.now()
        title = cfg["title"] or ("Ses notu" if cfg["ui"] == "tr" else "Voice note")
        stem = title + now.strftime(" %Y-%m-%d %H.%M.%S")
        fmt = cfg["fmt"]
        if source == "file" and fmt == "srt":
            raise ValueError("File import has no time codes. Select TXT or Markdown.")
        folder = folder_path(cfg["folder"])
        out, path = new_file(folder, stem, fmt)
        sid = secrets.token_hex(10)
        try:
            if fmt == "md":
                out.write("# " + title + "\n\n")
                out.flush()
            with LOCK, self.db:
                self.db.execute("""INSERT INTO sessions
                 (id,title,created,path,format,stamps,source,state) VALUES (?,?,?,?,?,?,?,'active')""",
                    (sid, title, int(time.time()*1000), path, fmt, cfg["timestamps"], source))
        except BaseException:
            out.close()
            raise
        return Writer(self, sid, out, fmt, cfg["timestamps"])

    def update(self, sid, **fields):
        if not fields or set(fields) - {"shared", "duration", "error", "backend", "state"}:
            raise ValueError("Invalid update")
        with LOCK, self.db:
            sql = ",".join(k + "=?" for k in fields)
            self.db.execute("UPDATE sessions SET "+sql+" WHERE id=?", [*fields.values(), sid])

    def listing(self, query="", offset=0):
        pattern = query.casefold().replace("i\u0307","i")
        with LOCK:
            return [dict(row) for row in self.db.execute("""
                SELECT s.* FROM sessions s WHERE ?='' OR instr(fold(title),?)>0
                OR EXISTS (SELECT 1 FROM entries WHERE session=s.id AND instr(fold(text),?)>0)
                ORDER BY created DESC LIMIT 100 OFFSET ?""",
                (query,pattern,pattern,max(0,int(offset))))]

    def get(self, sid, after=0, limit=500):
        with LOCK:
            session = self.db.execute("""SELECT *, (SELECT model FROM memory
                WHERE session=sessions.id LIMIT 1) AS embedding FROM sessions WHERE id=?""", (sid,)).fetchone()
            if session is None:
                raise ValueError("Session not found")
            rows = self.db.execute("""SELECT seq,start,end,kind,text FROM entries
                WHERE session=? AND seq>? ORDER BY seq LIMIT ?""", (sid,after,limit+1)).fetchall()
            return dict(session=dict(session), rows=[dict(r) for r in rows[:limit]], more=len(rows)>limit)

    def forget(self, sid):
        with LOCK, self.db:
            self.db.execute("DELETE FROM sessions WHERE id=? AND state!='active'", (sid,))

    def export(self, sid, folder, title, fmt, stamps=True, report=None):
        item = self.get(sid, limit=1000000)
        session = item["session"]
        if fmt == "srt" and session["source"] == "file":
            raise ValueError("Hex file transcripts do not include subtitle timings.")
        out, path = new_file(folder_path(folder), plain(title) or session["title"], fmt)
        with out:
            if report is not None:
                out.write(report + "\n")
            elif fmt == "json":
                json.dump({"title":session["title"], "created":session["created"],
                           "entries":item["rows"]}, out, ensure_ascii=False, indent=2)
            else:
                if fmt == "md":
                    out.write("# " + (plain(title) or session["title"]) + "\n\n")
                n = 0
                for row in item["rows"]:
                    n += row["kind"] != "mark"
                    out.write(line(row, fmt, stamps, n))
        return path


class Writer:
    def __init__(self, journal, sid, out, fmt, stamps):
        self.journal, self.id, self.out = journal, sid, out
        self.fmt, self.stamps = fmt, stamps
        self.seen = set()
        self.last = self.count = 0

    def add(self, start, end, text, key=None, kind="speech"):
        text = " ".join(text.split())
        start = max(0, int(start))
        end = max(start + 1, int(end))
        with LOCK:
            if not text or self.out.closed or (key is not None and key in self.seen):
                return
            row = dict(start=start, end=end, text=text, kind=kind)
            with self.journal.db as db:
                db.execute("INSERT INTO entries(session,start,end,kind,text) VALUES (?,?,?,?,?)",
                           (self.id, start, end, kind, text))
                db.execute("UPDATE sessions SET duration=max(duration,?) WHERE id=?", (end,self.id))
            if key is not None:
                self.seen.add(key)
            self.last = max(self.last, end)
            self.count += kind == "speech"
            self.out.write(line(row, self.fmt, self.stamps, self.count))
            self.out.flush()

    def close(self, error, duration):
        try:
            self.out.close()
        finally:
            self.journal.update(self.id, state="error" if error else "done",
                                error=error, duration=max(duration, self.last))

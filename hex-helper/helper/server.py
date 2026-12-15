# SPDX-License-Identifier: AGPL-3.0-only
"""Single-user desktop control plane, also available headlessly."""
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess as sp
import threading
import time
from urllib.parse import urlsplit

from . import VERSION, audio, mcp, models, rewind, memory
from . import accounts, documents, workshop
from .providers import Providers
from .storage import HOME, RUN, LOCK, Journal, private, folder_path

UI = Path(__file__).resolve().parents[1]/"ui"
DISCOVERY = RUN/"engine.json"
STATIC = {"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),
          "/create.js":("create.js","text/javascript"),"/create.css":("create.css","text/css"),
          "/style.css":("style.css","text/css"),"/studio.js":("studio.js","text/javascript"),"/icon.svg":("icon.svg","image/svg+xml")}


def choose(kind, initial):
    directory=kind=="directory"
    try:
        start=folder_path(initial or str(HOME),False)
    except (OSError,ValueError):
        start=HOME
    if shutil.which("zenity"):
        cmd=["zenity","--file-selection","--filename="+str(start)+"/"]
        if directory:
            cmd.append("--directory")
    elif shutil.which("kdialog"):
        cmd=["kdialog","--getexistingdirectory" if directory else "--getopenfilename",str(start)]
    else:
        # Simple keyboard-accessible fallback when the desktop has no dialog utility.
        return {"fallback":True,"path":str(start)}
    p=sp.run(cmd,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True,timeout=300)
    return {"path":p.stdout.rstrip("\n") if p.returncode==0 else ""}


def browse(kind, name):
    here=folder_path(name or str(HOME),False)
    entries=[]
    with os.scandir(here) as it:
        for obj in it:
            if obj.name.startswith("."):
                continue
            try:
                directory=obj.is_dir()
                types = (".gguf",) if kind=="gguf" else audio.MEDIA if kind=="file" else ()
                if directory or (obj.is_file() and Path(obj.name).suffix.lower() in types):
                    entries.append({"name":obj.name,"dir":directory,"path":obj.path})
            except OSError:
                continue
    return dict(path=str(here),parent=str(here.parent),home=str(HOME),
                items=sorted(entries,key=lambda r:(not r["dir"],r["name"].casefold())))


class Service(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=32

    def __init__(self, desktop):
        super().__init__(("127.0.0.1",0),Handler)
        self.origin=f"http://127.0.0.1:{self.server_port}"
        self.token=secrets.token_urlsafe(32)
        self.desktop=desktop
        self.journal=Journal()
        self.engine=audio.Engine(self.journal)
        self.providers=Providers(self.origin)
        self.queue=workshop.Queue(self.providers)
        self.closing=threading.Event()
        self.clients=set()
        self.sync=threading.Lock()
        self.last=time.monotonic()

    def dispatch(self,op,a):
        j,e=self.journal,self.engine
        hub=self.providers
        if op=="connections":
            return hub.info()
        if op=="link":
            return hub.accounts.link(a["provider"],a.get("profile",""))
        if op=="unlink":
            return hub.accounts.unlink(a["provider"],a.get("profile",""))
        if op=="catalog":
            return hub.list_models(a)
        if op=="runtime-start":
            return hub.runtime.start(a["kind"],a.get("path"))
        if op=="runtime-stop":
            return hub.runtime.stop()
        if op=="prepare":
            return workshop.prepare(a)
        if op=="compose":
            return self.queue.start(a)
        if op=="production":
            return self.queue.poll(a["ticket"],a.get("cancel") is True)
        if op=="draft":
            return workshop.validate(a["draft"])
        if op=="publish-file":
            return documents.save(a)
        if op=="status":
            return {**e.status(),"desktop":self.desktop,"version":VERSION}
        if op=="setup":
            return dict(settings=j.preferences(),audio=audio.devices(),home=str(HOME),
                        opencode1=mcp.opencode(1),opencode2=mcp.opencode(2))
        if op=="devices":
            return audio.devices()
        if op=="preferences":
            return j.preferences(a["settings"])
        if op=="toggle":
            current=e.status()
            if current["state"] in ("starting","recording","paused","pausing"):
                return e.control("stop")
            if current["state"] in ("finishing","importing"):
                raise ValueError("A task is already running")
            return e.start({},owner="cli")
        if op=="start":
            if self.closing.is_set():
                raise ValueError("Engine is closing")
            return e.start(a.get("settings",{}),a.get("file",""),"ui" if a.get("ui") else "cli",a.get("buffer",0))
        if op=="clip":
            return e.save_clip(a["seconds"],a.get("id"))
        if op=="excerpt":
            active=e.status()
            sid=a.get("id") or active.get("id")
            end=a.get("until")
            if end is None and sid==active.get("id") and active.get("state") in ("recording","paused"):
                end=active["elapsed"]
            return rewind.text_excerpt(j,sid,a["seconds"],end,a.get("save") is True)
        if op in ("pause","resume","mark","stop"):
            return e.control(op,a.get("label",""))
        if op=="list":
            return j.listing(a.get("query",""),a.get("offset",0))
        if op=="read":
            return j.get(a["id"],max(0,int(a.get("after",0))))
        if op=="share":
            j.update(a["id"],shared=int(a["enabled"] is True))
            return {}
        if op=="forget":
            if j.get(a["id"],limit=0)["session"]["state"]=="active":
                raise ValueError("Finish the recording first")
            j.forget(a["id"])
            with LOCK:
                if e.job and e.job.writer.id==a["id"] and not e.job.thread.is_alive():
                    e.job=None
            return {}
        if op=="export":
            report=a.get("report")
            if report is not None and a["fmt"]!="md":
                raise ValueError("Reports use Markdown")
            return dict(path=j.export(a["id"],a["folder"],a["title"],a["fmt"],a.get("timestamps",True),report))
        if op=="choose":
            return choose(a["kind"],a.get("path"))
        if op=="browse":
            return browse(a["kind"],a["path"])
        if op=="open":
            folder=folder_path(a["folder"],False)
            sp.Popen(["xdg-open",str(folder)],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            return {}
        if op=="models":
            return models.request(a["port"],a.get("key",""))
        if op=="index":
            return memory.index(j,a)
        if op=="unindex":
            return memory.clear(j,a["id"])
        if op=="search":
            return memory.lookup(j,a)
        if op=="answer":
            return memory.answer(j,a)
        if op=="live":
            return models.live(j,a)
        if op=="assist":
            return {"text":models.run(j,a)}
        if op=="shutdown":
            self.closing.set()
            return {}
        raise ValueError("Unknown command")

    def lifecycle(self):
        while not self.closing.wait(.5):
            with self.sync:
                if self.clients:
                    continue
                idle=time.monotonic()-self.last
            if idle<12:
                continue
            job=self.engine.job
            if job and job.thread.is_alive():
                if job.owner=="ui" and not job.media and not job.stop.is_set():
                    try:
                        self.engine.control("stop")
                    except ValueError:
                        pass
            elif self.desktop and idle>45 and not self.queue.current and not self.providers.accounts.info()["pending"]:
                self.closing.set()
        self.shutdown()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def send(self,data,code=200,mime="application/json"):
        if not isinstance(data,bytes):
            data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        expected=self.server.origin
        return ("http://"+self.headers.get("Host","")==expected and
                self.headers.get("Origin",expected)==expected)

    def do_GET(self):
        target=urlsplit(self.path)
        if target.path in accounts.CALLBACKS and "http://"+self.headers.get("Host","")==self.server.origin:
            try:
                self.server.providers.accounts.callback(target.path,target.query)
            except Exception:
                return self.send(b"Authorization unsuccessful. Return to Hex Helper and try again.",400,"text/plain")
            return self.send(b"Account connected. You can close this tab and return to Hex Helper.",200,"text/plain")
        if not self.allowed() or self.path not in STATIC:
            return self.send({},404)
        path,mime=STATIC[self.path]
        self.send((UI/path).read_bytes(),mime=mime)

    def do_POST(self):
        auth=self.headers.get("Authorization","").encode()
        if (not self.allowed() or not hmac.compare_digest(auth,("Bearer "+self.server.token).encode())
                or self.headers.get_content_type()!="application/json" or not self.path.startswith("/api/")):
            return self.send({"error":"Access denied"},403)
        try:
            n=int(self.headers.get("Content-Length","-1"))
            if not 0<=n<=3000000:
                return self.send({"error":"Request too large"},413)
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):
                raise ValueError("Object expected")
            if self.path=="/api/window":
                return self.window()
            result=self.server.dispatch(self.path[5:],data)
        except (BrokenPipeError,ConnectionResetError):
            return
        except Exception as exc:
            return self.send({"error":str(exc)[:480] or type(exc).__name__},400)
        self.send(result)

    def window(self):
        # A persistent local connection stays alive in minimized windows. No JS timer required.
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        s=self.server
        with s.sync:
            s.clients.add(self)
        try:
            while not s.closing.is_set():
                self.wfile.write(b": alive\n\n")
                self.wfile.flush()
                s.closing.wait(2)
        except OSError:
            pass
        finally:
            with s.sync:
                s.clients.discard(self)
                s.last=time.monotonic()


def serve(desktop=False):
    private(RUN)
    with (RUN/"lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Hex Helper is already running")
        with Service(desktop) as s:
            tmp=RUN/"discovery.tmp"
            tmp.write_text(json.dumps(dict(port=s.server_port,token=s.token)),encoding="utf-8")
            tmp.chmod(0o600)
            tmp.replace(DISCOVERY)
            for sig in (signal.SIGTERM,signal.SIGINT):
                signal.signal(sig,lambda *_: s.closing.set())
            threading.Thread(target=s.lifecycle,daemon=True).start()
            print(f"Hex Helper {VERSION} · {s.origin} · microphone off",flush=True)
            try:
                s.serve_forever(.15)
            finally:
                s.closing.set()
                DISCOVERY.unlink(missing_ok=True)
                s.providers.runtime.stop()
                job=s.engine.job
                if job and job.thread.is_alive():
                    try:
                        s.engine.control("stop")
                    except ValueError:
                        pass
                    job.thread.join()
                (RUN/"open.html").unlink(missing_ok=True)

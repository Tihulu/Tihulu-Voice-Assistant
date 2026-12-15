# SPDX-License-Identifier: AGPL-3.0-only
"""Capture one Pulse/PipeWire input. No global hotkeys, system output or clipboard."""
import array
import http.client
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess as sp
import tempfile
import threading
import time
import wave

from .rewind import Tail
from .storage import DATA, HOME, LOCK, plain, validate

HEX_INFO = DATA.parent.parent / "hex/local-api.json"
MEDIA = (".wav",".mp3",".ogg",".opus",".flac",".mp4",".m4a",".mov",".webm",".mka",".mkv",".aiff",".caf",".aac")


def hex_path():
    return shutil.which("hex") or next((str(p) for p in (HOME/".local/bin/hex", HOME/".local/share/hex/bin/hex")
                                        if os.access(p, os.X_OK)), "")


def require_hex():
    cmd = hex_path()
    if not cmd:
        raise ValueError("Install Hex and load a speech model first.")
    return cmd


def pulse(*args):
    return sp.check_output(["pactl",*args], text=True, timeout=4, stderr=sp.DEVNULL).strip()


def valid_source(name):
    return bool(name and not name.endswith(".monitor") and not name.startswith("auto_null"))


def devices():
    items = []
    error = ""
    default = ""
    try:
        default = pulse("get-default-source")
        try:
            rows = json.loads(pulse("--format=json","list","sources"))
        except (ValueError,sp.SubprocessError):
            rows = [{"name":r.split()[1]} for r in pulse("list","short","sources").splitlines() if len(r.split())>1]
        for r in rows:
            name = r["name"]
            if valid_source(name) and "monitor" not in r.get("properties",{}).get("device.class",""):
                items.append(dict(id=name, name=r.get("description") or name))
        if not items:
            error = "No microphone found. Check the system sound input."
        if not shutil.which("parec"):
            error = "Install pulseaudio-utils to use the microphone."
    except (OSError,sp.SubprocessError):
        error = "Check PipeWire, pactl and pulseaudio-utils."
    if error and shutil.which("pw-record") and shutil.which("pw-dump"):
        try:
            nodes=json.loads(sp.check_output(["pw-dump"],timeout=5,stderr=sp.DEVNULL))
            sources=[]
            preferred=""
            for node in nodes:
                props=node.get("info",{}).get("props",{})
                if node["type"]=="PipeWire:Interface:Node" and props.get("media.class")=="Audio/Source":
                    name=props.get("node.name")
                    if valid_source(name):
                        sources.append(dict(id="pw:"+name,name=props.get("node.description") or name))
                if node["type"]=="PipeWire:Interface:Metadata":
                    for entry in node.get("metadata",[]):
                        if entry.get("key")=="default.audio.source":
                            value=entry.get("value",{})
                            if isinstance(value,str):
                                try:
                                    value=json.loads(value)
                                except ValueError:
                                    continue
                            if isinstance(value,dict):
                                preferred="pw:"+value.get("name","")
            if sources:
                items,error=sources,""
                default=preferred if any(d["id"]==preferred for d in items) else (
                    items[0]["id"] if len(items)==1 else "")
        except (OSError,ValueError,TypeError,KeyError,AttributeError,sp.SubprocessError):
            pass
    return dict(devices=items, default=default, error=error, cli=bool(hex_path()), api=HEX_INFO.exists())


def transcribe(path, cfg, cancel, timeout):
    cmd = [require_hex(),"transcribe",str(path)]
    for opt, field in [("--model","stt"), ("--language","language")]:
        if cfg[field]:
            cmd.extend([opt,cfg[field]])
    with sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE,
                  text=True, errors="replace", start_new_session=True) as proc:
        deadline = time.monotonic() + timeout
        while True:
            try:
                out, err = proc.communicate(timeout=.25)
                break
            except sp.TimeoutExpired:
                if time.monotonic() >= deadline or (cancel and cancel.is_set()):
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                        proc.wait(timeout=2)
                    except ProcessLookupError:
                        pass
                    except sp.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                    raise RuntimeError("Import cancelled" if cancel and cancel.is_set() else "Hex timed out")
        if proc.returncode == 4:
            return ""
        if proc.returncode:
            raise RuntimeError(plain(err, 280) or "Check the selected Hex model and language.")
        return out.strip()


class StreamError(RuntimeError):
    pass


class Stream:
    def __init__(self, job, offset):
        self.job, self.offset = job, offset
        info = json.loads(HEX_INFO.read_text(encoding="utf-8"))
        self.port = int(info["port"])
        self.headers = {"Authorization":"Bearer " + info["token"]}
        self.base = ""
        self.error = None
        self.closed = threading.Event()
        spec = json.dumps(dict(sampleFormat="s16le",sampleRate=16000)).encode()
        hello = self.post("/streams", spec, "application/json")
        self.base = "/streams/" + str(int(hello["id"]))
        self.headers["X-Hex-Stream-Token"] = hello["ownerToken"]
        self.name = f'Hex · {hello.get("model","local")} · {hello.get("language","auto")}'
        self.partial = bool(hello.get("partials"))
        self.reader = threading.Thread(target=self.events,daemon=True)
        self.reader.start()

    def post(self, path, body=b"", content="application/octet-stream", timeout=6):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            headers = dict(self.headers)
            if body:
                headers["Content-Type"] = content
            conn.request("POST", self.base+path, body, headers)
            reply = conn.getresponse()
            raw = reply.read()
            if reply.status >= 300:
                try:
                    code = json.loads(raw)["code"]
                except (ValueError, KeyError, TypeError):
                    code = str(reply.status)
                raise StreamError(plain(code))
            return json.loads(raw) if raw else {}
        finally:
            conn.close()

    def commit(self, seg):
        if not self.closed.is_set():
            self.job.writer.add(self.offset+seg["startMs"], self.offset+seg["endMs"], seg["text"],
                                key=(self.offset,seg["segment"]))
            self.job.draft = ""

    def events(self):
        conn = http.client.HTTPConnection("127.0.0.1",self.port,timeout=45)
        try:
            conn.request("GET",self.base+"/events",headers=self.headers)
            res = conn.getresponse()
            if res.status != 200:
                raise StreamError("Cannot open live events")
            for line in res:
                if self.closed.is_set():
                    return
                if not line.startswith(b"data:"):
                    continue
                ev = json.loads(line[5:])
                typ = ev["type"]
                if typ == "partial":
                    self.job.draft = ev.get("stable","") + ev.get("tentative","")
                elif typ == "segment":
                    self.commit(ev)
                elif typ == "final":
                    for seg in ev.get("segments",[]):
                        self.commit(seg)
                    return
                elif typ in ("error","cancelled"):
                    raise StreamError(ev.get("code",typ))
            raise StreamError("Hex disconnected")
        except Exception as exc:
            self.error = exc
        finally:
            conn.close()

    def send(self,data):
        if self.error:
            raise self.error
        self.post("/audio",data)

    def finish(self):
        result = self.post("/finish",timeout=130)
        self.reader.join(2)
        for seg in result["segments"]:
            self.commit(seg)
        self.closed.set()
        if self.error:
            raise self.error

    def cancel(self):
        self.closed.set()
        try:
            self.post("/cancel",timeout=2)
        except Exception:
            pass


class Clips:
    partial = False

    def __init__(self,job,offset):
        require_hex()
        self.job, self.offset = job,offset
        self.name = "Hex CLI · " + (job.cfg["stt"] or "default") + " · " + (job.cfg["language"] or "auto")
        self.buf = bytearray()
        self.quiet = 0

    def send(self,data):
        self.buf.extend(data)
        peak = max(map(abs,array.array("h",data)),default=0)
        self.quiet = self.quiet + len(data) if peak < 420 else 0
        if len(self.buf) >= 8*32000 or (len(self.buf) >= 3*32000 and self.quiet >= 12800):
            self.finish()

    def finish(self):
        data, self.buf = self.buf, bytearray()
        self.quiet = 0
        start = self.offset
        self.offset += len(data)//32
        if not any(data):
            return
        with tempfile.TemporaryDirectory(dir="/dev/shm",prefix="hex-helper-") as tmp:
            path = Path(tmp)/"mic.wav"
            with wave.open(str(path),"wb") as w:
                w.setparams((1,2,16000,0,"NONE","not compressed"))
                w.writeframes(data)
            text = transcribe(path,self.job.cfg,None,120)
        self.job.writer.add(start,self.offset,text)

    def cancel(self):
        self.buf.clear()


def backend(job):
    mode = job.cfg["mode"]
    if mode != "clips" and not (job.cfg["language"] or job.cfg["stt"]):
        try:
            return Stream(job,job.elapsed)
        except (StreamError,OSError,ValueError,KeyError,http.client.HTTPException) as exc:
            if mode == "stream" or str(exc) == "stream-busy":
                raise RuntimeError("Hex stream unavailable. Open Hex and load a model. " + str(exc)) from exc
    return Clips(job,job.elapsed)


class Job:
    def __init__(self, journal, cfg, source, media, owner, buffer):
        self.tail = Tail(buffer)
        self.silence = 0
        self.cfg, self.source, self.media, self.owner = cfg, source, media, owner
        self.writer = journal.begin(cfg, "file" if media else "mic")
        self.stop, self.pause, self.resume = (threading.Event() for _ in range(3))
        self.state = "importing" if media else "starting"
        self.elapsed = self.level = self.lag = 0
        self.draft = self.name = self.error = ""
        self.partial = False
        self.proc = None
        self.thread = threading.Thread(target=self.run, name="hex-capture")

    def snapshot(self):
        return dict(id=self.writer.id, state=self.state, elapsed=self.elapsed, level=self.level,
                    lag=self.lag, draft=self.draft, backend=self.name, error=self.error,
                    partial=self.partial, owner=self.owner, silence=self.silence,
                    buffer=self.tail.seconds, available=self.tail.size//32)

    def control(self, action, label=""):
        if not self.thread.is_alive():
            raise ValueError("No recording in progress")
        if action == "stop":
            self.state = "finishing"
            self.stop.set()
            self.resume.set()
        elif action == "pause" and self.state == "recording":
            self.state = "pausing"
            self.pause.set()
        elif action == "resume" and self.state == "paused":
            self.state = "starting"
            self.resume.set()
        elif action == "mark" and self.state in ("recording","paused"):
            self.writer.add(self.elapsed, self.elapsed+1, plain(label) or "Bookmark", kind="mark")
            return
        else:
            raise ValueError("Action unavailable")
        if (self.stop.is_set() or self.pause.is_set()) and self.proc:
            self.proc.terminate()

    def run(self):
        try:
            if self.media:
                self.name = "Hex CLI"
                text = transcribe(self.media,self.cfg,self.stop,7200)
                if text:
                    self.writer.add(0,1,text)
            else:
                while not self.stop.is_set():
                    self.capture()
                    if self.stop.is_set():
                        break
                    if not self.pause.is_set():
                        raise RuntimeError("Audio input disconnected")
                    self.state = "paused"
                    self.resume.wait()
                    self.resume.clear()
                    self.pause.clear()
                    self.state = "starting"
            if not self.writer.count and not self.error:
                self.error = "No speech detected"
        except Exception as exc:
            self.error = plain(exc, 350) or type(exc).__name__
        finally:
            self.tail.clear()
            self.level = self.lag = self.silence = 0
            self.draft = ""
            try:
                self.writer.close(self.error, self.elapsed)
            except Exception as exc:
                self.error = plain(exc)
            self.state = "error" if self.error else "done"

    def capture(self):
        engine = backend(self)
        self.name, self.partial = engine.name, engine.partial
        try:
            self.writer.journal.update(self.writer.id, backend=self.name)
            args = ["parec","--raw","--rate=16000","--format=s16le","--channels=1",
                    "--latency-msec=100","--device="+self.source,"--stream-name=Jarvis Hex Helper"]
            if self.source.startswith("pw:"):
                args=["pw-record","--target",self.source[3:],"--rate","16000","--channels","1","--format","s16","-"]
            if self.stop.is_set():
                engine.cancel()
                return
            with sp.Popen(args,stdout=sp.PIPE,stderr=sp.DEVNULL,start_new_session=True) as proc:
                self.proc = proc
                try:
                    self.pump(proc,engine)
                finally:
                    self.proc = None
                    if proc.poll() is None:
                        proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except sp.TimeoutExpired:
                        proc.kill()
                    self.level = self.lag = 0
            engine.finish()
        except BaseException:
            engine.cancel()
            raise

    def pump(self,proc,engine):
        pending = queue.Queue(maxsize=600)
        done = threading.Event()
        errors = []

        def read():
            try:
                while not done.is_set():
                    block = proc.stdout.read(6400)
                    if not block:
                        if not (self.stop.is_set() or self.pause.is_set()):
                            errors.append("Microphone disconnected. Check the input in Sound settings.")
                        return
                    peak = max(map(abs,array.array("h",block)))
                    self.level = min(100, int((peak/32768)**0.5*125))
                    self.silence = self.silence + len(block)//32 if peak < 160 else 0
                    self.tail.append(block)
                    self.elapsed += len(block)//32
                    pending.put(block,timeout=1)
            except queue.Full:
                errors.append("Two minutes behind. Choose a faster speech model.")
            except Exception as exc:
                errors.append(str(exc))
            finally:
                done.set()

        with LOCK:
            if self.stop.is_set():
                return
            self.state = "recording"
        threading.Thread(target=read,daemon=True).start()
        last = time.monotonic()
        try:
            while not done.is_set() or not pending.empty():
                try:
                    block = pending.get(timeout=.25)
                except queue.Empty:
                    if time.monotonic()-last > 6:
                        errors.append("No audio from the microphone")
                        break
                    continue
                last = time.monotonic()
                self.lag = pending.qsize()//5
                engine.send(block)
        finally:
            done.set()
        if errors:
            # Finalize any audio already sent before reporting a disconnected input.
            self.error = errors[0]
            self.stop.set()


class Engine:
    def __init__(self,journal):
        self.journal, self.job = journal, None
        self.serial = threading.Lock()

    def status(self):
        with LOCK:
            return self.job.snapshot() if self.job else {"state":"idle"}

    def start(self, changes, file="", owner="cli", buffer=0):
        with self.serial:
            if self.job and self.job.thread.is_alive():
                raise ValueError("A session is already running")
            cfg = validate({**self.journal.preferences(),**changes})
            path = None
            source = ""
            if file:
                require_hex()
                path = Path(file).expanduser().resolve(strict=True)
                if not path.is_file() or path.suffix.lower() not in MEDIA:
                    raise ValueError("Choose a supported local audio or video file")
                if not changes.get("title"):
                    cfg["title"] = plain(path.stem, 90)
            else:
                audio = devices()
                source = cfg["device"] or audio["default"]
                if audio["error"] or source not in {d["id"] for d in audio["devices"]}:
                    raise ValueError(audio["error"] or "Choose a microphone in Input")
                if not HEX_INFO.is_file():
                    require_hex()
            with LOCK:
                self.job = Job(self.journal,cfg,source,path,owner,0 if path else buffer)
                self.job.thread.start()
                return self.job.snapshot()

    def save_clip(self,seconds,sid=None):
        with LOCK:
            job = self.job
            if (not job or job.state not in ("recording","paused")
                    or (sid is not None and sid != job.writer.id)):
                raise ValueError("No matching active mic session")
            if not job.tail.seconds:
                raise ValueError("Enable the audio buffer before starting a session")
            path = self.journal.get(job.writer.id,limit=0)["session"]["path"]
        return job.tail.save(seconds, path)

    def control(self,action,label=""):
        with LOCK:
            if not self.job:
                raise ValueError("No active session")
            self.job.control(action,label)
            return self.job.snapshot()

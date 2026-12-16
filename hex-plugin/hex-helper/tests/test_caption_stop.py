# SPDX-License-Identifier: AGPL-3.0-only
"""Lifecycle of real child processes, with no microphone, GPU or model required."""
import base64
import http.client
import json
import os
from pathlib import Path
import select
import shutil
import signal
import struct
import subprocess as sp
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HEX_TEST_BIN", ROOT / "target/debug/hex-helper"))
AUDIO = base64.b64encode(b"\x20\x10" * 48000).decode()
SLOW = """#!/usr/bin/env python3
from pathlib import Path
import os, sys, time
home = Path.home()
if "--serve" in sys.argv and not (home / "block-write").exists():
    assert sys.stdin.readline()
(home / ("worker-" + str(os.getpid()))).write_text("started")
time.sleep(30)
"""


def until(predicate, seconds=4):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if result := predicate():
            return result
        time.sleep(.015)
    raise AssertionError("Timed out waiting for " + predicate.__name__)


def running(pid):
    return Path(f"/proc/{pid}").exists()


@unittest.skipUnless(sys.platform.startswith("linux"), "uses Linux process state")
class CaptionStop(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        data = self.home/".local/share"
        self.env = dict(os.environ, HOME=directory.name, XDG_DATA_HOME=str(data),
                        XDG_CONFIG_HOME=str(self.home/".config"), XDG_RUNTIME_DIR=str(self.home/"run"),
                        PATH=directory.name+":"+os.environ["PATH"], TIHULU_ASSET_HOME=directory.name)
        for k in ("HEX_HELPER_DISABLE_DESKTOP_LINK", "TIHULU_MEDIA_PACKAGE", "HEX_HELPER_MODELS"):
            self.env.pop(k, None)
        base = data/"jarvis/hex-helper/browser"
        for family in ("brave", "firefox"):
            (base/family).mkdir(parents=True)
            shutil.copyfile(ROOT/f"extension/{family}.json", base/family/"manifest.json")
        for marker in (".desktop-link", ".hex-helper"):
            (base/marker).touch()
        self.slow(self.home/"hex")
        self.rt = data/"tihulu-tv-center"
        self.proc = sp.Popen([BIN, "engine"], env=self.env, stdout=sp.DEVNULL)
        self.addCleanup(self.cleanup)
        path = base/"brave/desktop.json"
        until(path.exists)
        self.pair = json.loads(path.read_text())
        self.known = set()

    def cleanup(self):
        # Only PIDs written by this test's executables under its private HOME.
        for marker in self.home.glob("worker-*"):
            pid = int(marker.name.split("-")[-1])
            try:
                if ("HOME="+str(self.home)).encode() in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0"):
                    os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, FileNotFoundError, PermissionError):
                pass
        self.proc.terminate()
        self.proc.wait(timeout=6)

    def slow(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SLOW)
        path.chmod(0o700)

    def cuda(self):
        model = self.rt/"faster-whisper-models/large-v3-turbo"
        runtime = self.rt/"cuda-faster-whisper"
        for path in [model, runtime/"lib", self.rt/"tv_center", self.rt/"textcenter"]:
            path.mkdir(parents=True)
        for name in (".tihulu-verified-faster-whisper-turbo","model.bin","config.json","tokenizer.json"):
            (model/name).touch()
        (runtime/".tihulu-owned-faster-whisper-cuda").touch()
        (self.rt/"tv_center/cuda_faster_whisper.py").touch()
        (self.rt/"textcenter/compute.py").touch()
        self.slow(runtime/"bin/python3")

    def request(self, op, **args):
        conn = http.client.HTTPConnection("127.0.0.1", self.pair["port"], timeout=5)
        try:
            conn.request("POST", "/browser/captions", json.dumps(dict(op=op, **args)),
                {"Authorization":"Hex-Captions "+self.pair["key"],"Content-Type":"application/json"})
            res = conn.getresponse()
            result = json.loads(res.read())
            self.assertEqual(res.status, 200, result)
            return result
        finally:
            conn.close()

    def pid(self):
        def new_worker():
            pids = {int(f.name.split("-")[-1]) for f in self.home.glob("worker-*")}
            return next(iter(pids - self.known), None)
        pid = until(new_worker)
        self.known.add(pid)
        return pid

    def busy(self, speech, compute="auto"):
        sid = self.request("start", speech=speech, compute=compute, targets=[])["session"]
        self.request("pcm", session=sid, id=1, data=AUDIO)
        return sid, self.pid()

    def stop(self, sid, pid):
        start = time.monotonic()
        result = self.request("close", session=sid)
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 2.5)
        self.assertFalse(running(pid), "worker still present after the close reply")
        self.assertTrue(result["closed"])
        print(f"{self._testMethodName}: closed after {elapsed*1000:.0f} ms", flush=True)

    def test_interrupted_cuda_and_no_fallback(self):
        self.cuda()
        sid, pid = self.busy("smart")
        self.request("pcm", session=sid, id=2, data=AUDIO)
        self.stop(sid, pid)
        time.sleep(.15)
        self.assertEqual(len(list(self.home.glob("worker-*"))), 1)

    def test_cuda_ignoring_stdin(self):
        self.cuda()
        (self.home/"block-write").touch()
        self.stop(*self.busy("media","gpu"))

    def test_whisper_cli(self):
        model = self.rt/"models/ggml-test.bin"
        model.parent.mkdir(parents=True)
        model.write_bytes(b"lmgg" + bytes(1048576))
        self.slow(self.home/"whisper-cli")
        self.stop(*self.busy("media", "cpu"))

    def test_disconnect_slow_local_translator(self):
        # A local OpenAI-compatible provider can also be in use by other apps.
        # The tab must release its socket without stopping the server.
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import sqlite3
        import threading
        started = threading.Event()
        disconnected = threading.Event()
        requests = []

        class FakeLocal(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(req["messages"][-1]["content"])
                if len(requests) == 1:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"choices":[{"message":{"content":"Merhaba"}}]}')
                    return
                self.connection.settimeout(4)
                started.set()
                if self.rfile.read(1) == b"":
                    disconnected.set()

        with ThreadingHTTPServer(("127.0.0.1", 0), FakeLocal) as httpd:
            task = threading.Thread(target=httpd.serve_forever, daemon=True)
            task.start()
            try:
                db = sqlite3.connect(self.rt.parent/"jarvis/hex-helper/journal.sqlite3")
                with db:
                    db.executemany("INSERT OR REPLACE INTO preferences(name,value) VALUES (?,?)",
                                   [("port", json.dumps(httpd.server_port)), ("model", '"test"')])
                db.close()
                sid = self.request("start", input="tracks", sourceLanguage="en", targets=["tr"],
                                   translator="local")["session"]
                self.request("cue", session=sid, id=1, text="Hello", language="en")
                frames = []
                for _ in range(3):
                    frames.extend(self.request("poll", session=sid)["frames"])
                    if any(f.get("text") == "Merhaba" for f in frames):
                        break
                self.assertTrue(any(f.get("text") == "Merhaba" for f in frames), frames)
                self.request("cue", session=sid, id=2, text="Wait", language="en")
                self.assertTrue(started.wait(2))
                start = time.monotonic()
                self.assertTrue(self.request("close", session=sid)["closed"])
                self.assertTrue(disconnected.wait(1))
                self.assertLess(time.monotonic() - start, 2)
                self.assertEqual(requests, ["Hello", "Wait"])
                self.assertTrue(task.is_alive())
            finally:
                httpd.shutdown()
                task.join(timeout=3)

    def test_abandoned_desktop(self):
        self.cuda()
        _, pid = self.busy("media", "gpu")
        # No heartbeat, no close, as after a hard browser crash.
        until(lambda: not running(pid), 16)
        self.assertEqual(self.status()["captionSessions"], 0)

    def test_stop_translation(self):
        runtime = self.rt/"ai-runtime"
        packages = self.rt.parent/"argos-translate/packages/translate-en_tr"
        for path in (packages, self.rt/"tv_center", self.rt/"textcenter", runtime):
            path.mkdir(parents=True)
        for marker in (self.rt/"tv_center/cuda_faster_whisper.py", self.rt/"textcenter/compute.py",
                       self.rt/"tv_center/translation_worker.py", runtime/".tihulu-owned-ai-runtime",
                       runtime/".tihulu-argos-ready"):
            marker.touch()
        (packages/"metadata.json").write_text(json.dumps(dict(from_code="en", to_code="tr")))
        self.slow(runtime/"bin/python3")
        sid = self.request("start", input="tracks", sourceLanguage="en", targets=["tr"])["session"]
        self.request("cue", session=sid, id=1, text="Hello", language="en")
        self.stop(sid, self.pid())

    def test_idle_cuda(self):
        self.cuda()
        exe = self.rt/"cuda-faster-whisper/bin/python3"
        exe.write_text(SLOW.replace("time.sleep(30)", 'print(\'{"text":"Hello","language":"en","ok":true}\', flush=True)\ntime.sleep(30)'))
        sid, pid = self.busy("media", "gpu")
        reply = self.request("poll", session=sid)["frames"][0]
        self.assertEqual(reply["text"], "Hello", reply)
        self.assertTrue(running(pid))
        self.stop(sid, pid)

    def test_unresponsive_worker(self):
        self.cuda()
        exe = self.rt/"cuda-faster-whisper/bin/python3"
        exe.write_text(SLOW.replace("home =", "import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nhome ="))
        self.stop(*self.busy("media", "gpu"))

    def status(self):
        return json.loads(sp.check_output([BIN, "status"], env=self.env))

    def test_stop_only_the_chosen_tab(self):
        one, a = self.busy("hex")
        two, b = self.busy("hex")
        self.assertEqual(self.status()["captionSessions"], 2)
        self.stop(one, a)
        self.assertEqual(self.status()["captionSessions"], 1)
        self.assertTrue(running(b))
        self.stop(two, b)
        self.assertFalse(self.status()["busy"])
        self.assertEqual(self.status()["captionSessions"], 0)

    def native(self, eof):
        def write(**data):
            raw = json.dumps(data).encode()
            proc.stdin.write(struct.pack("=I",len(raw))+raw)
            proc.stdin.flush()
        def read():
            self.assertTrue(select.select([proc.stdout],[],[],3)[0])
            return json.loads(proc.stdout.read(struct.unpack("=I",proc.stdout.read(4))[0]))
        proc = sp.Popen([BIN,"native"],env=self.env,stdin=sp.PIPE,stdout=sp.PIPE)
        try:
            write(op="start",id=1,speech="hex",realtime=True,targets=[])
            self.assertIn("backend",read())
            write(op="pcm",id=2,data=AUDIO)
            pid = self.pid()
            if eof:
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=3),0)
            else:
                write(op="close",id=-2)
                self.assertTrue(read().get("closed"))
            self.assertFalse(running(pid))
        finally:
            proc.stdin.close()
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
            proc.stdout.close()

    def test_native_close(self):
        self.native(False)

    def test_native_eof(self):
        self.native(True)


if __name__=="__main__":
    unittest.main()

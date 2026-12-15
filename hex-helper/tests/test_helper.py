# SPDX-License-Identifier: AGPL-3.0-only
"""Integration tests in an isolated HOME. No desktop, Hex model or microphone required."""
from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
MOCK_HEX="""import sys, pathlib, wave
p=pathlib.Path(sys.argv[2])
assert sys.argv[1]=='transcribe'
if p.name=='mic.wav':
 with wave.open(str(p)) as w:
  assert (w.getframerate(),w.getnchannels(),w.getsampwidth())==(16000,1,2)
  print('Mikrofon denemesi',w.getnframes())
else:
 print('İstanbul — Köln. <script>broken()</script> 100%')
"""
MOCK_PULSE="""import sys
if 'get-default-source' in sys.argv:
 print('alsa_input.usb')
else:
 print('[{"name":"alsa_input.usb","description":"USB Test"},{"name":"speaker.monitor","description":"Skip me"}]')
"""
MOCK_AUDIO="""import sys,time
assert '--device=alsa_input.usb' in sys.argv
for i in range(5000):
 sys.stdout.buffer.write(b'\\x20\\x10'*3200)
 sys.stdout.buffer.flush()
 time.sleep(.017)
"""


@contextmanager
def mock_server(server):
    with ThreadingHTTPServer(("127.0.0.1",0),server) as httpd:
        t=threading.Thread(target=httpd.serve_forever,daemon=True)
        t.start()
        try:
            yield httpd.server_port
        finally:
            httpd.shutdown()
            t.join(3)


class Mock(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,data,code=200):
        self.send_response(code)
        self.end_headers()
        if data:
            self.wfile.write(json.dumps(data).encode())


class Hex(Mock):
    first=dict(segment=0,startMs=0,endMs=500,text="Bir")
    second=dict(segment=1,startMs=500,endMs=800,text="İki")
    final=threading.Event()
    pushed=threading.Event()

    def do_GET(self):
        assert self.headers["Authorization"]=="Bearer test"
        assert self.headers["X-Hex-Stream-Token"]=="test-stream"
        assert self.path=="/streams/9/events"
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.end_headers()
        def event(**kw):
            self.wfile.write(("data: "+json.dumps(kw)+"\n\n").encode())
            self.wfile.flush()
        event(type="ready")
        self.pushed.wait(4)
        event(type="segment",**self.first)
        event(type="partial",stable="İ",tentative="ki")
        self.final.wait(6)
        event(type="final",segments=[self.first,self.second])

    def do_POST(self):
        assert self.headers["Authorization"]=="Bearer test"
        raw=self.rfile.read(int(self.headers["Content-Length"]))
        if self.path=="/streams":
            assert json.loads(raw)==dict(sampleFormat="s16le",sampleRate=16000)
            self.final.clear()
            self.pushed.clear()
            return self.send(dict(id=9,ownerToken="test-stream",partials=True,model="Test"),201)
        assert self.headers["X-Hex-Stream-Token"]=="test-stream"
        if self.path.endswith("/audio"):
            assert raw
            self.pushed.set()
            return self.send(None,204)
        self.final.set()
        self.send(dict(segments=[self.first,self.second]))


class Model(Mock):
    def do_GET(self):
        assert self.path=="/v1/models"
        self.send(dict(data=[dict(id="local-test")]))

    def do_POST(self):
        assert self.path=="/v1/chat/completions"
        assert self.headers["Authorization"]=="Bearer test-key"
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["model"]=="local-test" and not body["stream"]
        text=json.loads(body["messages"][1]["content"])
        assert "İstanbul" in text["transcript"]
        self.send(dict(choices=[dict(message=dict(content="Local answer"))]))


class StudioModel(Mock):
    requests=[]
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(payload)
        if self.path=="/v1/embeddings":
            vector=[0.,0.] if payload["model"]=="bad" else [5,3]
            self.send(dict(data=[dict(index=i,embedding=vector) for i in range(len(payload["input"]))]))
        elif self.path=="/v1/chat/completions":
            self.send(dict(choices=[dict(message=dict(content="Model result"))]))
        else:
            self.send({},404)


class Suite(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)/"A test home"
        home.mkdir()
        self.root=home
        self.env=dict(os.environ, HOME=str(home),XDG_DATA_HOME=str(home/"data"),
                      XDG_RUNTIME_DIR=str(home/"run"),LANG="C.UTF-8",
                      PATH=str(home)+":"+os.environ["PATH"],HEX_HELPER_NO_LAUNCH="1")
        for cmd,src in (("hex",MOCK_HEX),("parec",MOCK_AUDIO),("pactl",MOCK_PULSE)):
            exe=home/cmd
            exe.write_text("#!/usr/bin/env python3\n"+src)
            exe.chmod(0o700)
        self.cli=[sys.executable,str(ROOT/"main.py")]
        self.process=sp.Popen([*self.cli,"engine"],env=self.env,stdout=sp.DEVNULL)
        self.addCleanup(self.cleanup)
        info=home/"run/hex-helper-run/engine.json"
        for _ in range(150):
            if info.exists():
                break
            time.sleep(.02)
        self.conn=json.loads(info.read_text())
        self.assertEqual(info.stat().st_mode&0o777,0o600)
        self.assertEqual(self.api("status")["state"],"idle")

    def cleanup(self):
        self.process.terminate()
        self.process.wait(timeout=10)

    def cli_run(self,*args,raw=None):
        return sp.check_output([*self.cli,*args],text=True,env=self.env,input=raw,timeout=10)

    def api(self,op,expected=200,headers=None,**args):
        c=http.client.HTTPConnection("127.0.0.1",self.conn["port"],timeout=6)
        h={"Content-Type":"application/json","Authorization":"Bearer "+self.conn["token"]}
        h.update(headers or {})
        try:
            c.request("POST","/api/"+op,json.dumps(args).encode(),h)
            r=c.getresponse()
            data=json.loads(r.read())
            self.assertEqual(r.status,expected,data)
            return data
        finally:
            c.close()

    def await_state(self,*values,draft=False):
        for _ in range(150):
            state=self.api("status")
            if state["state"] in values and (not draft or state.get("draft")):
                return state
            time.sleep(.03)
        self.fail("Unexpected state: "+repr(state))

    def file_session(self):
        path=self.root/"file.mp3"
        path.write_bytes(b"synthetic")
        sid=self.api("start",file=str(path),settings={"title":"Ses • İstanbul"})["id"]
        self.await_state("done")
        return sid

    def mcp(self,*requests):
        lines=[dict(jsonrpc="2.0",method=key,id=i,params=args) for i,(key,args) in enumerate(requests)]
        lines.insert(1,dict(jsonrpc="2.0",method="notifications/initialized"))
        raw=self.cli_run("mcp",raw="".join(json.dumps(r)+"\n" for r in lines))
        return [json.loads(r) for r in raw.splitlines()]

    def test_auth_and_prefs(self):
        self.api("status",403,headers={"Authorization":"Bearer bad"})
        self.api("status",403,headers={"Origin":"http://example.org"})
        self.api("status",403,headers={"Host":"example.org"})
        self.api("preferences",400,settings={"key":"do not persist"})
        self.api("preferences",400,settings={"folder":123})
        self.api("preferences",settings={"ui":"tr","fmt":"md"})
        setup=self.api("setup")
        self.assertEqual(setup["settings"]["ui"],"tr")
        self.assertEqual(len(setup["audio"]["devices"]),1)
        self.api("start",400,settings={"device":"speaker.monitor"})
        self.api("start",400,settings={"folder":"../escape"})
        self.assertEqual(self.api("status")["state"],"idle")
        self.assertIn("servers",setup["opencode2"]["mcp"])
        self.assertEqual(setup["opencode1"],json.loads(self.cli_run("opencode","--v1")))

    def test_stream_and_dedup(self):
        with mock_server(Hex) as port:
            p=self.root/"data/hex"
            p.mkdir()
            (p/"local-api.json").write_text(json.dumps(dict(port=port,token="test")))
            sid=self.api("start",settings={"mode":"stream","fmt":"srt"})["id"]
            self.assertEqual(self.await_state("recording",draft=True)["draft"],"İki")
            self.assertEqual(len(self.api("read",id=sid)["rows"]),1)
            self.api("stop")
            self.await_state("done")
            sess=self.api("read",id=sid)
            self.assertEqual([r["text"] for r in sess["rows"]],["Bir","İki"])
            srt=Path(sess["session"]["path"]).read_text()
            self.assertEqual(srt.count("-->"),2)
            self.assertIn("00:00:00,500 --> 00:00:00,800",srt)

    def test_cli_pause_and_stop(self):
        sid=json.loads(self.cli_run("start","--title","Deneme","--language","tr"))["id"]
        self.await_state("recording")
        self.api("start",400)
        self.api("forget",400,id=sid)
        time.sleep(.24)
        self.api("mark",label="Konu değişti")
        self.api("pause")
        ms=self.await_state("paused")["elapsed"]
        time.sleep(.1)
        self.assertEqual(ms,self.api("status")["elapsed"])
        self.api("resume")
        self.await_state("recording")
        time.sleep(.17)
        self.cli_run("stop")
        self.await_state("done")
        rows=self.api("read",id=sid)["rows"]
        self.assertEqual(len([r for r in rows if r["kind"]=="mark"]),1)
        self.assertGreaterEqual(len(rows),3)
        # The fast fixture can finish several 8-second windows during CLI startup.
        speech=[r for r in rows if r["kind"]=="speech"]
        self.assertTrue(any(r["start"]==ms for r in speech))
        self.assertEqual([r["end"] for r in speech[:-1]],[r["start"] for r in speech[1:]])
        self.assertEqual(len(self.api("read",id=sid,after=rows[-2]["seq"])["rows"]),1)

    def test_file_history_export(self):
        sid=self.file_session()
        self.assertEqual(self.api("list",query="100%")[0]["id"],sid)
        self.assertEqual(self.api("list",query="istanbul")[0]["id"],sid)
        self.assertEqual(self.api("list",query="absent"),[])
        path=Path(self.api("read",id=sid)["session"]["path"])
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertIn("İstanbul",path.read_text())
        folder=self.root/"Çalışma"
        args=dict(id=sid,title="../../deneme",folder=str(folder))
        self.api("export",400,fmt="srt",**args)
        md=Path(self.api("export",fmt="md",**args)["path"])
        md2=Path(self.api("export",fmt="md",**args)["path"])
        self.assertNotEqual(md,md2)
        self.assertEqual(md.parent,folder)
        js=Path(self.api("export",fmt="json",**args)["path"])
        self.assertIn("Köln",json.loads(js.read_text())["entries"][0]["text"])
        self.api("forget",id=sid)
        self.assertTrue(path.exists())
        self.assertFalse(self.api("list"))

    def test_mcp_scope(self):
        sid=self.file_session()
        def tool(name,**args):
            return "tools/call",dict(name=name,arguments=args)
        init=("initialize",dict(protocolVersion="2025-11-25"))
        result=self.mcp(init,("tools/list",{}),tool("list_sessions"),tool("read_session",id=sid),
                        tool("start"),tool("list_sessions",limit=-1))
        self.assertEqual(result[0]["result"]["protocolVersion"],"2025-11-25")
        self.assertEqual(len(result[1]["result"]["tools"]),4)
        self.assertNotIn(sid,json.dumps(result))
        self.assertTrue(all(x["result"]["isError"] for x in result[3:]))
        self.api("share",id=sid,enabled=True)
        answer=self.mcp(init,tool("search_sessions",query="100%"),tool("read_session",id=sid),
                        tool("list_bookmarks",id=sid))
        self.assertIn("Köln",json.dumps(answer,ensure_ascii=False))
        self.assertNotIn(str(self.root),json.dumps(answer))
        self.api("share",id=sid,enabled=False)
        self.assertNotIn(sid,json.dumps(self.mcp(init,tool("list_sessions"))))

    def test_models(self):
        sid=self.file_session()
        with mock_server(Model) as port:
            self.assertEqual(self.api("models",port=port),["local-test"])
            args=dict(port=port,id=sid,key="test-key",task="summary",model="local-test",language="tr")
            self.assertEqual(self.api("assist",**args)["text"],"Local answer")
            self.api("assist",400,scope="marks",**args)
            self.assertNotIn("test-key",json.dumps(self.api("setup")))

    def test_installer(self):
        for _ in range(2):
            sp.run(["bash",str(ROOT/"install.sh")],check=True,env=self.env,stdout=sp.DEVNULL)
        app=self.root/".local/bin/hex-helper"
        self.assertEqual(sp.check_output([str(app),"--version"],env=self.env,text=True).strip(),"0.3.0")
        desktop=self.root/"data/applications/io.github.Tihulu.HexHelper.desktop"
        self.assertIn(str(app),desktop.read_text())
        self.assertTrue((self.root/"data/jarvis/hex-helper/current/ui/studio.js").is_file())
        if shutil.which("desktop-file-validate"):
            sp.run(["desktop-file-validate",str(desktop)],check=True)
        app.write_text("someone else's file")
        r=sp.run(["bash",str(ROOT/"install.sh")],env=self.env,capture_output=True)
        self.assertNotEqual(r.returncode,0)
        self.assertEqual(app.read_text(),"someone else's file")

    def test_pipewire_fallback(self):
        (self.root/"pactl").write_text("#!/bin/sh\nexit 1\n")
        response=[{"type":"PipeWire:Interface:Node","info":{"props":{
            "media.class":"Audio/Source","node.name":"my.mic"}}}]
        for name,src in (("pw-record",MOCK_AUDIO.replace("'--device=alsa_input.usb'", "'my.mic'")),
                         ("pw-dump","print("+repr(json.dumps(response))+")")):
            path=self.root/name
            path.write_text("#!/usr/bin/env python3\n"+src)
            path.chmod(0o700)
        self.assertEqual(self.api("devices")["default"],"pw:my.mic")
        self.api("start")
        self.await_state("recording")
        time.sleep(.25)
        self.api("stop")
        self.await_state("done")

    def test_session_after_restart(self):
        sid=self.file_session()
        self.api("share",id=sid,enabled=True)
        self.api("shutdown")
        self.process.wait(timeout=5)
        answer=self.mcp(("initialize",{}),("tools/call",dict(name="list_sessions")))
        self.assertIn(sid,json.dumps(answer))
        self.assertFalse((self.root/"run/hex-helper-run/engine.json").exists())

    def test_disconnect_saves_final_packet(self):
        path=self.root/"parec"
        path.write_text("#!/usr/bin/env python3\n"+MOCK_AUDIO.replace("5000","6"))
        sid=self.api("toggle")["id"]
        self.await_state("error")
        item=self.api("read",id=sid)
        self.assertIn("disconnected", item["session"]["error"])
        self.assertIn("Mikrofon denemesi",item["rows"][0]["text"])
        self.assertIn("Mikrofon denemesi",Path(item["session"]["path"]).read_text())

    def test_gui_launcher_uses_private_file_and_no_auto_record(self):
        fake=self.root/"brave-browser"
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/args"\n')
        fake.chmod(0o700)
        self.cli_run("gui")
        for _ in range(50):
            if (self.root/"args").exists():
                break
            time.sleep(.02)
        args=(self.root/"args").read_text()
        self.assertIn("--app=file://",args)
        self.assertNotIn(self.conn["token"],args)
        self.assertIn(self.conn["token"],(self.root/"run/hex-helper-run/open.html").read_text())
        self.assertEqual(self.api("status")["state"],"idle")

    def test_window_guard(self):
        conn=http.client.HTTPConnection("127.0.0.1",self.conn["port"],timeout=8)
        headers={"Authorization":"Bearer "+self.conn["token"],"Content-Type":"application/json"}
        conn.request("POST","/api/window",b"{}",headers)
        r=conn.getresponse()
        self.assertIn(b"alive",r.readline())
        self.api("start",ui=True)
        self.await_state("recording")
        time.sleep(.25)
        r.close()
        conn.close()
        for _ in range(100):
            if self.api("status")["state"]=="done":
                break
            time.sleep(.2)
        self.assertEqual(self.api("status")["state"],"done")

    def test_tail_controls_and_privacy(self):
        for size in (1, 900, "30", True):
            self.api("start",400,buffer=size)
        self.api("preferences",400,settings={"buffer":30})
        sid=self.api("start")["id"]
        self.await_state("recording")
        time.sleep(.2)
        self.api("clip",400,id=sid,seconds=30)
        self.api("stop")
        self.await_state("done")
        self.assertFalse(any(self.root.rglob("*.wav")))
        self.assertNotIn("buffer",self.api("setup")["settings"])

    def test_tail_exact_wav_and_excerpt(self):
        import wave
        j=json.loads(self.cli_run("start","--buffer","30"))
        sid=j["id"]
        self.await_state("recording")
        time.sleep(.4)
        self.api("pause")
        ms=self.await_state("paused")["available"]
        self.assertTrue(0<ms<=30000)
        self.api("clip",400,id=sid,seconds=60)
        self.api("clip",400,id="wrong",seconds=30)
        saved=json.loads(self.cli_run("clip","30"))
        with wave.open(saved["path"],"rb") as wav:
            self.assertEqual(wav.getframerate(),16000)
            self.assertEqual(wav.getnframes(),ms*16)
            self.assertEqual(wav.readframes(1),b"\x20\x10")
            self.assertEqual(wav.getnchannels(),1)
        self.assertEqual(Path(saved["path"]).stat().st_mode&0o777,0o600)
        self.assertNotEqual(self.api("clip",seconds=30)["path"],saved["path"])
        self.assertIn("Mikrofon",self.api("excerpt",seconds=30)["text"])
        self.api("resume")
        self.await_state("recording")
        time.sleep(.22)
        self.api("stop")
        self.assertEqual(self.await_state("done")["available"],0)
        self.api("clip",400,seconds=30)
        out=json.loads(self.cli_run("excerpt","30","--save"))
        self.assertEqual(Path(out["path"]).read_text(),out["text"]+"\n")

    def test_tail_rollover(self):
        sys.path.insert(0,str(ROOT))
        self.addCleanup(sys.path.remove,str(ROOT))
        from helper.rewind import Tail
        for seconds in (30,60,120,300):
            buf=Tail(seconds)
            for i in range(seconds+2):
                buf.append(bytes([i%255])*32000)
            buf.append(b"ab"*3200)
            start,end,audio=buf.snapshot(seconds)
            self.assertEqual(len(audio),seconds*32000)
            self.assertEqual(start,2200)
            self.assertEqual(end,(seconds+2)*1000+200)
            self.assertEqual(audio[:16],bytes([2])*16)
            self.assertEqual(audio[-6400:],b"ab"*3200)
            self.assertEqual(len(buf.snapshot(1)[2]),32000)
            buf.clear()
            buf.append(b"cd")
            self.assertEqual(buf.size,0)

    def test_live_advances_only_confirmed_lines(self):
        with mock_server(StudioModel) as port:
            StudioModel.requests.clear()
            self.api("start")
            self.await_state("recording")
            time.sleep(.25)
            self.api("mark",label="Private marker")
            self.api("pause")
            self.await_state("paused")
            args=dict(port=port,model="q",task="translate",language="de",id=self.api("status")["id"])
            msg=self.api("live",**args)
            self.assertEqual(msg["text"],"Model result")
            self.assertNotIn("Private marker",str(StudioModel.requests))
            empty=self.api("live",**args,after=msg["after"])
            self.assertEqual(empty["text"],"")
            self.assertEqual(len(StudioModel.requests),1)
            args["task"]="summary"
            self.api("live",**args,previous="old notes")
            self.assertIn("old notes",str(StudioModel.requests))
            self.api("stop")
            self.await_state("done")

    def test_semantic_index_and_ask(self):
        with mock_server(StudioModel) as port:
            StudioModel.requests.clear()
            sid=self.file_session()
            plain=self.api("search",query="istanbul")
            self.assertEqual(plain["items"][0]["id"],sid)
            params=dict(port=port,embedding="vector")
            self.api("search",400,query="Turkish city",semantic=True,**params)
            self.assertFalse(StudioModel.requests)
            self.api("index",id=sid,**params)
            hit=self.api("search",query="Turkish city",semantic=True,**params)["items"][0]
            self.assertEqual(hit["id"],sid)
            self.assertAlmostEqual(hit["score"],1.,places=4)
            self.assertNotIn("path",hit)
            self.assertFalse(self.api("read",id=sid)["session"]["shared"])
            ref={k:hit[k] for k in ("id","seq","offset")}
            opts=dict(port=port,model="q",question="City?")
            self.api("answer",400,refs=[dict(ref,seq=-1)],**opts)
            ans=self.api("answer",refs=[ref],**opts)
            self.assertEqual(ans["text"],"Model result")
            self.assertIn("[1]",str(StudioModel.requests[-1]))
            self.api("unindex",id=sid)
            self.api("search",400,query="city",semantic=True,**params)
            self.api("index",id=sid,**params)
            self.api("forget",id=sid)
            self.api("search",400,query="city",semantic=True,**params)

    def test_failed_index_does_not_replace_previous_vectors(self):
        with mock_server(StudioModel) as port:
            sid=self.file_session()
            self.api("index",id=sid,port=port,embedding="vector")
            self.api("index",400,id=sid,port=port,embedding="bad")
            self.assertEqual(self.api("read",id=sid)["session"]["embedding"],"vector")
            self.api("live",400,id=sid,port=port,model="q",task="translate",language="de")
            self.api("excerpt",400,id=sid,seconds=60)

    def test_new_static_assets(self):
        for path in ("/","/app.js","/studio.js","/create.js","/style.css","/create.css","/icon.svg"):
            c=http.client.HTTPConnection("127.0.0.1",self.conn["port"],timeout=5)
            try:
                c.request("GET",path)
                r=c.getresponse()
                self.assertEqual(r.status,200,path)
                self.assertIn("frame-ancestors 'none'",r.headers["Content-Security-Policy"])
                self.assertTrue(r.read())
            finally:
                c.close()

    def test_create_and_engine_cli(self):
        response=self.cli_run("compose","--input","-","--format","report","--format","slides",
                              "--format","draft","--folder",str(self.root),
                              raw="Kabloyu değiştirdik. Gecikme azaldı. Yeni ölçüm planladık.")
        files=[Path(json.loads(r)["path"]) for r in response.splitlines()]
        self.assertEqual([p.suffix for p in files],[".docx",".pptx",".json"])
        self.assertTrue(all(f.exists() for f in files))
        draft=json.loads(files[2].read_text())["draft"]
        self.assertIn("Gecikme",draft["sections"][0]["body"])
        self.assertEqual(self.api("status")["state"],"idle")
        self.assertFalse(self.api("list"))
        with self.assertRaises(sp.CalledProcessError):
            sp.run([*self.cli,"compose","--provider","deepseek","--input","-","--model","test"],
                   input="Never send",env=self.env,text=True,check=True,capture_output=True,timeout=20)

    def test_ui_contract(self):
        html=(ROOT/"ui/index.html").read_text()
        js="\n".join(f.read_text() for f in (ROOT/"ui").glob("*.js"))
        ids=re.findall(' id="([^"]+)"',html)
        self.assertEqual(len(set(ids)),len(ids))
        refs=re.findall(r'(?<!\$)(?:\$|action|set|val)\("([A-Za-z]+)"',js)
        self.assertFalse(set(refs)-set(ids),set(refs)-set(ids))
        for name in re.findall('data-icon="([^"]+)"',html):
            self.assertIn(name+':"',js)
        self.assertNotIn("eval(",js)
        if shutil.which("node"):
            for src in ("app.js","studio.js","create.js"):
                sp.run(["node","--check",str(ROOT/"ui"/src)],check=True)


if __name__=="__main__":
    unittest.main()

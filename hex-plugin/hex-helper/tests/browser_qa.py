# SPDX-License-Identifier: AGPL-3.0-only
"""Optional local Chromium regression. Requires ffmpeg and Playwright for Python.
Uses actual page media APIs, injected extension code and Rust framing. The extension
port, Hex and Media Center responses are fixtures. No microphone or remote sites.
"""
import array
import base64
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import tempfile
import threading
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HEX_TEST_BIN", ROOT / "target/debug/hex-helper"))
MSE = """<!doctype html><meta charset="utf-8"><title>Player</title>
<div id="movie_player"><video class="html5-main-video" width="640" height="360" controls></video></div>
<script>
const v = document.querySelector("video"), m = new MediaSource();
v.src = URL.createObjectURL(m);
m.onsourceopen=async()=>{
 const parts=[['video/webm;codecs="vp8"','/v.webm'],['audio/webm;codecs="opus"','/a.webm']];
 await Promise.all(parts.map(async ([type,url])=>{
   const d=m.addSourceBuffer(type),buf=await(await fetch(url)).arrayBuffer();
   return new Promise(resolve=>{d.onupdateend=resolve;d.appendBuffer(buf)})
 }));
 m.endOfStream();URL.revokeObjectURL(v.src);
};
</script>"""
PORT = """()=>{
 const v=document.querySelector("video");window.clip=v;
 const original=Element.prototype.attachShadow;
 Element.prototype.attachShadow=function(o){window.root=original.call(this,o);return root};
 window.replay=()=>root.querySelector('video');
 window.chrome=window.chrome||{};
 window.chrome.runtime={id:"test",onMessage:{addListener(l){window.listener=l}},
   connect(){let callback;return {
     async postMessage(data){for(const packet of await window.rpc(data))callback(packet)},
     disconnect(){},onMessage:{addListener(l){callback=l}},onDisconnect:{addListener(){}}}}};
 window.statusNow=()=>{
   let value;
   window.listener({channel:'hex-captions',op:'status'},{id:'test'},r=>{value=r});
   return value
 };
 window.send=(op,lead=0)=>new Promise(resolve=>window.listener(
   {channel:'hex-captions',op,lead,speech:lead>=10?"smart":"hex",sourceLanguage:lead===16?"tr":"auto",targets:lead>=10?["en"]:["en","tr"],keep:lead!==16},
   {id:"test"},resolve));
}"""


def media(site):
    site.mkdir()
    (site / "index.html").write_text(MSE)
    ffmpeg = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    sp.run([*ffmpeg, "sine=frequency=440:duration=18", "-c:a", "libopus", site / "a.webm"], check=True)
    sp.run([*ffmpeg, "testsrc=size=320x180:rate=12:duration=18", "-c:v", "libvpx",
            "-pix_fmt", "yuv420p", "-threads", "2", "-cpu-used", "8", "-deadline", "realtime", "-g", "12", site / "v.webm"], check=True)


def fixtures(home):
    rt = home / ".local/share/tihulu-tv-center"
    ai = rt / "ai-runtime"
    pair = home / ".local/share/argos-translate/packages/translate-en_tr"
    for folder in (rt / "tv_center", rt / "textcenter", ai / "bin", pair):
        folder.mkdir(parents=True)
    for f in (ai / ".tihulu-owned-ai-runtime", ai / ".tihulu-argos-ready",
              rt / "tv_center/translation_worker.py", rt / "tv_center/cuda_faster_whisper.py",
              rt / "textcenter/compute.py"):
        f.touch()
    (pair / "metadata.json").write_text('{"from_code":"en","to_code":"tr"}')
    translator = ai / "bin/python3"
    translator.write_text("""#!/usr/bin/env python3
import sys,json
assert sys.argv[-1]=='--serve-argos'
for line in sys.stdin:
    msg=json.loads(line)
    assert msg['source']=='en' and msg['target']=='tr'
    print(json.dumps({'translated':'Türkçe altyazı'}),flush=True)
""")
    translator.chmod(0o700)
    stub = home / "hex"
    stub.write_text('#!/bin/sh\necho "This is an example of a sentence spoken by a person in the English language."\n')
    stub.chmod(0o700)
    # No TR -> EN text worker. Require the speech translator to do a second pass.
    (rt/"ggml-small.bin").write_bytes(b"lmgg"+b"A"*1048576)
    cli=rt/"whisper-runtime/build/bin/whisper-cli"
    cli.parent.mkdir(parents=True)
    cli.write_text("""#!/usr/bin/env python3
import sys,pathlib
a=sys.argv
translation="--translate" in a
assert a[a.index("-l")+1]==("tr" if translation else "auto")
print("auto-detected language: tr",file=sys.stderr)
pathlib.Path(a[a.index("-of")+1]+".txt").write_text("Good morning" if translation else "Günaydın")
""")
    cli.chmod(0o700)


def check(url, host):
    samples, errors = [], []

    def next_packet():
        size, = struct.unpack("=I", host.stdout.read(4))
        return json.loads(host.stdout.read(size))

    def rpc(data):
        if data['op'] == "pcm":
            samples.append(max(array.array("h", base64.b64decode(data["data"]))))
        if data['op']=="save" and any("Günaydın" in r["text"] for r in data["cues"]):
            assert any("Günaydın" in r["text"] and "Good morning" in r["text"] for r in data["cues"])
        payload = json.dumps(data).encode()
        host.stdin.write(struct.pack("=I", len(payload)) + payload)
        host.stdin.flush()
        result = [next_packet()]
        if result[0].get("translating"):
            while not result[-1].get("done"):
                result.append(next_packet())
        return result

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("HEX_TEST_BROWSER"), headless=True,
                                     args=["--disable-dev-shm-usage", "--disable-background-networking"])
        page = browser.new_page()
        page.set_default_timeout(16000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.expose_function("rpc", rpc)
        for lead in (6, 0, 10, 16):
            page.goto(url)
            page.wait_for_function("document.querySelector('video').readyState>=2")
            page.evaluate(PORT)
            page.add_script_tag(path=str(ROOT / "extension/appearance.js"))
            page.add_script_tag(path=str(ROOT / "extension/video.js"))
            page.mouse.click(100, 510)
            page.evaluate("clip.play()")
            if lead==16:
                page.evaluate("""()=>{
                  window.tr=clip.addTextTrack("subtitles","Turkish","tr");
                  tr.addCue(new VTTCue(0,20,"Günaydın"));tr.mode="showing"
                }""")
            assert page.evaluate('n=>send("on",n)', lead)["active"]
            if lead==16:
                assert page.evaluate("tr.mode==='hidden'")
                page.evaluate("tr.mode='showing'")
                page.wait_for_function("tr.mode==='hidden'")
            if lead:
                page.wait_for_function("clip.muted && clip.currentTime>1")
                assert page.evaluate("replay().paused && replay().hidden")
                page.wait_for_function("!replay().paused && !replay().hidden && replay().currentTime>0.15",timeout=24000)
                assert lead - .7 < page.evaluate("clip.currentTime-replay().currentTime") < lead + 3
            if lead==16:
                page.wait_for_function("root.textContent.includes('Good morning')")
                assert page.evaluate("!root.textContent.includes('Günaydın') && tr.mode==='hidden'")
                assert page.evaluate("statusNow().language==='tr'")
            elif lead==10:
                page.wait_for_function("root.textContent.includes('Günaydın') && root.textContent.includes('Good morning')")
                status=page.evaluate('send("status")')
                assert status["language"]=="tr" and "Whisper → EN" in status["message"],status
            else:
                page.wait_for_function("root.textContent.includes('Türkçe altyazı')")
                assert page.evaluate('send("status")')["language"] == "en"
            assert max(samples) > 500
            if lead==6:
                page.evaluate("clip.pause()")
                page.wait_for_function("replay().paused")
                page.evaluate("clip.play()")
                page.wait_for_function("!replay().paused")
                page.evaluate("()=>{clip.pause();clip.currentTime=13}")
                page.wait_for_function("statusNow().phase==='seekPaused'")
                page.evaluate("clip.play()")
                page.wait_for_function("clip.ended && !replay().paused")
                page.wait_for_function("!statusNow().active")
                assert not page.evaluate("statusNow().error")
            else:
                assert not page.evaluate('send("off")')["active"]
            if lead==16:
                assert page.evaluate("tr.mode==='showing'")
            assert page.evaluate("!clip.muted")
            assert page.evaluate('send("status")')["count"] > 0
            assert page.evaluate('send("save")')["count"] == 0
            assert not errors, errors
            print("PASS", lead, "seconds of delay, local MSE, audio, two languages, archive")
        alternatives(browser,url,errors)
        browser.close()


def alternatives(browser, url, errors):
    """Use standard timed tracks and local media. The local clip is unencrypted.
    We attach a real EME MediaKeys object and simulate extension messaging. No encrypted material or loopback."""
    page = browser.new_page()
    page.set_default_timeout(6500)
    page.on("pageerror", lambda e: errors.append(str(e)))
    def ready(drm=True):
        page.goto(url)
        page.wait_for_function("document.querySelector('video').readyState>=2")
        page.evaluate(PORT)
        page.evaluate("""async drm=>{
          window.calls=[];window.portCloses=0;window.captured=0;
          chrome.runtime.getURL=name=>"chrome-extension://test/"+name;
          chrome.runtime.connect=({name})=>{
            let callback;
            return {onMessage:{addListener(f){callback=f;if(name==="monitor")window.fire=f}},
              onDisconnect:{addListener(){}},disconnect(){portCloses++},postMessage(m){
                calls.push(m);
                if(m.op==="save"){window.saved=m.cues;callback({id:m.id,saved:m.cues.length})}
                else if(m.op==="cue"&&m.language==="tr"){
                  callback({id:m.id,text:m.text,language:"tr",translating:true});
                  setTimeout(()=>{if(!window.noTarget)callback({event:"translation",id:m.id,text:"Good morning",target:"en",engine:"argos"});
                       callback({event:"translation",id:m.id,done:true,missing:window.noTarget?["en"]:[]})},650)
                }
                else if(m.op==="cue"){
                  callback({id:m.id,text:m.text,language:"en",translating:true});
                  setTimeout(()=>{callback({event:"translation",id:m.id,text:"Merhaba",target:"tr",engine:"argos"});
                       callback({event:"translation",id:m.id,done:true,missing:[]})},50)
                } else setTimeout(()=>callback({id:m.id,backend:"Test",closed:m.op==="close"}),10)
              }}
          };
          window.request=(data,url=chrome.runtime.getURL("popup.html"))=>new Promise(resolve=>listener(
            {channel:"hex-captions",op:"on",lead:6,speech:"hex",sourceLanguage:"en",targets:["tr"],keep:true,...data},
            {id:"test",url},resolve));
          if(drm){
            const access=await navigator.requestMediaKeySystemAccess("org.w3.clearkey",
              [{videoCapabilities:[{contentType:'video/webm; codecs="vp8"'}]}]);
            await clip.setMediaKeys(await access.createMediaKeys())
          }
          clip.captureStream=()=>{captured++;throw new Error('Unsupported')};
          window.add=(lang,line,mode="disabled")=>{
           const track=clip.addTextTrack("subtitles",lang,lang);
           track.mode=mode;track.addCue(new VTTCue(0,5,line));return track
          };
        }""",drm)
        page.add_script_tag(path=str(ROOT / "extension/appearance.js"))
        page.add_script_tag(path=str(ROOT / "extension/video.js"))
        page.mouse.click(100, 510)
        page.evaluate("clip.play()")

    for unavailable in [True, False]:
        ready()
        page.evaluate("""missing=>{
          window.noTarget=missing;
          window.tr=add("tr","Günaydın","showing");
          window.seenLines=[];
          request({sourceLanguage:"tr",targets:["en"],keep:false});
          window.observe=setInterval(()=>seenLines.push(root.querySelector("div span").textContent),20)
        }""",unavailable)
        page.wait_for_function("calls.some(x=>x.op==='cue')")
        page.wait_for_timeout(950)
        page.evaluate("clearInterval(observe)")
        assert page.evaluate("seenLines.length>12&&!seenLines.some(t=>t.includes('Günaydın'))&&tr.mode==='hidden'")
        assert page.evaluate("seenLines.includes('Good morning')") != unavailable
        result=page.evaluate("send('off')")
        assert result["count"]==int(not unavailable), result
        assert page.evaluate("tr.mode==='showing'")
        if not unavailable:
            page.evaluate("send('save')")
            assert page.evaluate("saved.length===1 && saved[0].text==='Good morning'")
    print("PASS English only during delayed or unavailable translation, including Save")
    ready()
    page.evaluate("""()=>{window.en=add('en-US','<b>Hello</b>','showing');window.tr=add('tr','Merhaba')}""")
    state=page.evaluate("request({})")
    assert state["drm"] and state["kind"]=="tracks" and state["count"]==1, state
    assert page.evaluate("""!captured && !calls.length && root.textContent.includes("Hello")
        && root.textContent.includes("Merhaba") && !clip.muted && !clip.paused && replay().hidden""")
    page.evaluate("send('off')")
    assert page.evaluate('en.mode==="showing" && tr.mode==="disabled"')
    ready()
    state=page.evaluate('request({})')
    assert state["phase"]=="permission" and not page.evaluate('calls.length+captured')
    page.evaluate("""()=>{window.en=add('en','Sample');en.addCue(new VTTCue(5,9,"Future line"))}""")
    page.wait_for_function("root.textContent.includes('Merhaba') && calls.filter(m=>m.op==='cue').length===2")
    assert page.evaluate("!captured && statusNow().count===1 && !root.textContent.includes('Future line')")
    page.evaluate("clip.currentTime=6")
    page.wait_for_function("root.textContent.includes('Future line') && statusNow().count===2")
    page.evaluate("send('off')")
    assert page.evaluate("en.mode==='disabled'")
    ready(False)
    page.evaluate("request({})")
    page.wait_for_function("captured===1 && statusNow().phase==='permission'")
    assert page.evaluate("!clip.muted && !clip.paused && !statusNow().drm")
    page.evaluate("send('off')")
    ready(False)
    page.evaluate("""()=>{add('en','Late protection');request({targets:[]});
      clip.dispatchEvent(new Event('encrypted'))}""")
    page.wait_for_function("statusNow().drm && root.textContent.includes('Late protection')")
    assert page.evaluate("!captured && !clip.paused && !clip.muted")
    page.evaluate("send('off')")
    ready()
    state=page.evaluate('request({})')
    page.evaluate("""()=>{window.grant={op:'allowSystem',sessionKey:statusNow().sessionKey,permit:'dummy'};
     request(grant,"https://invalid.test");request({...grant,sessionKey:"wrong"})}""")
    assert page.evaluate("!calls.length && !captured")
    state=page.evaluate("request(grant)")
    assert state["kind"]=="monitor" and "permit" not in str(state) and "dummy" not in str(state)
    page.wait_for_function("calls.some(x=>x.op==='pulse'&&x.playing)")
    page.evaluate("""fire({event:"system",epoch:1,text:"Output one",language:"en",id:-1,lag:440})""")
    page.wait_for_function("root.textContent.includes('Output one') && root.textContent.includes('3.4')")
    page.evaluate("clip.pause()")
    page.wait_for_function("calls.at(-1).playing===false")
    page.evaluate("clip.play()")
    page.wait_for_function("calls.at(-1).playing && calls.at(-1).epoch>=3")
    page.evaluate("fire({event:'system',epoch:1,id:-2,text:'Stale data'})")
    assert page.evaluate("statusNow().count===1")
    page.evaluate("""()=>{Object.defineProperty(document,'hidden',{value:true});
      document.dispatchEvent(new Event("visibilitychange"))}""")
    page.wait_for_function("portCloses===1")
    assert page.evaluate("!statusNow().active && portCloses===1 && !captured && !calls.some(x=>x.op==='pcm')")
    assert not errors, errors
    page.close()
    print("PASS EME signals, blocked audio, native EN/TR, delayed CC, lookahead, seek, consent, pause and tab switch")



def main():
    with tempfile.TemporaryDirectory() as h:
        home, site = Path(h), Path(h) / "web"
        media(site)
        fixtures(home)
        env = dict(os.environ, HOME=h, XDG_RUNTIME_DIR=h+"/run", XDG_CONFIG_HOME=h+"/.config",
                   XDG_DATA_HOME=h+"/.local/share", TIHULU_ASSET_HOME=h,
                   TIHULU_MEDIA_PACKAGE=str(home / ".local/share/tihulu-tv-center"),
                   PATH=h+":"+os.environ["PATH"])
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=str(site)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        engine = sp.Popen([BIN, "engine"], env=env, stdout=sp.DEVNULL)
        host = sp.Popen([BIN, "native"], env=env, stdin=sp.PIPE, stdout=sp.PIPE)
        try:
            check(f"http://127.0.0.1:{server.server_port}/", host)
            items = json.loads(sp.check_output([BIN, "list"], env=env))
            assert len(items) == 4 and not any(i["shared"] for i in items)
        finally:
            host.stdin.close()
            host.wait(timeout=10)
            server.shutdown()
            server.server_close()
            engine.terminate()
            engine.wait(timeout=10)


if __name__ == "__main__":
    main()

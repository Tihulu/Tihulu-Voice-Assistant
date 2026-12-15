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
   {channel:'hex-captions',op,lead,speech:lead===10?"smart":"hex",sourceLanguage:"auto",targets:lead===10?["en"]:["en","tr"],keep:true},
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
        for lead in (6, 0, 10):
            page.goto(url)
            page.wait_for_function("document.querySelector('video').readyState>=2")
            page.evaluate(PORT)
            page.add_script_tag(path=str(ROOT / "extension/video.js"))
            page.mouse.click(100, 510)
            page.evaluate("clip.play()")
            assert page.evaluate('n=>send("on",n)', lead)["active"]
            if lead:
                page.wait_for_function("clip.muted && clip.currentTime>1")
                assert page.evaluate("replay().paused && replay().hidden")
                page.wait_for_function("!replay().paused && !replay().hidden && replay().currentTime>0.15")
                assert lead - .7 < page.evaluate("clip.currentTime-replay().currentTime") < lead + 3
            if lead==10:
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
            assert page.evaluate("!clip.muted")
            assert page.evaluate('send("status")')["count"] > 0
            assert page.evaluate('send("save")')["count"] == 0
            assert not errors, errors
            print("PASS", lead, "seconds of delay, local MSE, audio, two languages, archive")
        browser.close()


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
            assert len(items) == 3 and not any(i["shared"] for i in items)
        finally:
            host.stdin.close()
            host.wait(timeout=10)
            server.shutdown()
            server.server_close()
            engine.terminate()
            engine.wait(timeout=10)


if __name__ == "__main__":
    main()

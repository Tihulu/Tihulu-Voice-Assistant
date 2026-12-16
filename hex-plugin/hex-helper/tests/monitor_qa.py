# SPDX-License-Identifier: AGPL-3.0-only
"""Linux QA with a local clip, EME MediaKeys, real popup, bridge and Rust engine.
Simulated extension API and output device. Optional HEX_QA_WAV (16kHz mono
PCM16) and HEX_QA_MODEL exercise an installed whisper.cpp command.
"""
import asyncio
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import threading
import time
import wave
from playwright.async_api import async_playwright
from browser_qa import ROOT, BIN, media

ORIGIN = "chrome-extension://bccidkieaiejhikfjhdgonejgnbldjbp"
SHIM = """async manifest=>{
 const v=document.querySelector("video");
 v.style="position:absolute;left:384px;top:10px";
 const access=await navigator.requestMediaKeySystemAccess("org.w3.clearkey",
   [{videoCapabilities:[{contentType:'video/webm; codecs="vp8"'}]}]);
 await v.setMediaKeys(await access.createMediaKeys());
 v.captureStream=()=>{throw Error("Unexpected video capture")};
 const attach=Element.prototype.attachShadow;
 Element.prototype.attachShadow=function(o){window.layer=attach.call(this,o);return layer};
 const event=()=>{const entries=[];return {addListener(f){entries.push(f)},fire(d){entries.forEach(f=>f(d))}}};
 window.chrome=window.chrome||{};
 const runtime=chrome.runtime={id:"test",getManifest:()=>manifest,
   getURL:name=>location.origin+"/"+name,onConnect:event(),
   onMessage:{addListener:fn=>window.fromPopup=fn},
   connect({name}){
     const a=event(),b=event(),c=event();
     const port={name,sender:{id:"test",frameId:0,tab:{id:5}},
        onMessage:a,onDisconnect:c,postMessage:b.fire,disconnect:c.fire};
     runtime.onConnect.fire(port);
     return {onMessage:b,onDisconnect:c,postMessage:a.fire,disconnect:c.fire}
   }};
 chrome.tabs={query:async()=>[{id:5}],sendMessage:async(id,data)=>new Promise(resolve=>{
    fromPopup(data,{id:"test",url:runtime.getURL("popup.html")},resolve)
 })};
 chrome.scripting={executeScript:async()=>{}};
 const get=window.fetch;
 window.fetch=async (url,params)=>{
    if(url===runtime.getURL("desktop.json")||url.endsWith("/browser/captions"))
      return new Response(JSON.stringify(await testLink({url,params})));
    return get(url,params)
 };
}"""


def fixture(home, env):
    for name, body in {
        "pactl": """#!/bin/sh
case "$*" in
 *list*) echo '[{"name":"test.monitor"},{"name":"microphone"}]' ;;
 get-default-sink) echo test ;;
 *) echo microphone ;;
esac
""",
        "pw-record": "#!/bin/sh\nexit 1\n",
        "parec": """#!/usr/bin/env python3
import sys,time,pathlib
assert '--device=test.monitor' in sys.argv
home=pathlib.Path.home()
(home/'called').touch()
while True:
 for clip in [(home/'signal').read_bytes(),bytes(96000)]:
  for i in range(0,len(clip),3200):
   sys.stdout.buffer.write(clip[i:i+3200])
   sys.stdout.flush()
   time.sleep(.095)
""",
        "hex": "#!/bin/sh\necho 'System audio received'\n",
    }.items():
        program=home/name
        program.write_text(body)
        program.chmod(0o700)
    env["PATH"]=str(home)+":"+env["PATH"]
    if os.environ.get("HEX_QA_WAV"):
        with wave.open(os.environ["HEX_QA_WAV"]) as src:
            assert (src.getnchannels(),src.getframerate(),src.getsampwidth())==(1,16000,2)
            signal=src.readframes(48000).ljust(96000,b"\0")
        models=home/".local/share/tihulu-tv-center/models"
        models.mkdir(parents=True)
        model=Path(os.environ["HEX_QA_MODEL"])
        (models/model.name).write_bytes(model.read_bytes())
    else:
        signal=b"\0\x40"*48000
    (home/"signal").write_bytes(signal)


async def exercise(home, url, flat):
    pair=json.loads((flat/"desktop.json").read_text())
    target=f"http://127.0.0.1:{pair['port']}/browser/captions"
    sent=[]
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("HEX_TEST_BROWSER"),
            headless=True,args=["--disable-dev-shm-usage","--disable-background-networking"])
        page=await browser.new_page(viewport={"width":1050,"height":620})
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.set_default_timeout(45000 if os.environ.get("HEX_QA_WAV") else 12000)
        async def test_link(request):
            if request["url"]==url+"desktop.json":
                return pair
            assert request["url"]==target
            params=request["params"]
            op=json.loads(params["body"])["op"]
            sent.append(op)
            response=await page.request.post(target,data=params["body"],
                headers={**params["headers"],"Origin":ORIGIN},timeout=10000)
            return await response.json()

        await page.expose_function("testLink",test_link)
        await page.goto(url)
        await page.wait_for_function("document.querySelector('video').readyState>=2")
        await page.evaluate(SHIM,json.loads((flat/"manifest.json").read_text()))
        html=(flat/"popup.html").read_text()
        await page.evaluate("""html=>{
           const parsed=new DOMParser().parseFromString(html,"text/html");
           document.head.append(parsed.querySelector("style"));
           parsed.querySelectorAll("script,img").forEach(e=>e.remove());
           document.body.append(...parsed.body.childNodes)
        }""",html)
        await page.add_style_tag(path=str(flat/"appearance.css"))
        for f in ["transport","bridge","appearance","video","popup"]:
            await page.add_script_tag(content="(()=>{\n"+(flat/(f+".js")).read_text()+"\n})()")
        await page.wait_for_selector("#retry:enabled")
        await page.click("#tr")
        await page.select_option("#source","tr" if os.environ.get("HEX_QA_WAV") else "en")
        await page.select_option("#speech","media" if os.environ.get("HEX_QA_WAV") else "hex")
        if os.environ.get("HEX_QA_WAV"):
            await page.select_option("#compute","cpu")
            await page.evaluate("document.querySelector('video').playbackRate=.3")
        await page.evaluate("document.querySelector('video').play()")
        await page.click("#toggle")
        await page.wait_for_selector("#allow:enabled")
        assert "DRM" in await page.inner_text("#status")
        assert not (home/"called").exists() and "permit" not in sent
        await page.evaluate("document.querySelector('#allow').click()")
        assert "permit" not in sent
        await page.click("#allow")
        try:
            await page.wait_for_function("layer.querySelector('div span').textContent.length>0")
        except Exception:
            print("Status",await page.inner_text("#status"),sent,errors)
            raise
        caption=await page.evaluate("layer.querySelector('div span').textContent")
        if not os.environ.get("HEX_QA_WAV"):
            assert caption=="System audio received",caption
        assert sent.count("permit")==1 and "pcm" not in sent and "pulse" in sent
        assert "permit" not in await page.evaluate("JSON.stringify(localStorage)")
        await page.click("#toggle")
        await page.wait_for_selector("#save:enabled")
        await page.click("#save")
        await page.wait_for_function("document.querySelector('#status').textContent.includes('kaydedildi')")
        assert "close" in sent and "save" in sent and not errors,errors
        print("PASS popup → EME → consent → Rust → overlay → stop → save",repr(caption))
        await browser.close()


def main():
    binary=BIN
    with tempfile.TemporaryDirectory() as h:
        home=Path(h)
        site=home/"web"
        media(site)
        pkg=home/".var/app/com.brave.Browser"
        (pkg/"config/BraveSoftware/Brave-Browser/Default").mkdir(parents=True)
        env=dict(os.environ,HOME=h,XDG_RUNTIME_DIR=h+"/run",XDG_CONFIG_HOME=h+"/.config",
                 XDG_DATA_HOME=h+"/.local/share",HEX_HELPER_NO_LAUNCH="1",HEX_HELPER_BINARY=str(BIN))
        fixture(home,env)
        if os.environ.get("HEX_QA_INSTALLER"):
            env.pop("HEX_HELPER_BINARY")
            sp.run(["bash",os.environ["HEX_QA_INSTALLER"]],env=env,check=True)
            binary=home/".local/bin/hex-helper"
        else:
            sp.run(["bash",ROOT/"install.sh"],env=env,check=True)
        server=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(SimpleHTTPRequestHandler,directory=str(site)))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        proc=sp.Popen([binary,"engine"],env=env,stdout=sp.DEVNULL)
        try:
            flat=pkg/"data/hex-helper/brave"
            for _ in range(100):
                if (flat/"desktop.json").is_file(): break
                time.sleep(.05)
            asyncio.run(exercise(home,f"http://127.0.0.1:{server.server_port}/",flat))
            assert len(json.loads(sp.check_output([binary,"list"],env=env)))==1
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            server.shutdown()
            server.server_close()


if __name__=="__main__":
    main()

# SPDX-License-Identifier: AGPL-3.0-only
"""Test the real popup and desktop styles with Chromium in an isolated profile.
Run beside browser_qa.py with the same HEX_TEST_BROWSER and HEX_TEST_BIN.
Set HEX_QA_IMAGES to an existing directory to retain preview screenshots.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright
from browser_qa import ROOT, BIN, PORT, media

SHIM = """() => {
 chrome.runtime.getURL=name=>"chrome-extension://test/"+name;
 chrome.tabs={query:async()=>[{id:1}],sendMessage:async(id,data)=>new Promise(resolve=>
  listener(data,{id:"test",url:chrome.runtime.getURL("popup.html")},resolve))};
 chrome.scripting={executeScript:async()=>{}};
 window.HexTransport={probe:async()=>({info:{version:"0.9.2"},mode:"flatpak"})};
 const track=clip.addTextTrack("subtitles","Türkçe","tr");
 track.mode="showing";track.addCue(new VTTCue(0,30,"Gece bizim."));
 window.track=track;
 window.styleOfCaption=()=>{
  const box=root.querySelector("div span"), line=box.parentElement, ink=box.firstElementChild;
  return {opacity:getComputedStyle(ink).opacity,fill:getComputedStyle(box).backgroundColor,
   color:getComputedStyle(ink).color,edge:getComputedStyle(ink).textShadow,
   bottom:line.style.bottom,font:line.style.fontFamily,size:getComputedStyle(line).fontSize}
 };
}"""


def shot(page, name, popup=False):
    if folder := os.environ.get("HEX_QA_IMAGES"):
        clip = {"x": 0, "y": 0, "width": 384, "height": 600} if popup else None
        page.screenshot(path=str(Path(folder) / (name + ".png")), clip=clip)


def set_value(page, key, value):
    page.locator(f'[data-hh="{key}"]').evaluate("""(e,v)=>{
      e.value=v;
      for(const type of ["input","change"])e.dispatchEvent(new Event(type,{bubbles:true}))
    }""", value)


def popup(browser, url, errors):
    page = browser.new_page(viewport={"width": 1110, "height": 640})
    page.set_default_timeout(15000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    for attempt in range(2):
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_function("document.querySelector('video').readyState>=2")
        page.evaluate(PORT)
        page.evaluate(SHIM)
        page.evaluate("""html=>{
           document.querySelector('#movie_player').style.cssText="position:absolute;left:405px;top:50px";
           const parsed=new DOMParser().parseFromString(html,"text/html");
           document.head.append(parsed.querySelector("style"));
           parsed.querySelectorAll("script").forEach(e=>e.remove());
           document.body.append(...parsed.body.childNodes)
        }""", (ROOT / "extension/popup.html").read_text())
        page.add_style_tag(path=str(ROOT / "extension/appearance.css"))
        for f in ["appearance", "video", "popup"]:
            if attempt and f == "popup":
                page.evaluate("""() => {
                    const send=chrome.tabs.sendMessage;
                    window.sampleStatus={active:true,phase:"live",backend:"Whisper · ggml-small.bin · CPU · CUDA · libcublas missing / Vulkan · no GPU backend"};
                    chrome.tabs.sendMessage=(id,m)=>m.op==="status" && window.sampleStatus ?
                        Promise.resolve(window.sampleStatus) : send(id,m);
                }""")
            text = (ROOT / "extension" / (f+".js")).read_text()
            page.add_script_tag(content="(()=>{\n"+text+"\n})()")
        if attempt:
            page.locator("#gpuNote").filter(has_text="CUDA · libcublas missing").wait_for()
            assert "Vulkan · no GPU backend" in page.locator("#gpuNote").inner_text()
            page.evaluate("window.sampleStatus.backend='Whisper · ggml-small.bin · GPU · CUDA'")
            page.locator("#gpuNote").wait_for(state="hidden")
            assert page.locator("#hardware").text_content() == "GPU · CUDA"
            page.evaluate("window.sampleStatus=null")
        page.wait_for_selector("#retry:enabled")
        if attempt:
            page.click("#look")
            assert page.input_value('[data-hh="size"]') == "24"
            assert page.input_value('[data-hh="color"]') == "#ffe769"
            page.click(".hh-reset")
            assert page.is_checked('[data-hh="auto"]')
            page.click("#en")
            assert page.locator(".hh-sample").inner_text() == "The night is ours."
            break
        page.click("#tr")
        page.click("#englishOnly")
        assert not page.is_checked("#keep")
        page.check("#keep")
        page.click("#englishOnly")
        assert not page.is_checked("#keep")
        shot(page, "main", True)
        page.click("#original")
        page.select_option("#input", "tracks")
        page.evaluate("clip.play()")
        page.click("#toggle")
        page.wait_for_function("statusNow().active && root.textContent.includes('Gece bizim.')")
        before = page.evaluate("[statusNow().sessionKey,clip.currentTime]")
        page.click("#tools")
        page.select_option("#pace", "relaxed")
        page.evaluate("()=>{const f=document.querySelector('#offset');f.value='400';f.dispatchEvent(new Event('input'))}")
        page.wait_for_function("statusNow().options.syncMs===400 && statusNow().options.reading==='relaxed'")
        assert page.evaluate("statusNow().sessionKey")==before[0]
        shot(page,"timing",True)
        page.click("#timingReset")
        page.click("#tools")
        page.click("#look")
        assert page.locator(".hh-sample").inner_text() == "Gece bizim."
        assert page.locator("[data-hh=size]").is_enabled()
        page.get_by_text("Yüksek kontrast", exact=True).click()
        set_value(page, "font", "Georgia")
        set_value(page, "size", 24)
        set_value(page, "edge", "outline")
        set_value(page, "opacity", 80)
        set_value(page, "background", "#123456")
        set_value(page, "boxOpacity", 60)
        set_value(page, "bottom", 25)
        page.wait_for_function("styleOfCaption().bottom==='25%'")
        style = page.evaluate("styleOfCaption()")
        print("Video", style, flush=True)
        assert style["size"] == "32px" and style["font"].startswith("Georgia")
        assert style["color"] == "rgb(255, 231, 105)" and style["opacity"] == "0.8"
        assert style["edge"] != "none" and style["fill"] == "rgba(18, 52, 86, 0.6)"
        assert not page.is_checked('[data-hh="auto"]')
        shot(page, "popup", True)
        shot(page, "live")
        assert page.evaluate("statusNow().sessionKey") == before[0]
        assert page.evaluate("!clip.paused && clip.currentTime") > before[1]
        assert page.evaluate("document.querySelector('.hh-editor').getBoundingClientRect().bottom") < 600
        # Reject untrusted values and keep the live tab's session unchanged.
        assert page.evaluate("""()=>{const a=HexAppearance.normalize({size:9000,background:"url(fake)",
          font:"__proto__",edge:"constructor",opacity:-3,bottom:400});
          return a.size===44&&a.background==="#080e17"&&a.font==="system"&&
            a.edge==="none"&&a.opacity===10&&a.bottom===55}""")
        page.keyboard.press("Escape")
        page.click("#toggle")
        assert page.evaluate("!statusNow().active && track.mode==='showing'")
    page.close()


def wait_desktop(page):
    # The desktop CSP intentionally disables eval-style polling.
    for _ in range(160):
        if page.evaluate("typeof connected!=='undefined' && connected"):
            return
        page.wait_for_timeout(50)
    raise AssertionError("Desktop did not connect")


def desktop(browser, directory, errors):
    home = directory / "home"
    home.mkdir()
    # A fixture for the English caption test. Only report an active backend
    # when the actual desktop request sets all short translation flags.
    model = home / "data/jarvis/hex-helper/models/ggml-small.bin"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"lmgg" + bytes(1048576))
    backend = home / "whisper-cli-cuda"
    backend.write_text("""#!/usr/bin/env python3
import sys, pathlib
a = sys.argv
assert '-ng' not in a and '--translate' in a and '-ojf' in a and a[a.index('-l')+1]=='tr'
print('whisper_backend_init_gpu: using CUDA0 backend',file=sys.stderr)
pathlib.Path(a[a.index('-of')+1]+'.txt').write_text('Test')
""")
    backend.chmod(0o700)
    runtime = home / "run"
    runtime.mkdir(mode=0o700)
    env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home / "data"),
               XDG_CONFIG_HOME=str(home / "config"), XDG_RUNTIME_DIR=str(runtime),
               PATH=str(home)+os.pathsep+os.environ["PATH"])
    process = sp.Popen([str(BIN), "engine"], env=env, stdout=sp.DEVNULL)
    try:
        info = runtime / "hex-helper-run/engine.json"
        for _ in range(150):
            if info.is_file():
                break
            time.sleep(.04)
        settings = json.loads(info.read_text())
        url = f'http://127.0.0.1:{settings["port"]}/#{settings["token"]}'
        page = browser.new_page(viewport={"width": 1360, "height": 800})
        page.set_default_timeout(25000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, wait_until="domcontentloaded")
        wait_desktop(page)
        page.locator("#market").evaluate("b=>b.click()")
        page.wait_for_selector(".aiMarket .marketGrid")
        assert page.locator(".marketGrid select").count()==4
        shot(page,"market")
        page.locator(".marketTabs button").nth(1).click()
        assert page.locator(".modelRow").count()==7
        shot(page,"catalog")
        page.locator(".marketTabs button").nth(2).click()
        page.locator(".marketPane button").nth(1).click()
        page.locator(".marketNotice").filter(has_text="GPU · CUDA").wait_for()
        shot(page,"gpu")
        page.locator(".marketTabs button").first.click()
        page.locator(".marketGrid select").nth(2).select_option("whisper")
        page.locator(".aiMarket .primary").click()
        page.wait_for_selector(".marketNotice:not([hidden])")
        assert page.evaluate("cfg.captionTranslator==='whisper'")
        page.evaluate("closeDialog()")
        page.locator("#captionStyle").evaluate("b=>b.click()")
        set_value(page, "size", 22)
        set_value(page, "color", "#abcdee")
        set_value(page, "boxOpacity", 0)
        page.evaluate("saveQueue")
        shot(page, "desktop")
        page.evaluate("closeDialog()")
        page.goto("about:blank", wait_until="commit")
        page.goto(url, wait_until="domcontentloaded")
        wait_desktop(page)
        assert page.evaluate("captionStyle.size===22 && captionStyle.color==='#abcdee'")
        # A regular popup simulates a platform without documentPictureInPicture.
        page.evaluate("Object.defineProperty(window,'documentPictureInPicture',{value:null})")
        with page.expect_popup() as popup_info:
            page.click("#captions")
        win = popup_info.value
        win.on("pageerror", lambda e: errors.append(str(e)))
        win.set_viewport_size({"width": 625, "height": 270})
        win.wait_for_selector(".captionSheet")
        assert win.locator(".captionSheet").evaluate("e=>e.style.fontSize") == "22pt"
        win.get_by_text("Aa", exact=True).click()
        set_value(win, "size", 28)
        win.get_by_text("‹ Aa", exact=True).click()
        assert win.locator(".captionSheet").evaluate("e=>e.style.fontSize") == "28pt"
        page.evaluate("saveQueue")
        assert page.evaluate("cfg.captionStyle.size===28")
        shot(win, "floating")
        win.close()
        page.close()
    finally:
        process.terminate()
        process.wait(timeout=10)


def main():
    errors = []
    with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
        directory = Path(work)
        media(directory / "site")
        (directory / "site" / "icon.svg").write_bytes((ROOT / "ui/icon.svg").read_bytes())
        browser = pw.chromium.launch(executable_path=os.environ.get("HEX_TEST_BROWSER"), headless=True,
            args=["--disable-dev-shm-usage", "--disable-background-networking"])
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(directory / "site"))) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                popup(browser, f"http://127.0.0.1:{server.server_port}/", errors)
            finally:
                server.shutdown()
        desktop(browser, directory, errors)
        browser.close()
    assert not errors, errors
    print("PASS popup, live captions, persistence, EN/TR, reset, desktop and floating window")


if __name__ == "__main__":
    main()

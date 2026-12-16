# SPDX-License-Identifier: AGPL-3.0-only
"""Playback regression with Chromium, FFmpeg and Playwright. No audio devices.

Split-track WebM plays from a local server. We delay *actual* MSE appends to
induce native waiting/playing events and sample the decoded replay signal.
Only the extension port and recognition responses are simulated.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import threading

from playwright.sync_api import sync_playwright
from browser_qa import PORT, ROOT


PLAYER = """<!doctype html><meta charset="utf-8">
<video width="640" height="360" controls></video>
<script>
const v=document.querySelector("video"),media=new MediaSource();
v.src=URL.createObjectURL(media);
media.onsourceopen=async()=>{
  const video=media.addSourceBuffer('video/webm;codecs="vp8"');
  const audio=media.addSourceBuffer('audio/webm;codecs="opus"');
  const fetchBytes=async url=>(await fetch(url)).arrayBuffer();
  const [images,tone]=await Promise.all([fetchBytes("video.webm"),fetchBytes("tone.webm")]);
  await new Promise(resolve=>{video.onupdateend=resolve;video.appendBuffer(images)});
  const long=location.search==="?long";
  const cuts=long?[CUTS[0]]:CUTS.slice();
  cuts.push(tone.byteLength);
  let pos=0,held=false;
  window.delays=[];
  function append(){
    const end=cuts.shift();
    audio.onupdateend=()=>{held=false;if(!cuts.length)media.endOfStream()};
    audio.appendBuffer(tone.slice(pos,end));pos=end
  }
  v.addEventListener("waiting",()=>{
    if(!cuts.length||held||v.currentTime<5)return;
    held=true;
    const before=replay().currentTime;
    setTimeout(()=>{
      delays.push(replay().currentTime-before);
      append()
    },long?8300:800)
  });
  append()
};
</script>"""

METER = """async ()=>{
  const r=window.r=replay(), ctx=window.testAudio=new AudioContext();
  const node=ctx.createMediaElementSource(r),analyser=ctx.createAnalyser();
  analyser.fftSize=1024;
  node.connect(analyser).connect(ctx.destination);
  await ctx.resume();
  const buf=new Float32Array(analyser.fftSize);
  const stats=window.stats={pauses:0,waiting:0,peak:0,longest:0,samples:0};
  // Inspect *every* sample on the render thread. A 12 ms polling loop can
  // miss an overlap at a packet boundary even when the peak stays high.
  const code=`
    class ToneCheck extends AudioWorkletProcessor {
      constructor(){
        super();
        this.k=2*Math.cos(2*Math.PI*440/sampleRate);
        this.a=this.b=this.samples=this.worst=this.at=0
      }
      process(inputs){
        if(this.samples>=7*sampleRate)return false;
        const signal=inputs[0][0];
        if(!signal)return true;
        for(const x of signal){
          if(!this.samples&&Math.abs(x)<.03)continue;
          // A steady sinusoid obeys x[n] = k*x[n-1] - x[n-2].
          // Skip startup and finish before the first induced network stall.
          if(++this.samples>sampleRate*.4){
            const error=Math.abs(x-this.k*this.a+this.b);
            if(error>this.worst){this.worst=error;this.at=this.samples/sampleRate}
          }
          this.b=this.a;this.a=x;
          if(this.samples>=7*sampleRate){
            this.port.postMessage({checked:this.samples,worst:this.worst,at:this.at});
            return false
          }
        }
        return true
      }
    }
    registerProcessor("tone-check",ToneCheck)`;
  const url=URL.createObjectURL(new Blob([code],{type:"text/javascript"}));
  try {await ctx.audioWorklet.addModule(url)} finally {URL.revokeObjectURL(url)}
  const meter=window.toneMeter=new AudioWorkletNode(ctx,"tone-check");
  meter.port.onmessage=e=>Object.assign(stats,e.data);
  node.connect(meter).connect(ctx.destination);
  r.addEventListener("pause",()=>{if(!r.ended)stats.pauses++});
  r.addEventListener("waiting",()=>{if(r.currentTime>.3)stats.waiting++});
  let since=null;
  window.watch=setInterval(()=>{
    if(r.currentTime<.3||r.hidden)return;
    analyser.getFloatTimeDomainData(buf);
    let peak=0;
    for(const value of buf)peak=Math.max(peak,Math.abs(value));
    stats.peak=Math.max(stats.peak,peak);
    stats.samples++;
    if(peak>.008)since=null;
    else {
      const now=performance.now();
      since??=now;
      stats.longest=Math.max(stats.longest,now-since)
    }
  },12)
}"""


def media(site):
    ff = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    sp.run([*ff, "sine=frequency=440:sample_rate=48000:duration=38",
            "-c:a", "libopus", "-cluster_time_limit", "1000", site / "tone.webm"], check=True)
    sp.run([*ff, "testsrc2=size=320x180:rate=6:duration=38",
            "-c:v", "libvpx", "-g", "6", "-threads", "2", "-cpu-used", "8",
            "-deadline", "realtime", site / "video.webm"], check=True)
    packets = json.loads(sp.check_output([
        "ffprobe", "-v", "error", "-show_entries", "packet=pts_time,pos",
        "-of", "json", site / "tone.webm"]))["packets"]
    cuts = [next(int(p["pos"]) for p in packets if float(p["pts_time"]) >= n)
            for n in (10, 18)]
    (site / "index.html").write_text(PLAYER.replace("CUTS", json.dumps(cuts)))


def check(browser, url, long):
    errors = []
    page = browser.new_page()
    page.set_default_timeout(20000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url + ("?long" if long else ""))
    page.wait_for_function("document.querySelector('video').readyState>=2")
    page.evaluate(PORT)
    page.evaluate("""() => {
      const capture=clip.captureStream.bind(clip);
      clip.captureStream=()=>window.sourceStream=capture();
      const original=AudioContext.prototype.createMediaStreamSource;
      AudioContext.prototype.createMediaStreamSource=function(s){
        window.captureContext=this;return original.call(this,s)
      };
      window.sent=[];
      window.rpc=async d=>{
        sent.push(d.op);
        return [{id:d.id,backend:"test",text:d.op==="pcm"?"Test":undefined,closed:d.op==="close"}]
      }
    }""")
    page.add_script_tag(path=str(ROOT / "extension/appearance.js"))
    page.add_script_tag(path=str(ROOT / "extension/video.js"))
    page.mouse.click(100, 510)
    page.evaluate("clip.play()")
    if not long:
        # Simulate the missing playing event after the first real network wait.
        # Neither the MSE stream nor the replay gets a synthetic resume.
        page.evaluate("""() => {
          window.skipped=0;
          clip.addEventListener("playing",e=>{
            if(clip.currentTime>8&&!skipped){ skipped++; e.stopImmediatePropagation() }
          },true)
        }""")
    page.evaluate("send('on',6)")
    page.evaluate(METER)
    page.wait_for_function("r.currentTime>.3 && !r.hidden")
    assert page.evaluate("clip.muted && clip.currentTime-r.currentTime<9")
    if long:
        page.wait_for_function("statusNow().phase==='refilling' && r.paused")
        page.wait_for_function("statusNow().phase==='playing' && !r.paused")
        assert page.evaluate("r.buffered.end(r.buffered.length-1)-r.currentTime>3")
        page.wait_for_function("r.currentTime>15")
    else:
        page.wait_for_function("delays.length===2")
        # Cover the original outage times in the replay and one eviction cycle.
        page.wait_for_function("r.currentTime>28", timeout=28000)
    stats, advances = page.evaluate("()=>{clearInterval(watch);return [stats,delays]}")
    print("long" if long else "short", stats, "replay advances (s)", advances, flush=True)
    assert stats["samples"] > 100 and stats["peak"] > .03
    assert stats.get("checked", 0) > 250000 and stats["worst"] < .006, stats
    assert page.evaluate("statusNow().phase==='playing' && statusNow().count>0")
    if long:
        assert len(advances) == 1 and advances[0] > 3
        assert stats["pauses"] == 1 and stats["waiting"] == 1
    else:
        assert page.evaluate("skipped===1")
        assert len(advances) == 2 and min(advances) > .5
        assert stats["pauses"] == stats["waiting"] == 0
        assert stats["longest"] < 100
        assert page.evaluate("r.buffered.start(0)>0 && r.buffered.start(0)<r.currentTime")
    page.evaluate("clip.pause()")
    page.wait_for_function("r.paused")
    at = page.evaluate("r.currentTime")
    page.wait_for_timeout(250)
    assert abs(page.evaluate("r.currentTime") - at) < .05
    page.evaluate("clip.play()")
    page.wait_for_function("!r.paused")
    page.evaluate("window.captured=sourceStream.getTracks()")
    result = page.evaluate("send('off')")
    assert not result["error"] and result["count"] > 0, result
    assert page.evaluate("!clip.muted && !statusNow().active && !clip.paused")
    assert page.evaluate("captured.length>0 && captured.every(t=>t.readyState==='ended')")
    assert page.evaluate("captureContext.state==='closed' && !r.isConnected && !r.hasAttribute('src')")
    page.wait_for_timeout(250)
    assert page.evaluate("sent.at(-1)==='close' && sent.filter(x=>x==='close').length===1")
    page.evaluate("testAudio.close()")
    assert not errors, errors
    page.close()


def main():
    with tempfile.TemporaryDirectory() as directory:
        media(Path(directory))
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(
                SimpleHTTPRequestHandler, directory=directory)) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(
                        executable_path=os.environ.get("HEX_TEST_BROWSER"), headless=True,
                        args=["--disable-dev-shm-usage", "--disable-background-networking"])
                    for long in (False, True):
                        check(browser, f"http://127.0.0.1:{server.server_port}/", long)
                    browser.close()
            finally:
                server.shutdown()
    print("PASS delayed audio continuity, brief stalls, buffer recovery, low-fps eviction, user pause")


if __name__ == "__main__":
    main()

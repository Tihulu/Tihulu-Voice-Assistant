// SPDX-License-Identifier: AGPL-3.0-only
// Injected only in the selected tab. No downloads, network requests or system audio.
(()=>{
 "use strict";
 if(globalThis.__tihuluCaptions)return;
 globalThis.__tihuluCaptions=true;
 const api=globalThis.browser||chrome;
 let session=null,seq=0,ui="en",message="",error=false,cues=[],label="",source="",sourcePage="",lastLanguage="",toast;
 const t=(a,b)=>ui==="tr"?b:a;
 const active=s=>session===s;
 const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 const tell=(text,bad=false)=>{message=text;error=bad};
 const status=()=>({active:!!session,count:cues.length,message,error,language:lastLanguage,
    options:session?.opt,backend:session?.backend,phase:session?.phase||"off"});
 const pageKey=()=>location.origin+location.pathname+"?"+(new URL(location.href).searchParams.get("v")||"");
 function link(onEvent=()=>{},lost=()=>{}){
  const port=api.runtime.connect({name:"captions"}),waiting=new Map();
  let closed=false;
  function end(e,failed=true){
   if(closed)return;
   closed=true;
   for(const p of waiting.values()){clearTimeout(p.timer);p.reject(Error(e))}
   waiting.clear();
   if(failed)lost(e)
  }
  port.onDisconnect.addListener(()=>end(api.runtime.lastError?.message||t("Local host disconnected.","Yerel motor bağlantısı kesildi.")));
  port.onMessage.addListener(r=>{
   if(closed)return;
   if(!r.id&&r.error)return end(r.error);
   // A fast local worker can deliver a translation in the same task as the transcript.
   if(r.event==="translation")return queueMicrotask(()=>onEvent(r));
   const p=waiting.get(r.id);if(!p)return;
   waiting.delete(r.id);clearTimeout(p.timer);
   if(r.error)p.reject(Error(r.error));else p.resolve(r)
  });
  return {close(){end("Closed",false);try{port.disconnect()}catch{}},ask(data){
    return new Promise((resolve,reject)=>{
     if(closed)return reject(Error("Disconnected"));
     const id=++seq,timer=setTimeout(()=>{waiting.delete(id);reject(Error(t("Native host timed out.","Yerel motor yanıt vermedi.")))},data.op==="start"?12000:160000);
     waiting.set(id,{resolve,reject,timer});port.postMessage({...data,id})
    })
  }}
 }
 async function save(){
  if(session||!cues.length)return status();
  const c=link();
  try{
   const sorted=cues.map(({start,end,text})=>({start,end,text})).sort((a,b)=>a.start-b.start);
   if(sorted.length>12000||new TextEncoder().encode(JSON.stringify(sorted)).byteLength>900000)throw Error(t("Too many captions for one save.","Tek kayıt için çok fazla satır."));
   const r=await c.ask({op:"save",cues:sorted,title:label});
   tell(t("Saved to History","Geçmişe kaydedildi")+" · "+r.saved);cues=[]
  }catch(e){tell(e.message,true)}finally{c.close()}
  return status()
 }
 function video(){
  const score=v=>{
   if(!v.currentSrc||v.mediaKeys||v.ended||v.readyState<1)return 0;
   const r=v.getBoundingClientRect();
   const w=Math.min(r.right,innerWidth)-Math.max(r.left,0),h=Math.min(r.bottom,innerHeight)-Math.max(r.top,0);
   if(w<60||h<40||getComputedStyle(v).visibility==="hidden")return 0;
   return w*h*(v.matches("#movie_player .html5-main-video")?100:v.paused?1:3)
  };
  return [...document.querySelectorAll("video")].map(v=>({v,rank:score(v)})).filter(x=>x.rank>0).sort((a,b)=>b.rank-a.rank)[0]?.v
 }
 function position(s){
  const r=s.v.getBoundingClientRect(),host=document.fullscreenElement||document.documentElement;
  if(s.overlay.parentElement!==host&&host!==s.v)host.append(s.overlay);
  Object.assign(s.overlay.style,{left:r.left+"px",top:r.top+"px",width:r.width+"px",height:r.height+"px",fontSize:Math.min(32,Math.max(14,r.width*.028))+"px"})
 }
 function layer(s){
  s.overlay=document.createElement("div");
  s.overlay.style.cssText="all:initial;position:fixed;z-index:2147483647;pointer-events:none;overflow:hidden;text-align:center;isolation:isolate;color:white";
  const root=s.overlay.attachShadow({mode:"closed"});
  const node=(tag,css)=>{
   const n=document.createElement(tag);n.style.cssText=css;root.append(n);return n
  };
  s.shade=node("div","position:absolute;inset:0;background:#0b121bf7");
  s.replay=node("video","position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#000");
  s.replay.playsInline=true;s.replay.disablePictureInPicture=true;s.replay.hidden=true;
  s.caption=node("div","position:absolute;bottom:15%;left:5%;right:5%;color:white;font:600 1em/1.36 system-ui;white-space:pre-line;overflow-wrap:anywhere;max-height:68%;overflow:hidden");
  const text=document.createElement("span");
  text.style.cssText="background:#080e17ec;border-radius:.25em;padding:.1em .45em;box-decoration-break:clone;-webkit-box-decoration-break:clone";
  s.caption.append(text);s.text=text;s.caption.hidden=true;
  s.note=node("div","position:absolute;left:8%;right:8%;top:38%;font:600 16px/1.5 system-ui;color:#f5fbff;text-shadow:0 1px 3px #000;white-space:pre-line;overflow-wrap:anywhere");
  s.meter=node("progress","position:absolute;top:58%;width:44%;left:28%;height:7px;accent-color:#74e9c6");s.meter.max=1;s.meter.value=0;
  s.badge=node("span","position:absolute;top:10px;left:10px;background:#0c1622dc;color:#a6f4d8;padding:6px 9px;border-radius:6px;font:550 12px system-ui;max-width:65%");
  const btn=(side,handler)=>{
   const b=node("button","position:absolute;"+side+";cursor:pointer;background:#16242ff2;color:#dbfff5;border:1px solid #6c9e96;border-radius:8px;font:600 13px system-ui;pointer-events:auto;padding:7px 12px");
   b.onclick=e=>{if(e.isTrusted)handler()};return b
  };
  s.stop=btn("right:10px;top:9px",()=>off(undefined,false,true));
  s.play=btn("left:50%;top:62%;transform:translateX(-50%);white-space:nowrap",()=>activate(s));
  s.play.hidden=true;
  s.toggle=btn("left:10px;bottom:9px",()=>{
   if(s.drain){if(s.replay.paused)playReplay(s);else s.replay.pause()}
   else if(s.v.paused)s.v.play().catch(e=>fail(s,e));else s.v.pause()
  });s.toggle.hidden=true;
  s.sound=btn("right:10px;bottom:9px",()=>{s.muted=!s.muted;s.replay.muted=s.muted});s.sound.hidden=true;
  position(s);
  for(const name of ["resize","scroll","fullscreenchange"])window.addEventListener(name,()=>position(s),{capture:true,passive:true,signal:s.abort.signal})
 }
 function off(reason=t("Captions stopped.","Altyazı durduruldu."),bad=false,resume=false){
  const s=session;session=null;tell(reason,bad);
  if(!s)return status();
  clearInterval(s.timer);clearTimeout(s.promptTimer);s.abort.abort();s.host?.close();s.overlay.remove();
  if(s.node){s.node.onaudioprocess=null;s.node.disconnect()}
  if(s.rec&&s.rec.state!=="inactive")try{s.rec.stop()}catch{}
  if(s.stream)for(const track of s.stream.getTracks())track.stop();
  s.ctx?.close().catch(()=>{});
  if(s.url){s.replay.pause();s.replay.removeAttribute("src");s.replay.load();URL.revokeObjectURL(s.url)}
  if(s.muteSet)s.v.muted=s.muted;
  if(resume&&s.wasPlaying&&(bad||!s.since)&&s.v.paused&&!s.v.ended&&s.v.currentSrc===s.src)s.v.play().catch(()=>{});
  return status()
 }
 function notify(v,msg){
  toast?.remove();
  const box=toast=document.createElement("div"),r=v?.getBoundingClientRect();
  box.style.cssText="position:fixed;left:50%;transform:translateX(-50%);top:"+Math.max(8,(r?.top||0)+35)+"px;z-index:2147483647;background:#141e2aef;color:#ffddae;pointer-events:none;font:600 14px/1.45 system-ui;padding:12px 18px;max-width:70vw;border-radius:10px;";
  box.textContent="Hex Helper · "+msg;document.documentElement.append(box);setTimeout(()=>box.remove(),8500)
 }
 function fail(s,e){
  if(!active(s))return;
  const msg=e?.message||String(e);off(msg,true,true);notify(s.v,msg)
 }
 function changed(s){return !s.v.isConnected||s.v.currentSrc!==s.src||s.v.mediaKeys||pageKey()!==s.page}
 function format(s,c){
  const lines=[];
  if(c.partial||s.opt.keep||!s.opt.targets.length||s.opt.targets.includes(c.lang)||!c.values.size)lines.push(c.original);
  for(const l of s.opt.targets)if(c.values.has(l))lines.push((s.opt.targets.length>1?l.toUpperCase()+" · ":"")+c.values.get(l));
  c.text=lines.join("\n")
 }
 function translationWarning(r){
  if(r.warning)return t("Translation queue full · try a longer delay","Çeviri sırası dolu · gecikmeyi artır");
  if(!r.missing?.length)return "";
  const codes=r.missing.join(", ").toUpperCase();
  const labels={
   no_worker:t("Media Center worker missing","Media Center çeviri bileşeni eksik"),
   no_runtime:t("Media Center AI runtime missing","Media Center yapay zekâ ortamı eksik"),
   missing_pair:t("Missing language pair","Dil çifti eksik"),
   model_missing:t("Translation model missing","Çeviri modeli eksik"),
   worker_failed:t("Translation worker failed","Çeviri işlemi başarısız"),
   english_only:t("Whisper only translates to EN","Whisper yalnızca İngilizceye çevirir"),
   need_target_model:t("Needs a translation model","Çeviri modeli gerekli"),
   whisper_model:t("Select multilingual Whisper","Çok dilli Whisper seç"),
   whisper_failed:t("Whisper translation failed","Whisper çevirisi başarısız"),
   local_failed:t("Check the desktop model","Masaüstü modelini kontrol et"),
   unknown_language:t("Choose the spoken language","Konuşma dilini seç")
  };
  const reasons=new Set(r.missing.map(to=>r.issues?.[to]));
  return (reasons.size===1&&labels[reasons.values().next().value]||t("Translation unavailable","Çeviri yapılamadı"))+" · "+codes
 }
 function translated(s,r){
  const c=s.waiting.get(r.id);
  if(!active(s)||!c)return;
  if(r.done){
   s.waiting.delete(r.id);
   s.warning=translationWarning(r);
   c.partial=!!s.warning;
   s.translator=[...c.engines].join(" · ");
   format(s,c)
  }else if(r.text&&s.opt.targets.includes(r.target)){
   const names={whisper:"Whisper",whisper_argos:"Whisper + Argos",argos:"Argos",nllb:"NLLB",madlad:"MADLAD",local:t("Desktop","Masaüstü")};
   c.engines.add((names[r.engine]||t("Translated","Çevrildi"))+" → "+r.target.toUpperCase());
   c.values.set(r.target,r.text);format(s,c)
  }
 }
 function submit(s){
  const used=s.used;
  if(used<1600)return;
  const start=s.cursor,end=Math.max(start+100,Math.round(s.v.currentTime*1000));
  s.cursor=end;s.used=0;
  if(s.pending>=4){s.warning=t("Speech engine is falling behind","Ses motoru yetişemiyor");return}
  let raw="";const bytes=new Uint8Array(s.samples.buffer,0,used*2);
  for(let i=0;i<bytes.length;i+=16000)raw+=String.fromCharCode(...bytes.subarray(i,i+16000));
  s.pending++;
  s.host.ask({op:"pcm",data:btoa(raw)}).then(r=>{
   if(!active(s))return;
   s.processed++;s.backend=r.backend||s.backend;if(r.language)lastLanguage=r.language;
   if(!r.text)return;
   const c={start,end,original:r.text,text:r.text,lang:r.language,values:new Map(),engines:new Set(),arrival:performance.now()};
   s.display.push(c);cues.push(c);
   if(s.display.length>48)s.display.shift();
   if(r.translating)s.waiting.set(r.id,c);
   else if(!r.unknown){s.translator="";s.warning=""}
   if(r.unknown)s.warning=t("Select the spoken language for translation","Çeviri için konuşma dilini seç");
   if(cues.length>=12000)fail(s,t("Stop and save this session.","Bu oturumu kaydet."))
  }).catch(e=>fail(s,e)).finally(()=>{s.pending--})
 }
 function listen(s){
  const ctx=s.ctx,input=ctx.createMediaStreamSource(s.stream),node=s.node=ctx.createScriptProcessor(4096,1,1);
  const mute=ctx.createGain();mute.gain.value=0;input.connect(node);node.connect(mute);mute.connect(ctx.destination);
  s.input=input;s.gain=mute;
  let phase=0;
  node.onaudioprocess=e=>{
   if(!active(s)||s.seeking||s.v.paused||s.v.seeking||s.v.readyState<2||s.drain||s.stalled)return;
   const data=e.inputBuffer.getChannelData(0);
   for(let i=0;i<data.length;i++){
    phase+=16000;if(phase<ctx.sampleRate)continue;phase-=ctx.sampleRate;
    const value=Math.round(Math.max(-1,Math.min(1,data[i]))*32767);
    if(Math.abs(value)>6)s.heard=true;
    s.samples[s.used++]=value;
    if(s.used===s.samples.length)submit(s)
   }
  }
 }
 // The original plays silently ahead. Record the browser's decoded stream only.
 // Append WebM clusters in order, keep a short sliding window, never reopen a blob URL.
 async function prepareReplay(s){
  const types=["video/webm;codecs=vp8,opus","video/webm;codecs=vp9,opus"];
  const mime=types.find(m=>globalThis.MediaRecorder?.isTypeSupported(m)&&globalThis.MediaSource?.isTypeSupported(m));
  if(!mime||!s.stream.getVideoTracks().length)throw Error(t("Delayed playback unavailable. Select Live.","Gecikmeli oynatma desteklenmiyor. Canlı’yı seç."));
  const media=s.media=new MediaSource(),r=s.replay;
  s.url=URL.createObjectURL(media);r.src=s.url;r.volume=s.v.volume;r.muted=s.muted;
  await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error("MediaSource timeout")),4000);
   media.addEventListener("sourceopen",()=>{clearTimeout(timer);resolve()},{once:true})
  });
  if(!active(s))return;
  const buffer=media.addSourceBuffer(mime),queue=[];
  const rec=s.rec=new MediaRecorder(s.stream,{mimeType:mime,videoBitsPerSecond:2800000,audioBitsPerSecond:128000});
  let reading=false,ended=false,trimmed=0,queued=0;
  const broken=()=>fallback(s,t("Replay unavailable","Gecikmeli oynatma kullanılamıyor"));
  async function flush(){
   if(reading||!active(s)||buffer.updating||media.readyState!=="open")return;
   try{
    if(r.currentTime-trimmed>14){trimmed=r.currentTime-6;buffer.remove(0,trimmed);return}
    if(!queue.length){if(ended)media.endOfStream();return}
    reading=true;const data=queue.shift(),bytes=await data.arrayBuffer();queued-=data.size;reading=false;
    if(active(s)&&media.readyState==="open")buffer.appendBuffer(bytes)
   }catch{broken()}
  }
  rec.ondataavailable=e=>{
   if(!active(s)||!e.data.size)return;
   queued+=e.data.size;
   if(queued>24000000)return broken();
   queue.push(e.data);flush()
  };
  rec.onstop=()=>{ended=true;flush()};
  buffer.onupdateend=flush;buffer.onerror=broken;rec.onerror=broken;r.onerror=broken;
  r.onended=()=>{if(active(s)&&s.drain)finish(s)};
  rec.start(280)
 }
 function fallback(s,why){
  if(!active(s))return;
  const opt={...s.opt,lead:0};
  off("",false,true);
  if(!changed(s)&&!s.v.ended){
   on(opt,s.v);if(session)session.warning=why+t(" · Live"," · Canlı")
  }else{tell(why,true);notify(s.v,why)}
 }
 function playReplay(s){
  if(!active(s)||s.playing||s.seeking)return;
  s.playing=true;
  s.replay.play().then(()=>{
   if(!active(s))return;
   s.phase="playing";s.play.hidden=true;s.waitGesture=false;s.shade.hidden=true;
   s.replay.hidden=false;s.meter.hidden=true;s.note.hidden=true;s.toggle.hidden=false;s.sound.hidden=false
  }).catch(e=>{
   if(!active(s)||e.name==="AbortError")return;
   if(e.name==="NotAllowedError"){
    s.waitGesture=true;s.play.hidden=false;s.phase="resume";s.v.pause()
   }else fallback(s,e.message)
  }).finally(()=>{s.playing=false})
 }
 function activate(s){
  if(!active(s))return;
  if(s.waitGesture){s.waitGesture=false;playReplay(s);if(!s.drain)s.v.play().catch(e=>fail(s,e));return}
  s.play.hidden=true;s.phase="starting";
  const p=s.ctx.resume(),q=s.v.play();
  Promise.all([p,q]).then(()=>capture(s)).catch(e=>fail(s,e))
 }
 async function start(s){
  try{
   const {speech,sourceLanguage,targets,translator}=s.opt;
   s.host=link(r=>translated(s,r),e=>fail(s,e));
   const reply=await s.host.ask({op:"start",speech,sourceLanguage,targets,translator});
   if(!active(s))return;
   s.backend=reply.backend;
   s.ctx=new AudioContext();
   if(s.opt.lead){s.muteSet=true;s.v.muted=true}
   s.promptTimer=setTimeout(()=>{
    if(active(s)&&!s.capturing&&s.ctx.state!=="running"){
     s.v.pause();s.phase="gesture";s.play.hidden=false
    }
   },900);
   await Promise.all([s.ctx.resume(),s.v.play()]);
   if(active(s)&&s.phase!=="gesture")await capture(s)
  }catch(e){
   if(!active(s))return;
   if(e.name==="NotAllowedError"&&s.ctx){s.phase="gesture";s.play.hidden=false}
   else fail(s,e)
  }
 }
 async function capture(s){
  if(!active(s)||s.capturing)return;
  s.capturing=true;clearTimeout(s.promptTimer);
  const v=s.v;
  try{
   if(changed(s))throw Error(t("Video changed. Start again.","Video değişti. Tekrar başlat."));
   s.stream=(v.captureStream||v.mozCaptureStream).call(v);
   s.stream.addEventListener("removetrack",()=>{
    if(!active(s)||s.drain||s.seeking||v.ended)return;
    setTimeout(()=>{
     if(active(s)&&!s.drain&&!s.seeking&&!v.ended&&!changed(s))restart(s)
    },300)
   },{signal:s.abort.signal});
   for(let i=0;active(s)&&!s.stream.getAudioTracks().length&&i<25;i++)await delay(80);
   if(!active(s))return;
   if(!s.stream.getAudioTracks().length)throw Error(t("No audio track. Play an unprotected video and retry.","Ses kanalı yok. Korumasız bir video oynatıp tekrar dene."));
   if(s.opt.lead)await prepareReplay(s);
   if(!active(s))return;
   s.initial=v.currentTime;s.cursor=Math.round(s.initial*1000);s.since=performance.now();
   s.phase=s.opt.lead?"buffering":"live";listen(s);s.play.hidden=true;
   if(!s.opt.lead)s.shade.hidden=s.note.hidden=s.meter.hidden=true;
   const event=(name,fn)=>v.addEventListener(name,fn,{signal:s.abort.signal});
   event("ended",()=>drain(s));
   event("seeking",()=>{s.seeking=true;s.caption.hidden=true;if(s.opt.lead)s.replay.pause()});
   event("seeked",()=>restart(s));
   event("ratechange",()=>{if(v.playbackRate!==s.rate)restart(s)});
   event("pause",()=>{
    if(!active(s)||v.ended||s.drain||s.seeking)return;
    if(s.rec?.state==="recording")s.rec.pause();
    if(s.opt.lead)s.replay.pause()
   });
   event("playing",()=>{
    s.stalled=false;
    if(s.rec?.state==="paused")s.rec.resume();
    if(s.phase==="playing"&&!s.waitGesture)playReplay(s)
   });
   event("waiting",()=>{s.stalled=true;if(s.rec?.state==="recording")s.rec.pause();if(s.opt.lead)s.replay.pause()});
   event("volumechange",()=>{
    if(!s.opt.lead)return;
    s.replay.volume=v.volume;
    if(!v.muted){s.muted=false;s.replay.muted=false;v.muted=true}
   });
   if(v.ended)drain(s)
  }catch(e){
   if(s.opt.lead&&s.stream?.getAudioTracks().length)fallback(s,e.message);else fail(s,e)
  }
 }
 function restart(s){
  if(!active(s)||s.v.ended||changed(s))return;
  if(s.v.paused){
   if(s.phase==="seekPaused")return;
   s.phase="seekPaused";s.seeking=true;s.replay.pause();s.replay.hidden=true;
   s.shade.hidden=false;s.note.hidden=false;s.meter.hidden=true;s.toggle.hidden=false;
   s.v.addEventListener("play",()=>restart(s),{once:true,signal:s.abort.signal});
   return
  }
  const opt=s.opt;off("");on(opt,s.v)
 }
 function drain(s){
  if(!active(s)||s.drain)return;
  s.drain=true;s.draining=performance.now();submit(s);
  if(s.rec&&s.rec.state!=="inactive")s.rec.stop()
 }
 function finish(s){
  if(!active(s))return;
  off(t("Video finished. Save captions from the toolbar.","Video bitti. Altyazıları araç çubuğundan kaydedebilirsin."))
 }
 function tick(s){
  if(!active(s))return;
  if(changed(s))return off(t("Video changed. Start captions again.","Video değişti. Altyazıyı yeniden başlat."));
  const v=s.v,r=s.replay,now=performance.now();
  position(s);s.stop.textContent=t("× Stop","× Durdur");
  s.play.textContent=t("▶ Start playback","▶ Oynatmayı başlat");
  s.toggle.textContent=(s.drain?r.paused:v.paused)?t("▶ Play","▶ Oynat"):t("Ⅱ Pause","Ⅱ Duraklat");
  s.sound.textContent=s.muted?t("Unmute","Sesi aç"):t("Mute","Sesi kapat");
  if(s.phase==="starting"||s.phase==="gesture"||s.phase==="resume"){
   const prompt=s.phase==="starting"?t("Connecting to Hex Helper…","Hex Helper’a bağlanıyor…"):t("Click to allow audio playback","Sesli oynatmaya izin vermek için tıkla");
   s.note.textContent=prompt;tell(prompt);s.badge.textContent="Hex Helper";s.meter.hidden=s.phase!=="starting";
   if(s.phase==="starting"&&now-s.created>18000)fail(s,t("Playback did not start. Play the video first.","Oynatma başlamadı. Önce videoyu aç."));
   return
  }
  if(v.ended&&!s.drain)drain(s);
  if(s.phase==="seekPaused"){
   const note=t("Press play to refill captions.","Altyazıları yeniden hazırlamak için oynat.");
   s.note.textContent=note;s.badge.textContent="Hex Helper";tell(note);return
  }
  if(s.seeking)return;
  const lead=s.opt.lead;
  const end=r.buffered.length?r.buffered.end(r.buffered.length-1):0;
  let state="";
  if(lead&&s.phase==="buffering"){
   const ahead=Math.max(0,end-r.currentTime),full=ahead>=lead-.25||s.drain&&ahead>0;
   s.meter.hidden=false;s.meter.value=Math.min(1,ahead/lead);
   state=t("Buffering","Tampon doluyor")+" · "+Math.min(lead,ahead).toFixed(1)+" / "+lead+t(" s"," sn");
   if(full&&s.pending&&!s.processed)state=t("Preparing the first caption…","İlk altyazı hazırlanıyor…");
   if(v.paused&&!s.drain){state=t("Paused","Duraklatıldı");s.toggle.hidden=false}
   s.note.textContent=state;
   if(full&&r.readyState>=2&&(!v.paused||s.drain)&&(s.processed||(!s.pending&&s.drain)||ahead>lead+5||s.drain&&now-s.draining>4500))playReplay(s);
   if((!v.paused&&now-s.since>(lead+18)*1000&&(!full||r.readyState<2))||(s.drain&&now-s.draining>9000&&(!end||r.readyState<2)))return fallback(s,t("Replay buffer stalled","Tampon ilerlemiyor"))
  }else{
   if(lead&&end-r.currentTime>lead+14&&!s.drain)return fallback(s,t("Playback fell behind","Oynatma geride kaldı"));
   if(!lead&&s.drain&&!s.pending&&!s.waiting.size&&now-s.draining>2800)return finish(s);
   state=(s.drain?r.paused:v.paused)?t("Paused","Duraklatıldı"):lead?t("Delayed","Gecikmeli")+" · "+lead+t(" s"," sn"):t("Live","Canlı");
   const time=lead?1000*(s.initial+r.currentTime*s.rate):v.currentTime*1000;
   const c=lead?s.display.findLast(c=>c.start<=time+80&&c.end+180>time):s.display.at(-1);
   const visible=c&&(lead||now-c.arrival<4900);
   const text=visible?c.text:"";
   if(s.text.textContent!==text)s.text.textContent=text;
   s.caption.hidden=!text;
   if(s.pending&&!s.display.length)state=t("Transcribing…","Metne çevriliyor…");
   if(v.currentTime-s.initial>6&&!s.heard)state=t("No audio signal · check this tab","Ses sinyali yok · sekmeyi kontrol et");
   if(s.heard&&!s.display.length&&s.processed>1)state=t("Audio received · waiting for speech","Ses alındı · konuşma bekleniyor")
  }
  const compact=s.warning||state;
  tell([compact,s.translator,s.backend].filter(Boolean).join(" · "),!!s.warning);
  s.badge.textContent=s.phase==="buffering"?"Hex Helper":compact+(lastLanguage?" · "+lastLanguage.toUpperCase():"")
 }
 function on(opts,existing){
  if(session)return status();
  toast?.remove();
  const v=existing||video();
  if(!v||v.mediaKeys||!(v.captureStream||v.mozCaptureStream)){
   tell(t("Play a visible, unprotected video with audio first. This player may not allow capture.","Önce sesli ve korumasız bir video oynat. Oynatıcı ses yakalamaya izin vermiyor olabilir."),true);
   notify(v,message);return status()
  }
  if(cues.length&&(source!==v.currentSrc||sourcePage!==pageKey())){
   if(!confirm(t("Discard unsaved captions from the previous video?","Önceki videonun kaydedilmemiş altyazıları silinsin mi?")))return status();
   cues=[]
  }
  const opt={lead:[6,10,16].includes(opts.lead)?opts.lead:0,speech:opts.speech||"smart",sourceLanguage:opts.sourceLanguage||"auto",translator:opts.translator||"offline",keep:opts.keep!==false,targets:opts.targets||[]};
  source=v.currentSrc;sourcePage=pageKey();label=document.title.slice(0,90)||"Video";lastLanguage="";
  const s=session={v,opt,src:source,page:pageKey(),rate:v.playbackRate,muted:v.muted,wasPlaying:!v.paused,abort:new AbortController(),
    samples:new Int16Array(48000),pending:0,processed:0,used:0,display:[],waiting:new Map(),created:performance.now(),phase:"starting"};
  if(opt.lead)v.pause();
  layer(s);tick(s);s.timer=setInterval(()=>tick(s),110);start(s);return status()
 }
 api.runtime.onMessage.addListener((req,sender,respond)=>{
  if(sender.id!==api.runtime.id||req.channel!=="hex-captions")return;
  if(req.ui)ui=req.ui==="tr"?"tr":"en";
  if(req.op==="save"){save().then(respond);return true}
  respond(req.op==="on"?on(req):req.op==="off"?off(undefined,false,true):status())
 });
 window.addEventListener("pagehide",()=>off(),{capture:true})
})();

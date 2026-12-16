// SPDX-License-Identifier: AGPL-3.0-only
// Injected only in the selected tab. Only the popup can request a one-use desktop output permit.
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
    options:session?.opt,backend:session?.backend,phase:session?.phase||"off",
    drm:!!session?.drm,kind:session?.kind,sessionKey:session?.sessionKey,
    canSystem:!!(session?.alt||session?.noSignal)&&session.kind!=="monitor",warning:session?.warning});
 const pageKey=()=>location.origin+location.pathname+"?"+(new URL(location.href).searchParams.get("v")||"");
 function link(onEvent=()=>{},lost=()=>{},name="captions"){
  const port=api.runtime.connect({name}),waiting=new Map();
  let closed=false,closing=0,finish=null;
  function end(e,failed=true){
   if(closed)return;
   closed=true;
   for(const p of waiting.values()){clearTimeout(p.timer);p.reject(Error(e))}
   waiting.clear();
   if(failed)lost(e)
  }
  port.onDisconnect.addListener(()=>finish?finish(false):end(api.runtime.lastError?.message||t("Local host disconnected.","Yerel motor bağlantısı kesildi.")));
  port.onMessage.addListener(r=>{
   if(finish&&r.id===closing)return finish(r.closed===true);
   if(closed)return;
   if(!r.id&&r.error)return end(r.error);
   // A fast local worker can deliver a translation in the same task as the transcript.
   if(r.event==="translation"||r.event==="system"||r.event==="signal")return queueMicrotask(()=>onEvent(r));
   const p=waiting.get(r.id);if(!p)return;
   waiting.delete(r.id);clearTimeout(p.timer);
   if(r.error)p.reject(Error(r.error));else p.resolve(r)
  });
  return {close(){
   if(closed)return Promise.resolve(false);
   end("Closed",false);
   return new Promise(resolve=>{
    closing=++seq;
    const timer=setTimeout(()=>finish(false),5500);
    finish=ok=>{
     finish=null;clearTimeout(timer);
     try{port.disconnect()}catch{}
     resolve(ok)
    };
    try{port.postMessage({op:"close",id:closing})}catch{finish(false)}
   })
  },ask(data){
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
   const sorted=cues.filter(c=>c.text).map(({start,end,text})=>({start,end,text})).sort((a,b)=>a.start-b.start);
   if(sorted.length>12000||new TextEncoder().encode(JSON.stringify(sorted)).byteLength>900000)throw Error(t("Too many captions for one save.","Tek kayıt için çok fazla satır."));
   const r=await c.ask({op:"save",cues:sorted,title:label});
   tell(t("Saved to History","Geçmişe kaydedildi")+" · "+r.saved);cues=[]
  }catch(e){tell(e.message,true)}finally{c.close()}
  return status()
 }
 function video(){
  const score=v=>{
   if((!v.currentSrc&&!v.srcObject&&!protectedPlayer(v))||v.ended||v.readyState<1)return 0;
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
 function styleCaption(s){
  const a=s.opt.appearance;
  HexAppearance.apply(s.caption,s.box,s.text,a);
  s.text.style.textWrap="balance";
  s.caption.style.bottom=a.bottom+"%";
  s.caption.style.maxHeight=(100-a.bottom)+"%";
  s.layout=null;
  fitCaption(s)
 }
 function fitCaption(s){
  if(s.caption.hidden)return;
  const {width,height}=s.overlay.style;
  const text=s.text.textContent;
  if(s.layout?.width===width&&s.layout.height===height&&s.layout.text===text)return;
  s.layout={width,height,text};
  HexAppearance.fit(s.caption,s.opt.appearance,parseFloat(height),parseFloat(s.overlay.style.fontSize))
 }
 function drawCaption(s,text){
  if(s.text.textContent!==text)s.text.textContent=text;
  s.caption.hidden=!text;
  fitCaption(s)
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
  s.box=document.createElement("span");s.text=document.createElement("span");
  s.box.append(s.text);s.caption.append(s.box);s.caption.hidden=true;styleCaption(s);
  s.note=node("div","position:absolute;left:8%;right:8%;top:38%;font:600 16px/1.5 system-ui;color:#f5fbff;text-shadow:0 1px 3px #000;white-space:pre-line;overflow-wrap:anywhere");
  s.meter=node("progress","position:absolute;top:58%;width:44%;left:28%;height:7px;accent-color:#74e9c6");s.meter.max=1;s.meter.value=0;
  s.badge=node("span","position:absolute;top:10px;left:10px;background:#0c1622dc;color:#a6f4d8;padding:6px 9px;border-radius:6px;font:550 12px system-ui;max-width:65%");
  const btn=(side,handler)=>{
   const b=node("button","position:absolute;"+side+";cursor:pointer;background:#16242ff2;color:#dbfff5;border:1px solid #6c9e96;border-radius:8px;font:600 13px system-ui;pointer-events:auto;padding:7px 12px");
   b.onclick=e=>{if(e.isTrusted)handler()};return b
  };
  s.stop=btn("right:10px;top:9px",()=>off(undefined,false,true,true));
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
 function off(reason=t("Captions stopped.","Altyazı durduruldu."),bad=false,resume=false,confirm=false){
  const s=session;session=null;tell(reason,bad);
  if(!s)return status();
  clearInterval(s.timer);clearTimeout(s.promptTimer);s.abort.abort();
  const released=s.host?.close()??Promise.resolve(true);
  restore(s);s.overlay.remove();
  if(s.node)s.node.onaudioprocess=null;
  for(const node of [s.input,s.node,s.gain])if(node)try{node.disconnect()}catch{}
  if(s.rec){
   s.rec.ondataavailable=s.rec.onstop=s.rec.onerror=null;
   if(s.rec.state!=="inactive")try{s.rec.stop()}catch{}
  }
  if(s.stream)for(const track of s.stream.getTracks())track.stop();
  const audio=s.ctx?.close().then(()=>true,()=>false)??Promise.resolve(true);
  if(s.queue)s.queue.length=0;
  if(s.url){
   s.replay.onerror=s.replay.onended=s.replay.onwaiting=null;
   for(const buffer of Array.from(s.media.sourceBuffers)){
    buffer.onupdateend=buffer.onerror=null;
    try{if(buffer.updating)buffer.abort();s.media.removeSourceBuffer(buffer)}catch{}
   }
   s.replay.pause();s.replay.removeAttribute("src");s.replay.load();URL.revokeObjectURL(s.url)
  }
  s.waiting.clear();s.trackCache.clear();s.display.length=0;
  if(s.muteSet)s.v.muted=s.muted;
  if(!s.alt&&resume&&s.wasPlaying&&(bad||!s.since)&&s.v.paused&&!s.v.ended&&s.v.currentSrc===s.src)s.v.play().catch(()=>{});
  if(confirm)return Promise.all([released,audio]).then(([engine,context])=>{
   if((!engine||!context)&&!session)tell(t("Captions stopped. Resource release was not confirmed.","Altyazı durdu. Kaynakların serbest bırakıldığı doğrulanamadı."),true);
   return status()
  });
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
 function changed(s){return !s.v.isConnected||s.v.currentSrc!==s.src||s.v.srcObject!==s.srcObject||pageKey()!==s.page}
 // The output language contract applies to the very first paint, pending
 // translations, failures, native tracks and the transcript saved to History.
 function format(s,c){
  const {keep,targets}=s.opt;
  const lines=[];
  if(keep||!targets.length)lines.push(c.original);
  for(const l of targets){
   const text=l===c.lang?c.original:c.values.get(l);
   if(!text||lines.includes(text))continue;
   lines.push((targets.length>1?l.toUpperCase()+" · ":"")+text)
  }
  c.text=lines.join("\n");
  if(c.text&&!c.readyAt)c.readyAt=performance.now();
  if(c.text&&c.presented&&!c.saved){
   c.saved=true;cues.push(c);
   if(cues.length>=12000)fail(s,t("Stop and save this session.","Bu oturumu kaydet."))
  }
 }
 const syncValue=x=>Math.min(3000,Math.max(-3000,Math.round(Number(x)||0)));
 const reading=x=>["fast","relaxed"].includes(x)?x:"comfort";
 function hold(c,mode){
  const length=Array.from(c.text).length;
  if(mode==="fast")return Math.min(3800,Math.max(1200,400+length*45));
  if(mode==="relaxed")return Math.min(7000,Math.max(2500,650+length*83));
  return Math.min(5200,Math.max(1800,650+length*63))
 }
 function visibleLine(s,now,mediaTime){
  // Replay cues use the player's clock, including pauses. The live routes
  // have no lookahead. Wait for a complete line and keep its place in order.
  const delayed=Number.isFinite(mediaTime);
  const clock=delayed?mediaTime-s.opt.syncMs:now-Math.max(0,s.opt.syncMs);
  const speed=delayed?s.rate:1;
  let latest=null;
  for(const c of s.display){
   if(!c.text||!c.readyAt)continue;
   const due=delayed?c.start:c.readyAt;
   if(due>clock||c.start<(s.shown?.start??-1))continue;
   if(!latest||latest.start<c.start)latest=c
  }
  if(latest&&latest!==s.shown){
   // A late result must not displace a newer cue or flash for a single tick.
   const last=s.shown;
   const until=delayed?latest.end:latest.readyAt+hold(latest,s.opt.reading);
   const minimum=s.opt.reading==="fast"?650:s.opt.reading==="relaxed"?1450:1050;
   if(clock<=until+700*speed&&(!last||clock-s.shownAt>=minimum*speed||clock<last.start)){
    s.shown=latest;s.shownAt=clock
   }
  }
  const c=s.shown;
  if(!c||!c.text||clock<(delayed?c.start:c.readyAt))return "";
  const period=hold(c,s.opt.reading)*speed;
  const expires=delayed?Math.max(c.end,Math.min(c.start+period,s.shownAt+period),s.shownAt+1000*speed):
                         Math.min(c.readyAt+7000,s.shownAt+period);
  return clock<expires?c.text:""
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
 function accept(s,r,start,end){
   if(!active(s))return;
   s.processed++;s.backend=r.backend||s.backend;
   if(r.directEnglish)lastLanguage=r.spokenLanguage||'';else if(r.language)lastLanguage=r.language;
   if(!r.text)return;
   const span=end-start;
   const rate=s.v.playbackRate||1;
   const timing=r.timing;
   if(timing&&Number.isFinite(timing.from)&&Number.isFinite(timing.to)&&
      timing.from>=0&&timing.to>timing.from&&timing.to*rate<=span+350){
    const base=start;
    start+=Math.min(span-100,Math.round(timing.from*rate));
    end=Math.min(end,Math.max(start+100,base+Math.round(timing.to*rate)))
   }
   const c={start,end,original:r.text,text:"",lang:r.language,values:new Map(),engines:new Set(),presented:true};
   format(s,c);
   s.display.push(c);
   if(s.display.length>48)s.display.shift();
   if(r.translating)s.waiting.set(r.id,c);
   else if(!r.unknown){s.translator=r.directEnglish?"Whisper → EN":"";s.warning=""}
   if(r.unknown)s.warning=t("Select the spoken language for translation","Çeviri için konuşma dilini seç")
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
  s.host.ask({op:"pcm",data:btoa(raw)}).then(r=>accept(s,r,start,end)).catch(e=>fail(s,e)).finally(()=>{s.pending--})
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
 // MediaRecorder timestamps can drift from the exact end of the preceding
 // Opus packet. Small overlaps/gaps make MSE skip or insert audio every few
 // packets. Retain the encoded bytes and use the audio sample count as clock.
 // Only parse our own recorder's streaming WebM. Never inspect a site's files.
 function replayClock(){
  const CLUSTER=0x1f43b675,SEGMENT=0x18538067,EMPTY=new Uint8Array();
  let tail=EMPTY,bypass=false,stream=false,audio=0,video=0;
  let cluster=null,previous=null,samples=0,pending=[],held=0,lastVideo=-1;
  function check(ok){if(!ok)throw Error("Unsupported replay container")}
  function vint(b,i,id=false){
   if(i>=b.length)return;
   let mask=128,size=1;
   while(mask&&!(b[i]&mask)){mask>>=1;size++}
   check(mask&&(!id||size<=4));
   if(i+size>b.length)return;
   let n=id?b[i]:b[i]&(mask-1),unknown=!id&&n===mask-1;
   for(let j=1;j<size;j++){n=n*256+b[i+j];unknown=unknown&&b[i+j]===255}
   return {n:unknown?-1:n,size}
  }
  function head(b,i){
   const key=vint(b,i,true);if(!key)return;
   const len=vint(b,i+key.size);if(!len)return;
   const start=i+key.size+len.size;
   return {id:key.n,start,end:len.n<0?Infinity:start+len.n}
  }
  function uint(b){
   check(b.length>0&&b.length<=8);
   let v=0;for(const x of b)v=v*256+x;check(Number.isSafeInteger(v));return v
  }
  function each(b,cb){
   for(let i=0;i<b.length;){
    const h=head(b,i);check(h&&h.end<=b.length);
    cb(h.id,b.subarray(h.start,h.end));i=h.end
   }
  }
  function tracks(b){
   each(b,(tag,entry)=>{
    if(tag!==0xae)return;
    let number=0,codec="";
    each(entry,(id,v)=>{
     if(id===0xd7)number=uint(v);
     if(id===0x86&&v.length<32)codec=String.fromCharCode(...v)
    });
    check(number>0);
    if(codec==="A_OPUS"&&!audio)audio=number;
    else if((codec==="V_VP8"||codec==="V_VP9")&&!video)video=number;
    else check(false)
   })
  }
  // Opus TOC (RFC 6716 section 3), in samples at its 48 kHz presentation rate.
  function duration(b,i){
   check(i<b.length);
   const config=b[i]>>3,code=b[i]&3;
   const frame=config<12?[480,960,1920,2880][config&3]:config<16?[480,960][config&1]:120<<(config&3);
   if(code===3)check(i+1<b.length);
   const count=code===0?1:code===3?b[i+1]&63:2;
   check(count>0&&frame*count<=5760);return frame*count
  }
  function push(data,final=false){
   const input=new Uint8Array(data);
   if(bypass)return input;
   let b=input;
   if(tail.length){b=new Uint8Array(tail.length+input.length);b.set(tail);b.set(input,tail.length);tail=EMPTY}
   // Until the first Cluster we keep the complete initialization segment so
   // even a split Tracks element or an unsupported muxer can pass through.
   let segment=false,scale=1000000,compatible=false;
   if(!stream)audio=video=0;
   let i=0,total=0;
   const parts=[];
   function write(bytes){total+=bytes.length;parts.push(bytes)}
   function send(frame,at){
    const c=frame.cluster;
    if(c.base==null||at-c.base>32000){
     c.base=at;
     // Streaming Cluster with an unknown size and a six-byte Timestamp.
     const h=new Uint8Array([0x1f,0x43,0xb6,0x75,0x01,255,255,255,255,255,255,255,0xe7,0x86,0,0,0,0,0,0]);
     let t=at;for(let j=h.length-1;j>=14;j--){h[j]=t&255;t=Math.floor(t/256)}
     write(h)
    }
    const offset=at-c.base;
    check(offset>=0&&offset<=32767);
    frame.bytes[frame.pos]=offset>>8;frame.bytes[frame.pos+1]=offset&255;
    write(frame.bytes)
   }
   function release(raw,at){
    // Interpolate the intervening video frames between adjacent audio
    // anchors. Keep the order even when capture callbacks arrived together.
    const from=previous?.at??0,reference=previous?.raw??0;
    // A packet boundary may split two frames stamped in the same ms.
    // Carry the video timestamp across audio packets and recorder chunks.
    let lower=Math.max(from,lastVideo+1);
    for(let n=0;n<pending.length;n++){
     const item=pending[n],left=pending.length-1-n;
     const fraction=raw>reference?(item.raw-reference)/(raw-reference):(n+1)/(pending.length+1);
     const t=Math.max(lower,Math.min(at-left,Math.round(from+fraction*(at-from))));
     lastVideo=Math.min(t,at);send(item,lastVideo);lower=lastVideo+1
    }
    pending=[];held=0
   }
   try{
    while(i<b.length){
     const h=head(b,i);if(!h)break;
     const {id,start,end}=h;
     if(!stream&&id===SEGMENT){check(!segment&&end===Infinity);segment=true;i=start;continue}
     if(id===CLUSTER){
      if(!stream){
       check(segment&&compatible&&audio&&video&&audio!==video&&scale===1000000);
       write(b.subarray(0,i));stream=true
      }
      cluster={};i=start;continue
     }
     check(Number.isSafeInteger(end));
     if(end>b.length)break;
     if(!stream){
      if(id===0x1549a966)each(b.subarray(start,end),(k,v)=>{
       if(k===0x2ad7b1)scale=uint(v);
       // Other muxers can use BlockGroup, lacing or indexed segments.
       if(k===0x4d80&&v.length<32)compatible=/^(Chrome|Chromium|Brave)$/.test(String.fromCharCode(...v))
      });
      if(id===0x1654ae6b)tracks(b.subarray(start,end))
     }else if(id===0xe7)cluster.raw=uint(b.subarray(start,end));
     else if(id===0xa3){
      const tr=vint(b,start);check(tr&&cluster?.raw!=null);
      const p=start+tr.size;
      check(p+3<end&&!(b[p+2]&6));
      const raw=cluster.raw+((b[p]<<24|b[p+1]<<16)>>16);
      const frame={raw,cluster,bytes:b.subarray(i,end),pos:p-i};
      if(tr.n===audio){
       const length=duration(frame.bytes,frame.pos+3);
       if(!previous)samples=Math.max(0,raw,pending.length-1)*48;
       const at=Math.round(samples/48);
       release(raw,at);send(frame,at);
       previous={raw,at};samples+=length
      }else{
       check(tr.n===video);pending.push(frame);held+=end-i;
       check(held<=12000000&&pending.length<=300)
      }
     }else check(id===0xec||id===0xa7||id===0xab);
     i=end
    }
    if(!stream)i=0;
    check(b.length-i<=12000000);
    if(final){
     check(i===b.length&&previous);
     if(pending.length){
      const raw=pending[pending.length-1].raw;
      release(raw,Math.max(Math.round(samples/48),previous.at+raw-previous.raw))
     }
    }else if(i<b.length)tail=b.slice(i);
    if(!total)return EMPTY;
    const out=new Uint8Array(total);let pos=0;
    for(const part of parts){out.set(part,pos);pos+=part.length}
    return out
   }catch(err){
    if(stream)throw err;
    bypass=true;tail=EMPTY;return b
   }
  }
  return push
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
   const ready=()=>{clearTimeout(timer);resolve()};
   s.abort.signal.addEventListener("abort",ready,{once:true});
   media.addEventListener("sourceopen",ready,{once:true,signal:s.abort.signal})
  });
  if(!active(s))return;
  const buffer=media.addSourceBuffer(mime),queue=s.queue=[];
  // A frame-count interval can leave many seconds between keyframes on slides
  // and low-fps video. MSE eviction can remove frames up to the NEXT keyframe.
  const rec=s.rec=new MediaRecorder(s.stream,{mimeType:mime,videoBitsPerSecond:2800000,
    audioBitsPerSecond:128000,videoKeyFrameIntervalDuration:1600});
  const retime=replayClock();
  let reading=false,ended=false,trimmed=0,queued=0,drained=false;
  const broken=()=>fallback(s,t("Replay unavailable","Gecikmeli oynatma kullanılamıyor"));
  async function flush(){
   if(reading||!active(s)||buffer.updating||media.readyState!=="open")return;
   try{
    // Keep extra history for browsers that ignore the keyframe hint.
    if(r.currentTime-trimmed>26){trimmed=r.currentTime-18;buffer.remove(0,trimmed);return}
    if(!queue.length){
     if(!ended)return;
     if(!drained){drained=true;const rest=retime(new ArrayBuffer(0),true);if(rest.length){buffer.appendBuffer(rest);return}}
     media.endOfStream();return
    }
    reading=true;const data=queue.shift(),bytes=await data.arrayBuffer();queued-=data.size;reading=false;
    if(active(s)&&media.readyState==="open"){
     const timed=retime(bytes);
     if(timed.length)buffer.appendBuffer(timed);else flush()
    }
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
  // The source is intentionally ahead. Only a stall in the visible player
  // should refill its buffer. Do not copy upstream network jitter to the user.
  r.onwaiting=()=>{
   if(!active(s)||s.phase!=="playing"||s.seeking||s.drain||r.paused||r.seeking||r.readyState>=3)return;
   s.phase="refilling";s.refillAt=s.v.currentTime;r.pause()
  };
  r.onended=()=>{if(active(s)&&s.drain)finish(s)};
  rec.start(280)
 }
 function playableAhead(player){
  const ranges=player.buffered,at=player.currentTime;
  // Do not count future ranges across an unplayable gap.
  for(let i=0;i<ranges.length;i++){
   if(ranges.start(i)>at+.08)break;
   if(ranges.end(i)>at)return ranges.end(i)-at
  }
  return 0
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
   const {speech,sourceLanguage,targets,translator,compute,keep,modelKey,englishKey}=s.opt;
   s.host=link(r=>translated(s,r),e=>fail(s,e));
   const reply=await s.host.ask({op:"start",speech,sourceLanguage,targets,translator,compute,keep,modelKey,englishKey});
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
   else if(s.opt.route==="auto"&&s.v.textTracks?.length)alternate(s,false,e.message);
   else fail(s,e)
  }
 }
 async function capture(s){
  if(!active(s)||s.capturing)return;
  s.capturing=true;clearTimeout(s.promptTimer);
  const v=s.v;
  try{
   if(changed(s))throw Error(t("Video changed. Start again.","Video değişti. Tekrar başlat."));
   if(protectedPlayer(v))return alternate(s,true);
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
   event("playing",()=>resumeSource(s));
   event("waiting",()=>{
    if(v.paused||s.seeking||s.drain)return;
    if(v.readyState>=3)return;
    s.stalled=true;s.stalledAt=v.currentTime;
    if(s.rec?.state==="recording")s.rec.pause()
   });
   event("volumechange",()=>{
    if(!s.opt.lead)return;
    s.replay.volume=v.volume;
    if(!v.muted){s.muted=false;s.replay.muted=false;v.muted=true}
   });
   if(v.ended)drain(s)
  }catch(e){
   if(protectedPlayer(v))return alternate(s,true);
   if(s.opt.lead&&s.stream?.getAudioTracks().length)fallback(s,e.message);
   else alternate(s,false,t("Video audio unavailable","Video sesi alınamadı"))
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
 // Some players resume their media clock without dispatching another
 // playing event. Never infer progress from wall time or override a user pause.
 function resumeSource(s){
  const v=s.v;
  if(!active(s)||v.paused||v.ended||v.seeking||s.seeking||s.drain)return;
  s.stalled=false;
  if(s.rec?.state==="paused")s.rec.resume();
  if(s.phase==="playing"&&s.replay.paused&&!s.waitGesture)playReplay(s)
 }
 function tick(s){
  if(!active(s))return;
  if(changed(s))return off(t("Video changed. Start captions again.","Video değişti. Altyazıyı yeniden başlat."));
  const v=s.v,r=s.replay,now=performance.now();
  position(s);s.stop.textContent=t("× Stop","× Durdur");
  s.play.textContent=t("▶ Start playback","▶ Oynatmayı başlat");
  s.toggle.textContent=(s.drain?r.paused:v.paused)?t("▶ Play","▶ Oynat"):t("Ⅱ Pause","Ⅱ Duraklat");
  s.sound.textContent=s.muted?t("Unmute","Sesi aç"):t("Mute","Sesi kapat");
  if(s.stalled&&v.readyState>=3&&v.currentTime>s.stalledAt+.04)resumeSource(s);
  if(s.alt)return altTick(s,now);
  if(protectedPlayer(v))return alternate(s,true);
  // A temporary track mute while buffering is not a failed capture.
  if(s.opt.route==="auto"&&!s.drain&&!s.seeking&&!v.paused&&!s.stalled&&v.readyState>=3&&s.since){
   const muted=s.stream.getAudioTracks().every(a=>a.muted||a.readyState==="ended");
   s.mutedAt=muted?(s.mutedAt??now):undefined;
   if(v.currentTime-s.initial>4&&((muted&&now-s.mutedAt>=1500)||(!s.heard&&v.currentTime-s.initial>8&&v.textTracks?.length)))
     return alternate(s,false,t("No video audio signal","Video ses sinyali yok"))
  }else s.mutedAt=undefined;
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
   const ahead=playableAhead(r),full=ahead>=lead-.25||s.drain&&ahead>0;
   s.meter.hidden=false;s.meter.value=Math.min(1,ahead/lead);
   state=t("Buffering","Tampon doluyor")+" · "+Math.min(lead,ahead).toFixed(1)+" / "+lead+t(" s"," sn");
   if(full&&s.pending&&!s.processed)state=t("Preparing the first caption…","İlk altyazı hazırlanıyor…");
   if(v.paused&&!s.drain){state=t("Paused","Duraklatıldı");s.toggle.hidden=false}
   s.note.textContent=state;
   if(full&&r.readyState>=2&&(!v.paused||s.drain)&&(s.processed||(!s.pending&&s.drain)||ahead>lead+5||s.drain&&now-s.draining>4500))playReplay(s);
   if((!v.paused&&!s.stalled&&(v.currentTime-s.initial)/s.rate>lead+18&&(!full||r.readyState<2))||(s.drain&&now-s.draining>9000&&(!end||r.readyState<2)))return fallback(s,t("Replay buffer stalled","Tampon ilerlemiyor"))
  }else if(lead&&s.phase==="refilling"){
   // Wait for one full three-second speech window plus encoder margin instead
   // of restarting at the first tiny packet. Always let the final tail play.
   const ahead=playableAhead(r),paused=v.paused&&!s.drain;
   state=paused?t("Paused","Duraklatıldı"):t("Refilling buffer","Tampon yeniden doluyor")+" · "+Math.min(ahead,3.5).toFixed(1)+" / 3.5"+t(" s"," sn");
   if(!paused&&(s.drain||ahead>=3.5&&r.readyState>=3))playReplay(s);
   if(!paused&&!s.drain&&(end-r.currentTime>lead+14||ahead<3.5&&(v.currentTime-s.refillAt)/s.rate>10))return fallback(s,t("Replay buffer stalled","Tampon ilerlemiyor"))
  }else{
   if(lead&&end-r.currentTime>lead+14&&!s.drain)return fallback(s,t("Playback fell behind","Oynatma geride kaldı"));
   if(!lead&&s.drain&&!s.pending&&!s.waiting.size&&now-s.draining>2800)return finish(s);
   state=(s.drain?r.paused:v.paused)?t("Paused","Duraklatıldı"):lead?t("Delayed","Gecikmeli")+" · "+lead+t(" s"," sn"):t("Live","Canlı");
   const time=lead?1000*(s.initial+r.currentTime*s.rate):v.currentTime*1000;
   const text=visibleLine(s,now,lead?time:NaN);
   drawCaption(s,text);
   if(!text&&s.waiting.size&&!s.opt.keep)state=t("Translating…","Çevriliyor…");
   if(s.pending&&!s.display.length)state=t("Transcribing…","Metne çevriliyor…");
   s.noSignal=v.currentTime-s.initial>6&&!s.heard;
   if(s.noSignal)state=t("No signal · try computer audio in the extension","Sinyal yok · eklentiden bilgisayar sesini dene");
   if(s.heard&&!s.display.length&&s.processed>1)state=t("Audio received · waiting for speech","Ses alındı · konuşma bekleniyor")
  }
  const compact=s.warning||state;
  const backend=ui==="tr"&&s.backend?s.backend.replace("Checking GPU","GPU deneniyor").replace("no GPU backend","GPU motoru yok").replace("GPU unavailable","GPU kullanılamıyor").replace("GPU unverified","GPU doğrulanamadı"):s.backend;
  tell([compact,s.translator,backend].filter(Boolean).join(" · "),!!s.warning);
  s.badge.textContent=s.phase==="buffering"?"Hex Helper":compact+(lastLanguage?" · "+lastLanguage.toUpperCase():"")
 }
 // Read only standard, player-exposed captions. No manifest, license, segment
 // or network access. Hidden activates a text track without drawing it twice.
 const encryptedVideos=new WeakMap();
 const protectedPlayer=v=>!!v.mediaKeys||(encryptedVideos.has(v)&&encryptedVideos.get(v)===(v.currentSrc||v.srcObject));
 const language=x=>(x.language||"").toLowerCase().split(/[-_]/)[0];
 // Native subtitles can also be showing during an audio capture. Suppress
 // only visible caption tracks in target-only mode, then restore them on Stop.
 function hideSourceTracks(s){
  if(!active(s)||s.opt.keep||!s.opt.targets.length)return;
  try{
   for(const track of Array.from(s.v.textTracks||[])){
    if(track.mode!=="showing"||!["subtitles","captions"].includes(track.kind))continue;
    s.modes.set(track,"showing");track.mode="hidden"
   }
  }catch{}
 }
 function restore(s){
  for(const [track,mode] of s.modes){
   try{if(track.mode==="hidden")track.mode=mode}catch{}
  }
  s.modes.clear()
 }
 function available(track){
  try{
   const list=track.cues?.length?track.cues:track.activeCues;
   if(!list?.length)return false;
   for(let i=0;i<Math.min(5,list.length);i++)if(cueText(list[i]))return true;
   return !!cueText(list[list.length-1])
  }catch{return false}
 }
 function chooseTracks(s){
  let all=[];
  try{all=Array.from(s.v.textTracks||[]).filter(x=>["captions","subtitles"].includes(x.kind))}catch{}
  const {sourceLanguage:src,targets}=s.opt;
  const rank=x=>(language(x)===src?20:0)+((s.modes.get(x)||x.mode)==="showing"?8:0)+
      (targets.includes(language(x))?2:0)+(available(x)?1:0);
  all.sort((a,b)=>rank(b)-rank(a));
  for(const [track,mode] of s.modes){
   if(!all.includes(track)){try{if(track.mode==="hidden")track.mode=mode}catch{}s.modes.delete(track)}
  }
  const picked=[all[0],...targets.map(l=>all.find(x=>language(x)===l)),all.find(available)];
  // Only the preferred track and requested languages may trigger lazy loading.
  for(const track of new Set(picked.filter(Boolean))){
   try{
    if(track.mode!=="hidden"){
     s.modes.set(track,track.mode);
     track.mode="hidden"
    }
   }catch{}
  }
  const primary=picked.find(x=>x&&available(x))||all[0];
  const native=new Map();
  for(const l of targets){
   const track=all.find(x=>language(x)===l&&x!==primary&&available(x));
   if(track&&l!==language(primary||{}))native.set(l,track)
  }
  const lang=primary&&language(primary)|| (src==="auto"?"":src);
  const missing=targets.filter(l=>l!==lang&&!native.has(l));
  const key=[lang,...missing].join(",");
  s.native=native;
  if(primary===s.primary&&key===s.trackKey)return;
  s.primary=primary;s.trackKey=key;s.lang=lang;s.missing=missing;
  s.trackCache.clear();s.waiting.clear();s.translator="";s.warning="";
  s.host?.close();s.host=null;s.textReady=false;
  if(!primary||!missing.length)return;
  if(s.opt.translator==="whisper"){
   s.warning=t("Whisper needs audio","Whisper için ses gerekli");return
  }
  let host;
  const lost=()=>{
   if(!active(s)||s.host!==host)return;
   s.textReady=false;s.warning=t("Text translation offline","Metin çevirisi çevrimdışı");
   s.host=null;host?.close();s.waiting.clear()
  };
  try{
   s.host=host=link(r=>{if(s.host===host)translated(s,r)},lost);
   host.ask({op:"start",input:"tracks",sourceLanguage:src,translator:s.opt.translator,targets:missing})
     .then(()=>{if(active(s)&&s.host===host)s.textReady=true}).catch(lost)
  }catch{ s.warning=t("Text translation offline","Metin çevirisi çevrimdışı") }
 }
 function cueText(c){
  try{
   return String(c.getCueAsHTML?.().textContent||c.text||"").slice(0,2400)
      .replace(/<[^>]*>/g,"").replace(/\s+/g," ").trim().slice(0,1200)
  }catch{return ""}
 }
 // TextTrackCueList is ordered by start time. Bound both the search window
 // and translation queue, even with hours of subtitles or many overlapping cues.
 function near(track,time,lead){
  if(!track)return [];
  try{
   const list=track.cues?.length?track.cues:track.activeCues;
   if(!list?.length)return [];
   let lo=0,hi=list.length;
   while(lo<hi){
    const mid=(lo+hi)>>>1;
    if(list[mid].startTime<=time)lo=mid+1;else hi=mid
   }
   const result=[];
   for(let i=Math.max(0,lo-8);i<list.length&&i<lo+12;i++){
    const c=list[i];
    if(c.startTime>time+lead)break;
    if(!Number.isFinite(c.startTime)||!(c.endTime>time)||!(c.endTime>c.startTime))continue;
    const text=cueText(c);
    if(text)result.push({start:Math.max(0,Math.round(c.startTime*1000)),
        end:Math.round((Number.isFinite(c.endTime)?c.endTime:c.startTime+6)*1000),text})
   }
   return result
  }catch{return []}
 }
 function trackCaption(s,item){
  const key=item.start+"|"+item.end+"|"+item.text;
  let c=s.trackCache.get(key);
  if(!c){
   c={start:item.start,end:item.end,original:item.text,text:"",lang:s.lang,values:new Map(),engines:new Set()};
   if(s.trackCache.size>=96)s.trackCache.delete(s.trackCache.keys().next().value);
   s.trackCache.set(key,c)
  }
  if(s.textReady&&!c.sent&&s.pending+s.waiting.size<3){
   const host=s.host;
   c.sent=true;s.pending++;
   host.ask({op:"cue",language:s.lang,text:c.original}).then(r=>{
    if(!active(s)||s.host!==host)return;
    if(r.language)c.lang=r.language;
    format(s,c);
    if(r.translating)s.waiting.set(r.id,c);
    if(r.unknown)s.warning=t("Select the caption language","Altyazı dilini seç")
   }).catch(()=>{if(s.host===host)s.warning=t("Text translation unavailable","Metin çevirisi kullanılamıyor")})
     .finally(()=>{s.pending--})
  }
  return c
 }
 function show(s,text,short,detail=short){
  drawCaption(s,text);
  const prefix=s.drm?"DRM · ":"";
  s.badge.textContent=prefix+short;
  tell(prefix+[detail,s.warning].filter(Boolean).join(" · "),!!s.warning)
 }
 function tracksTick(s,now){
  if(s.opt.route!=="monitor"&&(!s.checked||now-s.checked>600)){
   s.checked=now;chooseTracks(s)
  }
  if(!s.primary||!available(s.primary)){
   s.phase="permission";s.kind="waiting";
   const direct=s.opt.route==="monitor";
   const note=direct?t("Allow computer audio in the extension","Eklentiden bilgisayar sesine izin ver"):
     t("Enable player CC or allow computer audio","Oynatıcıda altyazıyı aç ya da bilgisayar sesine izin ver");
   return show(s,"",note,[s.reason,note].filter(Boolean).join(" · "))
  }
  const time=s.v.currentTime-s.opt.syncMs/1000,items=near(s.primary,time,s.opt.lead);
  s.phase="timed";s.kind="tracks";lastLanguage=s.lang;
  const lines=[],live=[];
  for(const [lang,track] of s.native){
   const value=near(track,time,0).map(x=>x.text).join(" ");
   if(value)live.push([lang,value])
  }
  for(const item of items){
   const c=trackCaption(s,item);
   if(item.start>time*1000+1)continue;
   for(const l of s.native.keys())c.values.delete(l);
   for(const [l,value] of live)c.values.set(l,value);
   c.presented=true;format(s,c);
   if(c.text)lines.push(...c.text.split("\n"))
  }
  if(!lines.length)for(const [l,value] of live)lines.push((s.opt.targets.length>1?l.toUpperCase()+" · ":"")+value);
  const codes=[s.lang,...s.native.keys()].filter(Boolean).join(" + ").toUpperCase();
  const badge=[t("Player CC","Oynatıcı CC"),codes].filter(Boolean).join(" · ");
  const info=[badge,s.translator,s.textReady&&s.opt.lead?s.opt.lead+t(" s lookahead"," sn ön çeviri"):t("Synced","Eşzamanlı")].filter(Boolean);
  show(s,[...new Set(lines)].join("\n"),badge,info.join(" · "))
 }
 function alternate(s,drm=false,reason=""){
  if(!active(s)||s.alt)return;
  if(drm)encryptedVideos.set(s.v,s.v.currentSrc||s.v.srcObject);
  const opt=s.opt,v=s.v;
  off("",false,true);
  if(!changed(s)&&!v.ended)on(opt,v,true,reason)
 }
 function systemPlaying(s){
  const v=s.v;
  return !document.hidden&&!v.paused&&!v.seeking&&!v.ended&&!s.stalled&&!v.muted&&v.volume>0&&v.readyState>=2
 }
 function pulse(s){
  if(!active(s)||!s.monitorReady)return;
  if(document.hidden||changed(s)||s.v.ended||!s.overlay.isConnected)return off(t("Computer audio stopped.","Bilgisayar sesi durduruldu."));
  const playing=systemPlaying(s),now=performance.now();
  if(playing===s.playing&&now-s.lastPulse<950)return;
  if(playing!==s.playing){
   s.epoch++;s.playing=playing;s.processed=0;s.lastSignal=now;s.shown=null;s.display=[];s.waiting.clear();s.silent=0;s.lag=0;s.speechAt=0;s.delayed=false;
   s.warning="";s.translator="";s.caption.hidden=true;s.playAt=s.v.currentTime*1000
  }
  s.lastPulse=now;
  s.host.ask({op:"pulse",playing,epoch:s.epoch}).catch(e=>fail(s,e))
 }
 async function allowSystem(s,req){
  if(!s||(!s.alt&&!s.noSignal)||s.kind==="monitor"||!s.sessionKey||req.sessionKey!==s.sessionKey||
     !req.permit||document.hidden||changed(s)||s.v.ended)return status();
  if(!s.alt){
   alternate(s);s=session;
   if(!s?.alt||s.v.ended||changed(s))return status()
  }
  s.kind="monitor";s.phase="starting";s.epoch=0;
  s.host?.close();s.host=null;restore(s);hideSourceTracks(s);s.waiting.clear();s.trackCache.clear();s.shown=null;s.display=[];
  s.translator="";s.warning="";lastLanguage="";
  try{
   s.host=link(r=>{
    if(!active(s)||!s.playing||!systemPlaying(s))return;
    if(r.event==="translation")return translated(s,r);
    if(r.epoch!==s.epoch)return;
    if(r.error)return fail(s,r.error);
    if(r.event==="signal"){
     s.lastSignal=performance.now();
     s.silent=r.silent?s.silent+1:0;
     s.delayed=r.dropped;
     if(!r.silent&&!r.dropped&&!s.speechAt)s.speechAt=s.lastSignal;
     return
    }
    s.speechAt=0;s.lastSignal=performance.now();s.lag=r.lag||0;
    const end=Math.round(Math.max(s.playAt+100,s.v.currentTime*1000-s.lag*s.v.playbackRate));
    accept(s,r,Math.max(Math.round(s.playAt),end-Math.round(3000*s.v.playbackRate)),end)
   },e=>fail(s,e),"monitor");
   const {speech,sourceLanguage,targets,translator,compute,keep,modelKey,englishKey}=s.opt;
   const reply=await s.host.ask({op:"start",input:"monitor",permit:req.permit,speech,sourceLanguage,targets,translator,compute,keep,modelKey,englishKey});
   if(!active(s))return status();
   s.backend=reply.backend;s.monitorReady=true;s.phase="live";
   for(const event of ["play","pause","playing","waiting","seeking","seeked","volumechange","ended"]){
    s.v.addEventListener(event,()=>{
     if(event==="waiting"&&s.v.readyState<3){s.stalled=true;s.stalledAt=s.v.currentTime}
     if(event==="playing"||event==="seeked")s.stalled=false;
     pulse(s)
    },{signal:s.abort.signal})
   }
   pulse(s);tick(s)
  }catch(e){fail(s,e)}
  return status()
 }
 function altTick(s,now){
  if(s.v.ended)return finish(s);
  s.drm=s.drm||protectedPlayer(s.v);
  if(s.kind!=="monitor")return tracksTick(s,now);
  pulse(s);if(!active(s))return;
  const text=visibleLine(s,now,NaN);
  const state=!s.monitorReady?t("Connecting…","Bağlanıyor…"):!s.playing?
    (s.v.muted||!s.v.volume?t("Unmute video","Video sesini aç"):t("Paused","Duraklatıldı")):
    s.delayed||s.speechAt&&now-s.speechAt>7500?t("Audio received · model behind","Ses alındı · model yetişemiyor"):
    s.speechAt&&!s.processed?t("Audio received · transcribing…","Ses alındı · metne çevriliyor…"):
    s.silent>=2||now-s.lastSignal>9000?t("No signal · check output","Sinyal yok · çıkışı kontrol et"):
    t("Live","Canlı")+(s.processed?" · ≈"+(3+s.lag/1000).toFixed(1)+t(" s"," sn"):"");
  const short=t("Computer audio","Bilgisayar sesi")+" · "+state;
  show(s,text,short,[short,s.backend,s.translator].filter(Boolean).join(" · "))
 }
 function on(opts,existing,force=false,reason=""){
  if(session)return status();
  toast?.remove();
  const v=existing||video();
  if(!v){
   tell(t("Play a visible video in this tab first.","Önce bu sekmede görünür bir video oynat."),true);
   notify(v,message);return status()
  }
  if(cues.length&&(source!==v.currentSrc||sourcePage!==pageKey())){
   if(!confirm(t("Discard unsaved captions from the previous video?","Önceki videonun kaydedilmemiş altyazıları silinsin mi?")))return status();
   cues=[]
  }
  const opt={appearance:HexAppearance.normalize(opts.appearance),route:["tracks","video","monitor"].includes(opts.route)?opts.route:"auto",lead:[6,10,16].includes(opts.lead)?opts.lead:0,speech:opts.speech||"smart",compute:opts.compute||"auto",sourceLanguage:opts.sourceLanguage||"auto",translator:opts.translator||"offline",keep:opts.keep===true,targets:opts.targets||[],reading:reading(opts.reading),syncMs:syncValue(opts.syncMs),modelKey:opts.modelKey||"",englishKey:opts.englishKey||""};
  source=v.currentSrc;sourcePage=pageKey();label=document.title.slice(0,90)||"Video";lastLanguage="";
  const drm=protectedPlayer(v);
  const alt=force||drm||opt.route==="tracks"||opt.route==="monitor"||!(v.captureStream||v.mozCaptureStream);
  const s=session={v,opt,alt,reason,drm,modes:new Map(),trackCache:new Map(),kind:alt?"waiting":"video",
    sessionKey:Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-"),srcObject:v.srcObject,src:source,page:pageKey(),rate:v.playbackRate,muted:v.muted,wasPlaying:!v.paused,abort:new AbortController(),
    samples:new Int16Array(48000),pending:0,processed:0,used:0,display:[],waiting:new Map(),created:performance.now(),phase:"starting"};
  v.addEventListener("encrypted",()=>{encryptedVideos.set(v,v.currentSrc||v.srcObject);s.drm=true;if(!s.alt)alternate(s,true)},{signal:s.abort.signal});
  if(opt.targets.length&&!opt.keep){
   v.textTracks?.addEventListener?.("change",()=>hideSourceTracks(s),{signal:s.abort.signal});
   hideSourceTracks(s)
  }
  if(!alt&&opt.lead)v.pause();
  layer(s);
  if(alt)s.shade.hidden=s.note.hidden=s.meter.hidden=true;
  s.timer=setInterval(()=>tick(s),110);tick(s);
  if(!alt&&active(s))start(s);
  return status()
 }
 api.runtime.onMessage.addListener((req,sender,respond)=>{
  if(sender.id!==api.runtime.id||req.channel!=="hex-captions")return;
  if(req.ui)ui=req.ui==="tr"?"tr":"en";
  if(req.op==="timing"){
   if(sender.url!==api.runtime.getURL("popup.html"))return;
   if(session&&session.sessionKey===req.sessionKey){
    session.opt.reading=reading(req.reading);
    session.opt.syncMs=syncValue(req.syncMs);
    session.shown=null;tick(session)
   }
   respond(status());return
  }
  if(req.op==="appearance"){
   if(sender.url!==api.runtime.getURL("popup.html"))return;
   if(session&&session.sessionKey===req.sessionKey){
    session.opt.appearance=HexAppearance.normalize(req.appearance);
    styleCaption(session)
   }
   respond(status());return
  }
  if(req.op==="allowSystem"){
   if(sender.url!==api.runtime.getURL("popup.html"))return;
   allowSystem(session,req).then(respond);return true
  }
  if(req.op==="save"){save().then(respond);return true}
  if(req.op==="off"){Promise.resolve(off(undefined,false,true,true)).then(respond);return true}
  respond(req.op==="on"?on(req):status())
 });
 document.addEventListener("visibilitychange",()=>{
  if(document.hidden&&session?.kind==="monitor")off(t("Computer audio stopped when you left this tab.","Sekmeden çıkınca bilgisayar sesi durduruldu."))
 },true);
 window.addEventListener("pagehide",()=>off(),{capture:true})
})();

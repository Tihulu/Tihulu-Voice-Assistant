// SPDX-License-Identifier: AGPL-3.0-only
// Runs only after an activeTab click. No system audio access, page fetches or history API.
(()=>{
 "use strict";
 if(globalThis.__tihuluCaptions)return;
 globalThis.__tihuluCaptions=true;
 const api=globalThis.browser||chrome;
 const tracks=new WeakMap();
 let session=null,cues=[],message="",source="",label="",lastSpeech="",lastLead=0,counter=0;
 function status(){return {active:!!session,count:cues.length,message,lead:lastLead,speech:lastSpeech}}
 function link(){
  const port=api.runtime.connect({name:"captions"}),waiting=new Map();
  function end(e){
   for(const p of waiting.values()){clearTimeout(p.timer);p.reject(Error(e))}
   waiting.clear()
  }
  port.onDisconnect.addListener(()=>end("Hex Helper bağlantısı kesildi."));
  port.onMessage.addListener(r=>{
   if(!r.id&&r.error)return end(r.error);
   const p=waiting.get(r.id);if(!p)return;
   waiting.delete(r.id);clearTimeout(p.timer);
   if(r.error)p.reject(Error(r.error));else p.resolve(r)
  });
  return {close(){end("Kapandı");port.disconnect()},ask(data){return new Promise((resolve,reject)=>{
    const id=++counter;const timer=setTimeout(()=>{waiting.delete(id);reject(Error("Yerel motor zaman aşımına uğradı."))},175000);
    waiting.set(id,{resolve,reject,timer});port.postMessage({...data,id})
  })}}
 }
 async function save(){
  if(session||!cues.length)return status();
  const c=link();
  try{
   const sorted=[...cues].sort((a,b)=>a.start-b.start);
   if(new TextEncoder().encode(JSON.stringify(sorted)).byteLength>900000)throw Error("Oturum çok uzun. Kısa bölümler halinde kaydet.");
   const r=await c.ask({op:"save",cues:sorted,title:label});
   message="Hex Helper geçmişine kaydedildi · "+r.saved+" satır.";cues=[]
  }catch(e){message=e.message}finally{c.close()}
  return status()
 }
 function off(reason="Altyazı durduruldu."){
  const s=session;session=null;message=reason;
  if(!s)return status();
  clearInterval(s.timer);s.abort.abort();s.host?.close();s.overlay.remove();clearCue(s);
  if(s.node){s.node.onaudioprocess=null;s.node.disconnect()}
  if(s.stream)for(const track of s.stream.getTracks())track.stop();
  s.ctx?.close().catch(()=>{});
  if(s.probe){s.probe.pause();s.probe.removeAttribute("src");s.probe.load()}
  if(s.warming&&s.wasPlaying&&s.video.isConnected&&s.video.currentSrc===source)s.video.play().catch(()=>{});
  return status()
 }
 function notice(s,text){if(session===s){message=text;s.text.textContent=text;s.text.hidden=false}}
 function fail(s,error){if(session===s)off(error.message||String(error))}
 function pack(pcm){
  const bytes=new Uint8Array(pcm.buffer,pcm.byteOffset,pcm.byteLength);let raw="";
  for(let i=0;i<bytes.length;i+=16000)raw+=String.fromCharCode(...bytes.subarray(i,i+16000));
  return btoa(raw)
 }
 function submit(s,partial=false){
  if(session!==s||s.used<800||(!partial&&s.used<s.samples.length))return;
  const audio=s.samples.slice(0,s.used),epoch=s.epoch;
  const end=Math.round(s.input.currentTime*1000),start=Math.max(0,end-Math.round(s.used/16*s.input.playbackRate));
  s.used=0;
  if(s.pending>=7)return off("Model geride kaldı. Daha hızlı bir model seç.");
  s.pending++;
  s.host.ask({op:"pcm",data:pack(audio),speech:lastSpeech}).then(r=>{
   if(session!==s||epoch!==s.epoch)return;
   s.processed=true;message=r.backend||"Hazır";
   if(r.text){
    const cue={start,end,text:r.text};cues.push(cue);
    if(cues.length>3500)cues.shift();
    s.current=cue
   }
  }).catch(e=>fail(s,e)).finally(()=>s.pending--)
 }
 function bindAudio(s){
  const ctx=s.ctx,input=s.input;
  let src;
  if(s.probe){
   src=ctx.createMediaElementSource(input)
  }else{
   const capture=input.captureStream||input.mozCaptureStream;
   if(!capture)throw Error("Videodan ses alınamıyor. Masaüstünden bilgisayar sesini seç.");
   s.stream=capture.call(input);
   if(!s.stream.getAudioTracks().length)throw Error("Ses kanalı açılamadı. Videoyu oynatıp yeniden dene.");
   src=ctx.createMediaStreamSource(s.stream)
  }
  // The graph is never connected audibly. Only the user's original element plays sound.
  const node=s.node=ctx.createScriptProcessor(4096,1,1);
  const mute=ctx.createGain();mute.gain.value=0;
  src.connect(node);node.connect(mute);mute.connect(ctx.destination);
  let sum=0,count=0,phase=0,old=-1;
  node.onaudioprocess=e=>{
   if(session!==s||input.paused||input.seeking||input.readyState<2||old===input.currentTime)return;
   old=input.currentTime;
   const samples=e.inputBuffer.getChannelData(0);
   for(const x of samples){
    sum+=x;count++;phase+=16000;
    if(phase<ctx.sampleRate)continue;
    phase-=ctx.sampleRate;const q=Math.round(Math.max(-1,Math.min(1,sum/count))*32767);sum=count=0;
    if(Math.abs(q)>20)s.heard=true;
    s.samples[s.used++]=q;
    if(s.used===s.samples.length)submit(s);
   }
  };
 }
 function reset(s){
  if(session!==s||s.internal)return;
  s.epoch++;s.used=0;s.current=null;s.processed=false;s.text.hidden=true;clearCue(s);
  if(s.probe){s.probe.currentTime=s.video.currentTime;if(!s.video.paused)s.probe.play().catch(e=>fail(s,e))}
 }
 function clearCue(s){
  if(!s.track)return;
  if(s.cue){try{s.track.removeCue(s.cue)}catch{}s.cue=null}
  s.track.mode="disabled"
 }
 function position(s){
  const v=s.video,r=v.getBoundingClientRect(),box=s.overlay;
  const left=Math.max(0,r.left),right=Math.min(innerWidth,r.right),bottom=Math.min(innerHeight,r.bottom);
  box.hidden=right-left<80||bottom-Math.max(0,r.top)<40;
  const margin=Math.max(14,Math.min(68,Math.floor(r.height*.16)));
  box.style.left=left+"px";box.style.width=Math.max(0,right-left)+"px";
  box.style.bottom=(innerHeight-bottom+margin)+"px";
  box.style.fontSize=Math.max(15,Math.min(34,r.width/34))+"px";
 }
 function fullScreenCue(s,line){
  if(document.fullscreenElement!==s.video||!window.VTTCue){clearCue(s);return}
  if(!line){clearCue(s);return}
  if(s.cue&&s.previous===line)return;
  clearCue(s);
  try{
   if(!tracks.has(s.video))tracks.set(s.video,s.video.addTextTrack("captions","Hex Helper"));
   const at=s.video.currentTime;
   s.track=tracks.get(s.video);s.track.mode="showing";
   s.cue=new VTTCue(Math.max(0,at-.05),at+8,line.text.replaceAll("&","&amp;").replaceAll("<","&lt;"));
   s.track.addCue(s.cue);s.previous=line
  }catch{clearCue(s)}
 }
 function tick(s){
  if(session!==s)return;
  const v=s.video;
  if(!v.isConnected||source!==v.currentSrc||v.mediaKeys)return off("Video değişti. Tekrar açabilirsin.");
  position(s);
  if(!s.input)return;
  const t=v.currentTime*1000;
  if(s.probe){
   const lead=s.probe.currentTime-v.currentTime;
   if(s.warming){
    const seconds=(performance.now()-s.began)/1000;
    if(seconds>30)return off("Ön tampon hazır değil. Canlı modu dene.");
    notice(s,"Hazırlanıyor · "+Math.min(lastLead,Math.floor(lead))+" / "+lastLead+" sn");
    if((lead>=lastLead||s.probe.ended)&&s.processed){
     s.warming=false;s.text.hidden=true;message="Altyazı hazır";
     v.play().catch(()=>notice(s,"Altyazı hazır. Oynat tuşuna bas."))
    }
   }
   if((v.paused&&!s.warming)||lead>lastLead+0.4)s.probe.pause();
   else if(s.probe.paused&&!s.probe.ended&&lead<lastLead-0.1&&(s.warming||!v.paused))s.probe.play().catch(e=>fail(s,e));
   if(s.warming)return;
  }
  if(v.ended&&!s.pending){off("Video bitti. Altyazıları kaydedebilirsin.");return}
  if(!s.heard&&s.input.currentTime-s.initial>10){
   notice(s,"Ses alınamadı. Masaüstünde bilgisayar sesini dene.");return
  }
  if(!s.processed)return;
  let line=s.probe?cues.findLast(c=>c.start<=t&&t<=c.end+250):s.current;
  if(line&&t>line.end+7000)line=null;
  fullScreenCue(s,line);s.text.hidden=!line;s.text.textContent=line?.text||""
 }
 async function begin(s){
  if(session!==s||s.started)return;s.started=true;s.button.remove();
  const v=s.video;
  try{
   s.ctx=new AudioContext();const resume=s.ctx.resume();s.input=v;
   if(lastLead){
    const url=new URL(v.currentSrc,location.href);
    if(!/^https?:$/.test(url.protocol)||url.origin!==location.origin||!Number.isFinite(v.duration)||v.duration-v.currentTime<1||!v.seekable.length)
     throw Error("Ön tampon bu videoda kullanılamıyor. Canlı modu dene.");
    s.wasPlaying=!v.paused;s.warming=true;v.pause();
    const probe=s.probe=document.createElement("video");probe.preload="auto";probe.playsInline=true;
    probe.src=v.currentSrc;probe.currentTime=v.currentTime;probe.playbackRate=v.playbackRate;s.input=probe;
    probe.addEventListener("error",()=>fail(s,Error("Ön okuma açılamadı. Canlı modu dene.")),{signal:s.abort.signal});
   }
   s.samples=new Int16Array(48000);s.initial=v.currentTime;s.began=performance.now();
   s.host=link();const info=s.host.ask({op:"hello"});
   bindAudio(s);
   const playback=s.input.play();
   s.input.addEventListener("ended",()=>submit(s,true),{signal:s.abort.signal});
   v.addEventListener("seeking",()=>reset(s),{signal:s.abort.signal});
   v.addEventListener("ratechange",()=>{if(s.probe)s.probe.playbackRate=v.playbackRate},{signal:s.abort.signal});
   v.addEventListener("play",()=>{if(s.warming)s.warming=false},{signal:s.abort.signal});
   notice(s,lastLead?"Ön tampon hazırlanıyor…":"Dinleniyor…");
   await Promise.all([resume,playback,info]);
   if(session!==s)return;
   s.timer=setInterval(()=>tick(s),125);
  }catch(e){fail(s,e)}
 }
 function on(opts){
  if(session)return status();
  const area=v=>v.clientWidth*v.clientHeight;
  const v=[...document.querySelectorAll("video")].filter(x=>x.currentSrc&&area(x)>0).sort((a,b)=>area(b)-area(a))[0];
  if(!v||v.mediaKeys){message="Uygun video bulunamadı. Korumalı video desteklenmiyor.";return status()}
  if(cues.length&&source!==v.currentSrc){if(!confirm("Kaydedilmemiş önceki altyazılar silinsin mi?"))return status();cues=[]}
  lastSpeech=opts.speech||"";lastLead=[6,10,16].includes(opts.lead)?opts.lead:0;
  source=v.currentSrc;label=document.title.slice(0,90)||"Video";
  const overlay=document.createElement("div");
  overlay.style.cssText="position:fixed;inset:auto;z-index:2147483647;pointer-events:none;text-align:center;line-height:1.55;overflow-wrap:anywhere;";
  const shadow=overlay.attachShadow({mode:"closed"}),text=document.createElement("span"),button=document.createElement("button");
  text.style.cssText="background:rgba(6,14,23,.91);color:white;padding:8px 14px;font:600 1em/1.35 system-ui;border-radius:8px;white-space:pre-wrap;box-decoration-break:clone;";
  button.style.cssText="background:#71e6c6;color:#123238;border:0;padding:13px 18px;font:600 16px system-ui;cursor:pointer;pointer-events:auto;border-radius:10px";
  button.textContent="▶  Hex Helper · Altyazıyı başlat";text.hidden=true;shadow.append(button,text);
  const s=session={video:v,overlay,button,text,abort:new AbortController(),pending:0,epoch:0,used:0};
  function locate(){
   const dest=document.fullscreenElement;
   if(dest!==v)(dest||document.body).append(overlay);
   position(s)
  }
  locate();document.addEventListener("fullscreenchange",locate,{signal:s.abort.signal});
  for(const name of ["resize","scroll"])window.addEventListener(name,()=>position(s),{capture:true,passive:true,signal:s.abort.signal});
  button.onclick=e=>{if(e.isTrusted)begin(s)};
  message="Videodaki başlat düğmesine bas.";return status()
 }
 api.runtime.onMessage.addListener((req,sender,respond)=>{
  if(sender.id!==api.runtime.id||req.channel!=="hex-captions")return;
  if(req.op==="save"){save().then(respond);return true}
  respond(req.op==="on"?on(req):req.op==="off"?off():status())
 });
 window.addEventListener("pagehide",()=>off(),{capture:true})
})();

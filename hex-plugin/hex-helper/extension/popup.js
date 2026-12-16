// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const api=globalThis.browser||chrome, $=id=>document.getElementById(id);
const defaults={ui:"en",route:"auto",lead:6,sourceLanguage:"auto",speech:"smart",compute:"auto",targets:[],keep:true,translator:"offline"};
const key="hex.preferences.v5";
let showChoice=false,opt={...defaults},tab,info,state={},busy=true,problem="",ready=false,route="",linkError="";
try{opt={...defaults,...JSON.parse(localStorage.getItem(key)||"{}")}}catch{}
opt.appearance=HexAppearance.normalize(opt.appearance);
const t=(a,b)=>opt.ui==="tr"?b:a;
const name=code=>{
 try{return new Intl.DisplayNames([opt.ui],{type:"language"}).of(code)||code}
 catch{return code.toUpperCase()}
};
const targets=()=> (info?.targets||"en tr de fr es it nl pl pt ru uk ar ja ko zh hi sv da fi el cs ro hu sk bg hr sr ca he id vi th").split(" ");
const sources=()=>info?.sources?.split(" ")||targets();
const message=(op,extra={})=>api.tabs.sendMessage(tab,{channel:"hex-captions",op,ui:opt.ui,...extra});
function options(id,values,value){
 $(id).replaceChildren(...values.map(([k,label])=>new Option(label,k)));
 $(id).value=value
}
function change(values){
 opt={...opt,...values};try{localStorage.setItem(key,JSON.stringify(opt))}catch{}
 draw();
 if(ready&&values.ui)message("status").then(paint).catch(()=>{})
}
function applyAppearance(appearance){
 opt.appearance=appearance;
 try{localStorage.setItem(key,JSON.stringify(opt))}catch{
  problem=t("Could not save your style.","Görünüm kaydedilemedi.");paint(state)
 }
 if(ready&&state.active){
  message("appearance",{appearance,sessionKey:state.sessionKey}).catch(()=>{
   problem=t("Reload the video tab.","Video sekmesini yenile.");paint(state)
  })
 }
}
function appearanceView(open){
 $("look").setAttribute("aria-expanded",String(open));
 $("look").textContent=open?t("‹ Back","‹ Geri"):t("Aa  Style","Aa  Görünüm");
 $("lookBody").hidden=!open;$("main").hidden=open;
 if(open)HexAppearance.editor($("lookBody"),opt.appearance,t,applyAppearance)
}
function models(){
 $("retry").disabled=busy||!!state?.active;
 $("retry").textContent=t("Retry connection","Yeniden bağlan");
 $("route").classList.toggle("alert",!!linkError);
 $("route").textContent=info?(route==="flatpak"?t("Connected · Flatpak","Bağlı · Flatpak"):route==="native"?t("Connected · Native","Bağlı · Doğrudan"):t("Connected · Desktop link","Bağlı · Masaüstü")):linkError?t("Disconnected","Bağlantı yok"):t("Connecting…","Bağlanıyor…");
 $("repair").hidden=!linkError||!navigator.userAgent.includes("Linux");
 $("computeRow").hidden=!info||opt.speech==="hex"||opt.speech==="desktop"&&info?.speech!=="media";
 if(!info){
  $("models").textContent="";
  $("models").title="";
  $("hint").classList.remove("alert");
  $("hint").textContent=linkError?t("Player subtitles work without the desktop app.","Oynatıcı altyazıları masaüstü uygulaması kapalıyken de çalışır."):"";
  return
 }
 const found=info?.translation||{};
 const kinds=[...new Set([...(info.cudaWorker?["CUDA"]:[]),...(info.accelerators||[])])];
 const hardware=opt.compute==="cpu"?"CPU":kinds.length?kinds.map(k=>k==="Auto"?"Whisper CLI":k).join(" / "):info.cpu?t("CPU only","Yalnız CPU"):t("No runtime","Motor eksik");
 $("hardware").textContent=hardware;
 $("hardware").title=t("Installed programs. Active GPU is checked on the first caption.","Kurulu motorlar. Etkin GPU ilk altyazıda kontrol edilir.");
 if(info.version&&info.version!=="0.8.1")$("route").textContent=t("Restart engine · ","Motoru yeniden başlat · ")+info.version+" → 0.8.1";
 const installed=["argos","nllb","madlad"].filter(k=>found[k]);
 const auto=opt.translator==="offline", direct=opt.translator==="whisper";
 const speech=opt.speech==="desktop"?info.speech:opt.speech;
 const whisper=found.whisperEnglish&&(speech==="smart"||speech==="media");
 const names={argos:"Argos",nllb:"NLLB",madlad:"MADLAD"};
 const summary=[info.hex?"Hex":"",info.media?"Media Center":"",whisper?"Whisper → EN":"",...installed.map(k=>names[k])];
 $("models").textContent=summary.filter(Boolean).join("  ·  ")||t("Load a speech model in Hex or Media Center.","Hex veya Media Center’da bir ses modeli yükle.");
 $("models").title=$("models").textContent+(found.pairs?.length?"\nArgos · "+found.pairs.join(", "):"");
 const hint=(text,alert=false)=>{
  $("hint").classList.toggle("alert",alert);
  $("hint").textContent=text
 };
 const source=opt.sourceLanguage;
 const need=opt.targets.filter(to=>to!==source);
 if(!need.length)return hint(t("The original already matches the target.","Özgün metin zaten hedef dilde."));
 if(opt.translator==="local")return hint(info.localModel?
  t("Sends subtitle text to your desktop model. Its server may forward data.","Metin masaüstü modeline gönderilir. Sunucu verileri iletebilir."):
  t("Choose a local model and port in Hex Helper first.","Önce Hex Helper’da yerel modeli ve portu seç."),true);
 if(found.whisperEnglish===undefined&&info.version)return hint(t("Restart the updated Hex Helper, then reconnect.","Güncellenen Hex Helper’ı yeniden başlatıp bağlan."),true);
 if(direct&&!whisper)return hint(t("Select Media Center and a multilingual Whisper model such as ggml-small.bin.","Media Center ve ggml-small.bin gibi çok dilli bir Whisper modeli seç."),true);
 const multi=auto?(found.nllb||found.madlad):found[opt.translator]&&["nllb","madlad"].includes(opt.translator);
 const pairs=found.pairs||[];
 const pair=(a,b)=>pairs.includes(a+"-"+b);
 const argos=(auto||opt.translator==="argos")&&found.argos;
 const viaText=to=>multi||argos&&(source==="auto"?pairs.some(p=>p.endsWith("-"+to)):pair(source,to)||pair(source,"en")&&pair("en",to));
 const viaAudio=to=>whisper&&(auto||direct)&&(to==="en"||auto&&argos&&pair("en",to));
 const missing=need.filter(to=>!viaText(to)&&!viaAudio(to));
 const codes=missing.join(", ").toUpperCase();
 if(missing.length){
  if(direct)return hint(t("Whisper translates to English only. Select Automatic for ","Whisper yalnızca İngilizceye çevirir. Otomatik seç · ")+codes,true);
  if(!auto&&missing.includes("en")&&whisper)return hint(t("Switch to Whisper → English to use your speech model.","Ses modelini kullanmak için Whisper → İngilizce seç."),true);
  if(!auto&&!found[opt.translator])return hint(names[opt.translator]+t(" is unavailable. Try Automatic."," kullanılamıyor. Otomatik seç."),true);
  const en=need.includes("en")&&viaAudio("en")?t("Whisper → EN ready. ","Whisper → EN hazır. "):"";
  if(whisper&&auto&&missing.every(to=>to!=="en")){
   const routes=missing.map(to=>"EN → "+to.toUpperCase()).join(", ");
   return hint(en+t("Add an Argos pair in Media Center or use NLLB · ","Media Center’da Argos dil çifti ekle veya NLLB kullan · ")+routes,true)
  }
  if(found.package===false)return hint(t("Media Center translation worker missing · ","Media Center çeviri bileşeni bulunamadı · ")+codes,true);
  if(found.runtime===false)return hint(t("Install the Media Center AI runtime for ","Media Center yapay zekâ ortamını kur · ")+codes,true);
  return hint(t("Install a translation model in Media Center for ","Media Center’da çeviri modeli kur · ")+codes,true)
 }
 if(need.some(to=>!viaText(to)&&viaAudio(to)))return hint(t("Whisper translates audio locally to English. Try 10 s if captions lag.","Whisper sesi cihazında İngilizceye çevirir. Gecikirse 10 sn dene."));
 if(argos&&!multi)return hint("Argos · "+pairs.slice(0,6).join(", ")+(pairs.length>6?"…":""));
 hint(t("If a translation is late, the original stays visible.","Çeviri gecikirse özgün metin görünür."))
}
function draw(){
 document.documentElement.lang=opt.ui;
 appearanceView(!$("lookBody").hidden);
 for(const lang of ["en","tr"])$(lang).setAttribute("aria-pressed",String(lang===opt.ui));
 const labels={
 otherSource:t("Switch to computer audio…","Bilgisayar sesine geç…"),
 inputTitle:t("Caption source","Altyazı kaynağı"),
 grantNote:t("Other apps and notifications on this output can also be transcribed. No microphone. Switching tabs stops access.","Bu çıkıştaki diğer uygulamalar ve bildirimler de yazıya dökülebilir. Mikrofon açılmaz. Sekme değiştirince erişim biter."),
 allow:t("Allow computer audio once","Bilgisayar sesine bir kez izin ver"),
 computeTitle:t("Compute","İşlemci"),sub:t("Video captions","Video altyazıları")+" · 0.8.1",speechTitle:t("Speech engine","Ses motoru"),sourceTitle:t("Spoken language","Konuşma dili"),
 delayTitle:t("Playback delay","Oynatma gecikmesi"),targetTitle:t("Target languages","Hedef diller")+" · "+opt.targets.length+"/6",
 original:t("Original only","Sadece özgün"),keepText:t("Also show the original","Özgün metni de göster"),
 translatorTitle:t("Translation engine","Çeviri motoru"),save:t("Save","Kaydet")
 };
 for(const [id,label] of Object.entries(labels))$(id).textContent=label;
 options("input",[["auto",t("Automatic · DRM fallback","Otomatik · DRM desteği")],["tracks",t("Player subtitles","Oynatıcı altyazıları")],["video",t("Video audio","Video sesi")],["monitor",t("Computer audio · live","Bilgisayar sesi · canlı")]],opt.route);
 options("speech",[["smart",t("Automatic","Otomatik")],["media","Media Center"],["hex","Hex CLI"],["desktop",t("Desktop setting","Masaüstü ayarı")]],opt.speech);
 options("compute",[["auto",t("Automatic","Otomatik")],["gpu",t("GPU only","Sadece GPU")],["cpu",t("CPU only","Sadece CPU")],["desktop",t("Desktop","Masaüstü")]],opt.compute||"auto");
 const names=codes=>codes.map(k=>[k,name(k)+"  ·  "+k.toUpperCase()]);
 options("source",[["auto",t("Auto-detect","Otomatik algıla")],...names(sources())],opt.sourceLanguage);
 $("delay").replaceChildren(...[0,6,10,16].map(sec=>{
  const b=document.createElement("button");b.textContent=sec?sec+t(" sec"," sn"):t("Live","Canlı");
  b.setAttribute("aria-pressed",String(sec===opt.lead));b.onclick=()=>change({lead:sec});return b
 }));
 $("chips").replaceChildren(...opt.targets.map(code=>{
  const b=document.createElement("button");b.textContent=name(code)+"  ×";b.title=t("Remove ","Kaldır · ")+name(code);
  b.onclick=()=>change({targets:opt.targets.filter(k=>k!==code)});return b
 }));
 options("add",[["",opt.targets.length>=6?t("Six languages selected","Altı dil seçildi"):t("+ Add a target language","+ Hedef dil ekle")],...names(targets().filter(k=>!opt.targets.includes(k)))],"");
 $("translation").hidden=$("originalRow").hidden=!opt.targets.length;
 $("keep").checked=opt.keep;
 options("translator",[["offline",t("Media Center · Automatic","Media Center · Otomatik")],["whisper",t("Whisper → English","Whisper → İngilizce")],["argos","Argos Translate"],["nllb","NLLB 600M"],["madlad","MADLAD 400"],["local",t("Desktop model · Jan / local API","Masaüstü modeli · Jan / yerel API")]],opt.translator);
 models();paint(state)
}
function paint(s){
 state=s||{};const on=!!state.active;
 if(on&&state.backend?.includes(" · GPU · "))$("hardware").textContent="GPU · "+state.backend.split(" · GPU · ").pop();
 else if(on&&state.backend?.includes(" · CPU"))$("hardware").textContent="CPU";
 const waiting=on&&state.phase==="permission",cc=on?state.kind==="tracks":opt.route==="tracks",monitor=on?state.kind==="monitor":opt.route==="monitor";
 $("timing").hidden=monitor||waiting;
 $("speechRow").hidden=on&&cc;
 $("delayTitle").textContent=cc?t("Translate ahead","Önceden çevir"):t("Playback delay","Oynatma gecikmesi");
 if(!on)showChoice=false;
 $("otherSource").hidden=!state.canSystem||!on||!cc||showChoice||!!state.warning;
 $("grant").hidden=!state.canSystem||!on||!$("otherSource").hidden;
 $("models").hidden=on&&cc;
 $("computeRow").hidden=on&&cc||!info||opt.speech==="hex"||opt.speech==="desktop"&&info?.speech!=="media";
 $("allow").disabled=busy||!state.canSystem||!state.sessionKey;
 $("state").classList.toggle("wait",waiting);
 $("state").textContent=waiting?t("WAIT","BEKLE"):on?t("ON","AÇIK"):t("OFF","KAPALI");$("state").classList.toggle("on",on);
 $("toggle").textContent=on?t("Stop captions","Altyazıyı durdur"):t("Start captions","Altyazıyı başlat");$("toggle").className=on?"off":"";
 for(const e of document.querySelectorAll("#main section button,#main section select,#main section input"))e.disabled=on||busy;
 $("add").disabled=on||busy||opt.targets.length>=6;
 const stale=info?.version&&info.version!=="0.8.1";
 const standalone=opt.route==="tracks";
 $("toggle").disabled=busy||!tab||(!on&&!standalone&&(!info||stale));
 $("save").disabled=busy||on||!state.count||!info;
 $("retry").disabled=busy||on;
 let details=stale&&!standalone?t("Save, quit the old engine, reopen Hex Helper and retry.","Kaydet, eski motoru kapat, Hex Helper’ı yeniden açıp bağlan."):state.message||t("Open a video and start captions.","Videoyu açıp altyazıyı başlat.");
 if(state.language)details+=" · "+name(state.language);
 if(state.count)details+=" · "+state.count+t(" cues"," satır");
 const issue=linkError?(linkError==="DESKTOP_OFF"?
  t("Open Hex Helper and retry. If it stays offline, run the command below.","Hex Helper’ı açıp yeniden bağlan. Bağlantı kurulamazsa aşağıdaki komutu çalıştır."):
  linkError==="DESKTOP_PAIR"?t("Reload this extension and retry.","Eklentiyi yenileyip tekrar bağlan."):
  linkError==="UPDATE"?t("Update Hex Helper to 0.8.1.","Hex Helper’ı 0.8.1 sürümüne güncelle."):linkError):"";
 if(on&&state.kind==="tracks"&&opt.targets.length&&opt.translator!=="local"){
  $("hint").textContent=t("Player tracks first. Missing languages need a text translator.","Önce oynatıcı altyazıları kullanılır. Eksik diller için metin çevirisi gerekir.")
 }
 const visibleIssue=standalone||on?"":issue;
 $("status").classList.toggle("alert",!!problem||!!state.error||!!visibleIssue);
 $("status").textContent=problem||visibleIssue||details
}
async function allowOnce(event){
 if(!event.isTrusted||busy||!state.canSystem||!state.sessionKey)return;
 const sessionKey=state.sessionKey;
 busy=true;problem="";paint(state);
 try{
  const link=await globalThis.HexTransport.desktop();
  if(link.info.version!=="0.8.1")throw Error("UPDATE");
  const {permit}=await link.send({op:"permit"});
  if(!permit)throw Error("DESKTOP_OFF");
  paint(await message("allowSystem",{permit,sessionKey}))
 }catch(e){
  problem=t("Open the updated Hex Helper and try again. ","Güncel Hex Helper’ı açıp yeniden dene. ")+e.message
 }finally{busy=false;paint(state)}
}
async function invoke(op){
 busy=true;problem="";paint(state);
 if(op==="off")$("toggle").textContent=t("Stopping…","Durduruluyor…");
 try{
  if(!ready){await api.scripting.executeScript({target:{tabId:tab},files:["appearance.js","video.js"]});ready=true}
  paint(await message(op,op==="on"?opt:{}))
 }catch(e){ready=false;problem=t("Reload the video tab, then retry. ","Video sekmesini yenileyip tekrar dene. ")+e.message}
 finally{busy=false;models();paint(state)}
}
async function connect(){
 busy=true;problem="";linkError="";info=null;route="";draw();
 try{
  const result=await globalThis.HexTransport.probe();
  info=result.info;route=result.mode
 }catch(e){linkError=e.message||"DESKTOP_OFF"}
 finally{busy=false;draw()}
}
async function init(){
 draw();
 $("look").onclick=()=>appearanceView($("lookBody").hidden);
 document.addEventListener("keydown",ev=>{
  if(ev.key==="Escape"&&!$("lookBody").hidden){ev.preventDefault();appearanceView(false);$("look").focus()}
 });
 $("en").onclick=()=>change({ui:"en"});$("tr").onclick=()=>change({ui:"tr"});
 $("otherSource").onclick=()=>{showChoice=true;paint(state)};
 $("allow").onclick=allowOnce;
 $("input").onchange=e=>change({route:e.target.value});
 $("compute").onchange=e=>change({compute:e.target.value});
 $("speech").onchange=e=>change({speech:e.target.value});
 $("source").onchange=e=>change({sourceLanguage:e.target.value});
 $("translator").onchange=e=>change({translator:e.target.value});
 $("keep").onchange=e=>change({keep:e.target.checked});
 $("add").onchange=e=>{if(e.target.value&&opt.targets.length<6)change({targets:[...opt.targets,e.target.value]})};
 $("dual").onclick=()=>change({targets:["en","tr"]});$("original").onclick=()=>change({targets:[]});
 $("toggle").onclick=()=>invoke(state.active?"off":"on");$("save").onclick=()=>invoke("save");
 tab=(await api.tabs.query({active:true,currentWindow:true}))[0]?.id;
 try{state=await message("status");ready=!!state;if(state?.active&&state.options)opt={...opt,...state.options,ui:opt.ui}}catch{}
 $("retry").onclick=connect;
 await connect();
 setInterval(async()=>{
  if(ready&&state.active&&!busy)try{const next=await message("status");if(!busy&&state.active)paint(next)}catch{ready=false;paint({});}
 },600)
}
init().catch(e=>{problem=e.message;paint({})});

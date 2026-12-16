// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const api=globalThis.browser||chrome, $=id=>document.getElementById(id);
const defaults={ui:"en",route:"auto",lead:6,sourceLanguage:"auto",speech:"smart",compute:"auto",targets:[],keep:false,translator:"desktop",reading:"comfort",syncMs:0,modelKey:"",englishKey:""};
const key="hex.preferences.v5";
let showChoice=false,opt={...defaults},tab,info,state={},busy=true,problem="",ready=false,route="",linkError="";
try{opt={...defaults,...JSON.parse(localStorage.getItem(key)||"{}")}}catch{}
// v5 defaulted to showing the source even with just one target selected.
// Preserve all other choices. An explicit bilingual opt-in after migration persists.
if(opt.languagePolicy!==2){
 opt.keep=false;opt.languagePolicy=2;
 if(opt.translator==="offline")opt.translator="desktop";
 try{localStorage.setItem(key,JSON.stringify(opt))}catch{}
}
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
 if(open)$("modelPanel").hidden=true;
 $("lookBody").hidden=!open;$("main").hidden=open||!$("modelPanel").hidden;
 toolLabel();
 if(open)HexAppearance.editor($("lookBody"),opt.appearance,t,applyAppearance)
}
function toolLabel(){
 const open=!$("modelPanel").hidden;
 $("tools").textContent=open?t("‹ Back","‹ Geri"):t("AI · Sync","AI · Senk.");
 $("tools").setAttribute("aria-expanded",String(open))
}
function modelView(open){
 $("modelPanel").hidden=!open;
 appearanceView(false);toolLabel();
 if(open)modelControls()
}
function offsetLabel(){
 $("offsetRead").textContent=(opt.syncMs>0?"+":"")+opt.syncMs+" ms"
}
function applyTiming(){
 opt.syncMs=Number($("offset").value);opt.reading=$("pace").value;offsetLabel();
 try{localStorage.setItem(key,JSON.stringify(opt))}catch{}
 if(ready&&state.active)message("timing",{syncMs:opt.syncMs,reading:opt.reading,sessionKey:state.sessionKey}).catch(()=>{})
}
function modelControls(){
 const list=info?.models||[],installed=info?.translation||{};
 const populate=(id,key,english)=>{
  const choices=list.filter(m=>!english||m.english).map(m=>[m.key,m.name+" · "+[m.gpu&&t("GPU candidate","GPU adayı"),m.cpu&&"CPU"].filter(Boolean).join(" / ")]);
  const preferred=english?info?.englishKey:info?.modelKey;
  const title=list.find(m=>m.key===preferred)?.name||t("Auto","Otomatik");
  const values=[["",t("Desktop · ","Masaüstü · ")+title],["auto",t("Automatic","Otomatik")],...choices];
  if(opt[key]&&!values.some(([v])=>v===opt[key]))values.push([opt[key],t("Unavailable · choose again","Bulunamadı · tekrar seç")]);
  options(id,values,opt[key]);
  $(id).disabled=!!state.active||busy||!info;
 };
 populate("asrModel","modelKey",false);populate("englishModel","englishKey",true);
 const labels={modelLabel:t("Installed AI models","Kurulu AI modelleri"),asrLabel:t("Speech recognition","Konuşma tanıma"),
  englishLabel:t("Whisper translation → English","Whisper çevirisi → İngilizce"),
  marketHelp:t("Install models and test GPU in Hex Helper → AI Market. Model changes apply to the next session.","Model kurmak ve GPU’yu denemek için Hex Helper → AI Market’i aç. Model seçimi sonraki oturumda uygulanır."),
  readLabel:t("Reading & sync","Okuma ve senkron"),paceLabel:t("Reading pace","Okuma hızı"),
  offsetLabel:t("Subtitle offset","Altyazı kaydırma"),timingReset:t("Reset","Sıfırla"),earlier:t("Earlier","Daha erken"),later:t("Later","Daha geç"),
  timingHelp:t("Adjust while playing. Use delayed playback for earlier speech captions. Player subtitles follow their own timestamps.","Oynatırken ayarla. Konuşma altyazısını erkene almak için gecikmeli oynatmayı kullan. Oynatıcı altyazıları kendi zamanlarını izler.")};
 for(const [id,title] of Object.entries(labels))$(id).textContent=title;
 $("installedPairs").textContent=[installed.whisperEnglish&&"Whisper → EN",installed.argos&&"Argos · "+(installed.pairs||[]).slice(0,8).join(", ").toUpperCase(),installed.nllb&&"NLLB",installed.madlad&&"MADLAD"].filter(Boolean).join("  /  ");
 options("pace",[["fast",t("Fast","Hızlı")],["comfort",t("Balanced","Dengeli")],["relaxed",t("Relaxed","Rahat")]],opt.reading);
 $("offset").value=opt.syncMs;offsetLabel()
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
 if(info.version&&info.version!=="0.9.2")$("route").textContent=t("Restart engine · ","Motoru yeniden başlat · ")+info.version+" → 0.9.2";
 const installed=["argos","nllb","madlad"].filter(k=>found[k]);
 const service=opt.translator==="desktop"?info.captionTranslator||"offline":opt.translator;
 const auto=service==="offline", direct=service==="whisper";
 const speech=opt.speech==="desktop"?info.speech:opt.speech;
 const chosen=opt.englishKey||info.englishKey||opt.modelKey||info.modelKey;
 const available=info.models?.some(m=>(!chosen||chosen==="auto"||chosen===m.key)&&m.english&&
  (opt.compute==="gpu"?m.gpu:opt.compute==="cpu"?m.cpu:m.cpu||m.gpu));
 const whisper=(available??found.whisperEnglish)&&(speech==="smart"||speech==="media");
 const names={argos:"Argos",nllb:"NLLB",madlad:"MADLAD"};
 const summary=[info.hex?"Hex":"",info.media?"Whisper":"",whisper?"Whisper → EN":"",...installed.map(k=>names[k])];
 $("models").textContent=summary.filter(Boolean).join("  ·  ")||t("Load a speech model in Hex or AI Market.","Hex veya AI Market’te bir ses modeli yükle.");
 $("models").title=$("models").textContent+(found.pairs?.length?"\nArgos · "+found.pairs.join(", "):"");
 const hint=(text,alert=false)=>{
  $("hint").classList.toggle("alert",alert);
  $("hint").textContent=text
 };
 const source=opt.sourceLanguage;
 const need=opt.targets.filter(to=>to!==source);
 if(!need.length)return hint(t("The original already matches the target.","Özgün metin zaten hedef dilde."));
 if(service==="local")return hint(info.localModel?
  t("Sends subtitle text to your desktop model. Its server may forward data.","Metin masaüstü modeline gönderilir. Sunucu verileri iletebilir."):
  t("Choose a local model and port in Hex Helper first.","Önce Hex Helper’da yerel modeli ve portu seç."),true);
 if(found.whisperEnglish===undefined&&info.version)return hint(t("Restart the updated Hex Helper, then reconnect.","Güncellenen Hex Helper’ı yeniden başlatıp bağlan."),true);
 if(direct&&!whisper)return hint(t("Select a multilingual Whisper model in AI Market.","AI Market’te çok dilli bir Whisper modeli seç."),true);
 const multi=auto?(found.nllb||found.madlad):found[service]&&["nllb","madlad"].includes(service);
 const pairs=found.pairs||[];
 const pair=(a,b)=>pairs.includes(a+"-"+b);
 const argos=(auto||service==="argos")&&found.argos;
 const viaText=to=>multi||argos&&(source==="auto"?pairs.some(p=>p.endsWith("-"+to)):pair(source,to)||pair(source,"en")&&pair("en",to));
 const viaAudio=to=>whisper&&(auto||direct)&&(to==="en"||auto&&argos&&pair("en",to));
 const missing=need.filter(to=>!viaText(to)&&!viaAudio(to));
 const codes=missing.join(", ").toUpperCase();
 if(missing.length){
  if(direct)return hint(t("Whisper translates to English only. Select Automatic for ","Whisper yalnızca İngilizceye çevirir. Otomatik seç · ")+codes,true);
  if(!auto&&missing.includes("en")&&whisper)return hint(t("Switch to Whisper → English to use your speech model.","Ses modelini kullanmak için Whisper → İngilizce seç."),true);
  if(!auto&&!found[service])return hint(names[service]+t(" is unavailable. Try Automatic."," kullanılamıyor. Otomatik seç."),true);
  const en=need.includes("en")&&viaAudio("en")?t("Whisper → EN ready. ","Whisper → EN hazır. "):"";
  if(whisper&&auto&&missing.every(to=>to!=="en")){
   const routes=missing.map(to=>"EN → "+to.toUpperCase()).join(", ");
   return hint(en+t("Add an Argos pair in AI Market or use NLLB · ","AI Market’te Argos dil çifti ekle veya NLLB kullan · ")+routes,true)
  }
  if(found.package===false)return hint(t("Add a translation model in AI Market · ","AI Market’ten çeviri modeli ekle · ")+codes,true);
  if(found.runtime===false)return hint(t("Install translation support in AI Market for ","AI Market’ten çeviri desteğini kur · ")+codes,true);
  return hint(t("Install a translation model in AI Market for ","AI Market’te çeviri modeli kur · ")+codes,true)
 }
 if(need.some(to=>!viaText(to)&&viaAudio(to)))return hint(t("Whisper translates audio locally to English. Try 10 s if captions lag.","Whisper sesi cihazında İngilizceye çevirir. Gecikirse 10 sn dene."));
 if(argos&&!multi)return hint("Argos · "+pairs.slice(0,6).join(", ")+(pairs.length>6?"…":""));
 hint(opt.keep?t("Original and translated lines","Özgün ve çevrilmiş satırlar"):t("Only selected languages will appear.","Yalnızca seçili diller gösterilir."))
}
function draw(){
 document.documentElement.lang=opt.ui;
 appearanceView(!$("lookBody").hidden);modelControls();
 for(const lang of ["en","tr"])$(lang).setAttribute("aria-pressed",String(lang===opt.ui));
 const labels={
 otherSource:t("Switch to computer audio…","Bilgisayar sesine geç…"),
 inputTitle:t("Caption source","Altyazı kaynağı"),
 grantNote:t("Other apps and notifications on this output can also be transcribed. No microphone. Switching tabs stops access.","Bu çıkıştaki diğer uygulamalar ve bildirimler de yazıya dökülebilir. Mikrofon açılmaz. Sekme değiştirince erişim biter."),
 allow:t("Allow computer audio once","Bilgisayar sesine bir kez izin ver"),
 computeTitle:t("Compute","İşlemci"),sub:t("Video captions","Video altyazıları")+" · 0.9.2",speechTitle:t("Speech engine","Ses motoru"),sourceTitle:t("Spoken language","Konuşma dili"),
 delayTitle:t("Playback delay","Oynatma gecikmesi"),targetTitle:t("Target languages","Hedef diller")+" · "+opt.targets.length+"/6",
 original:t("Original only","Sadece özgün"),keepText:t("Also show the original","Özgün metni de göster"),
 translatorTitle:t("Translation engine","Çeviri motoru"),save:t("Save","Kaydet")
 };
 for(const [id,label] of Object.entries(labels))$(id).textContent=label;
 options("input",[["auto",t("Automatic · DRM fallback","Otomatik · DRM desteği")],["tracks",t("Player subtitles","Oynatıcı altyazıları")],["video",t("Video audio","Video sesi")],["monitor",t("Computer audio · live","Bilgisayar sesi · canlı")]],opt.route);
 options("speech",[["smart",t("Automatic","Otomatik")],["media",t("Local Whisper","Yerel Whisper")],["hex","Hex CLI"],["desktop",t("Desktop setting","Masaüstü ayarı")]],opt.speech);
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
 options("translator",[["desktop",t("AI Market · Desktop","AI Market · Masaüstü")],["offline",t("Automatic · Offline","Otomatik · Çevrimdışı")],["whisper",t("Whisper → English","Whisper → İngilizce")],["argos","Argos Translate"],["nllb","NLLB 600M"],["madlad","MADLAD 400"],["local",t("Desktop model · Jan / local API","Masaüstü modeli · Jan / yerel API")]],opt.translator);
 models();paint(state)
}
function paint(s){
 state=s||{};const on=!!state.active;
 if(on&&state.backend?.includes(" · GPU · "))$("hardware").textContent="GPU · "+state.backend.split(" · GPU · ").pop();
 else if(on&&state.backend?.includes(" · CPU"))$("hardware").textContent="CPU";
 const fallback=on&&opt.compute!=="cpu"&&state.backend?.includes(" · CPU · ");
 $("gpuNote").hidden=!fallback;
 if(fallback){
  const reason=state.backend.split(" · CPU · ").pop();
  $("hardware").title=reason;
  $("gpuNote").textContent=t("Running on CPU. ","CPU kullanılıyor. ")+reason+
   t(". Open Hex Helper → AI Market → GPU & runtime.",". Hex Helper → AI Market → GPU ve motor ekranını aç.")
 }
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
 const stale=info?.version&&info.version!=="0.9.2";
 const standalone=opt.route==="tracks";
 $("toggle").disabled=busy||!tab||(!on&&!standalone&&(!info||stale));
 $("save").disabled=busy||on||!state.count||!info;
 $("retry").disabled=busy||on;
 let details=stale&&!standalone?t("Save, quit the old engine, reopen Hex Helper and retry.","Kaydet, eski motoru kapat, Hex Helper’ı yeniden açıp bağlan."):state.message||t("Open a video and start captions.","Videoyu açıp altyazıyı başlat.");
 if(state.language)details+=" · "+t("Source ","Kaynak ")+name(state.language);
 if(state.count)details+=" · "+state.count+t(" cues"," satır");
 const issue=linkError?(linkError==="DESKTOP_OFF"?
  t("Open Hex Helper and retry. If it stays offline, run the command below.","Hex Helper’ı açıp yeniden bağlan. Bağlantı kurulamazsa aşağıdaki komutu çalıştır."):
  linkError==="DESKTOP_PAIR"?t("Reload this extension and retry.","Eklentiyi yenileyip tekrar bağlan."):
  linkError==="UPDATE"?t("Update Hex Helper to 0.9.2.","Hex Helper’ı 0.9.2 sürümüne güncelle."):linkError):"";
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
  if(link.info.version!=="0.9.2")throw Error("UPDATE");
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
 $("tools").onclick=()=>modelView($("modelPanel").hidden);
 $("offset").oninput=$("pace").onchange=applyTiming;
 $("timingReset").onclick=()=>{$("offset").value=0;$("pace").value="comfort";applyTiming()};
 $("asrModel").onchange=e=>change({modelKey:e.target.value,speech:"media"});
 $("englishModel").onchange=e=>change({englishKey:e.target.value});
 $("look").onclick=()=>appearanceView($("lookBody").hidden);
 document.addEventListener("keydown",ev=>{
  if(ev.key==="Escape"&&!$("modelPanel").hidden){ev.preventDefault();modelView(false);$("tools").focus()}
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
 $("add").onchange=e=>{if(e.target.value&&opt.targets.length<6)change({targets:[...opt.targets,e.target.value],keep:opt.targets.length?opt.keep:false})};
 $("englishOnly").onclick=()=>change({targets:["en"],keep:false});
 $("dual").onclick=()=>change({targets:["en","tr"],keep:false});$("original").onclick=()=>change({targets:[],keep:false});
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

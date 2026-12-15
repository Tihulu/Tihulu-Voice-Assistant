// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const api=globalThis.browser||chrome, $=id=>document.getElementById(id);
const defaults={ui:"en",lead:6,sourceLanguage:"auto",speech:"smart",targets:[],keep:true,translator:"offline"};
const key="hex.preferences.v5";
let opt={...defaults},tab,info,state={},busy=true,problem="",ready=false,route="",linkError="";
try{opt={...defaults,...JSON.parse(localStorage.getItem(key)||"{}")}}catch{}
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
function models(){
 $("retry").disabled=busy||!!state?.active;
 $("retry").textContent=t("Retry connection","Yeniden bağlan");
 $("route").classList.toggle("alert",!!linkError);
 $("route").textContent=info?(route==="flatpak"?t("Connected · Flatpak","Bağlı · Flatpak"):route==="native"?t("Connected · Native","Bağlı · Doğrudan"):t("Connected · Desktop link","Bağlı · Masaüstü")):linkError?t("Disconnected","Bağlantı yok"):t("Connecting…","Bağlanıyor…");
 $("repair").hidden=!linkError;
 if(!info){
  $("models").textContent="";
  $("models").title="";
  $("hint").classList.remove("alert");
  $("hint").textContent=linkError?t("Reconnect to check installed models.","Kurulu modelleri görmek için yeniden bağlan."):"";
  return
 }
 const found=info?.translation||{};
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
 for(const lang of ["en","tr"])$(lang).setAttribute("aria-pressed",String(lang===opt.ui));
 const labels={
 sub:t("Video captions","Video altyazıları")+" · 0.5.2",speechTitle:t("Speech engine","Ses motoru"),sourceTitle:t("Spoken language","Konuşma dili"),
 delayTitle:t("Playback delay","Oynatma gecikmesi"),targetTitle:t("Target languages","Hedef diller")+" · "+opt.targets.length+"/6",
 original:t("Original only","Sadece özgün"),keepText:t("Also show the original","Özgün metni de göster"),
 translatorTitle:t("Translation engine","Çeviri motoru"),save:t("Save","Kaydet")
 };
 for(const [id,label] of Object.entries(labels))$(id).textContent=label;
 options("speech",[["smart",t("Automatic","Otomatik")],["media","Media Center"],["hex","Hex CLI"],["desktop",t("Desktop setting","Masaüstü ayarı")]],opt.speech);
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
 $("state").textContent=on?t("ON","AÇIK"):t("OFF","KAPALI");$("state").classList.toggle("on",on);
 $("toggle").textContent=on?t("Stop captions","Altyazıyı durdur"):t("Start captions","Altyazıyı başlat");$("toggle").className=on?"off":"";
 for(const e of document.querySelectorAll("section button,section select,section input"))e.disabled=on||busy;
 $("add").disabled=on||busy||opt.targets.length>=6;
 $("toggle").disabled=busy||!tab||(!on&&!info);
 $("save").disabled=busy||on||!state.count||!info;
 $("retry").disabled=busy||on;
 let details=state.message||t("Open a video and start captions.","Videoyu açıp altyazıyı başlat.");
 if(state.language)details+=" · "+name(state.language);
 if(state.count)details+=" · "+state.count+t(" cues"," satır");
 const issue=linkError?(linkError==="DESKTOP_OFF"?
  t("Open Hex Helper and retry. If it stays offline, run the command below.","Hex Helper’ı açıp yeniden bağlan. Bağlantı kurulamazsa aşağıdaki komutu çalıştır."):
  linkError==="DESKTOP_PAIR"?t("Reload this extension and retry.","Eklentiyi yenileyip tekrar bağlan."):
  linkError==="UPDATE"?t("Update Hex Helper to 0.5.2.","Hex Helper’ı 0.5.2 sürümüne güncelle."):linkError):"";
 $("status").classList.toggle("alert",!!problem||!!state.error||!!issue);
 $("status").textContent=problem||issue||details
}
async function invoke(op){
 busy=true;problem="";paint(state);
 try{
  if(!ready){await api.scripting.executeScript({target:{tabId:tab},files:["video.js"]});ready=true}
  paint(await message(op,op==="on"?opt:{}))
 }catch(e){ready=false;problem=t("Reload the video tab, then retry. ","Video sekmesini yenileyip tekrar dene. ")+e.message}
 finally{busy=false;paint(state)}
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
 $("en").onclick=()=>change({ui:"en"});$("tr").onclick=()=>change({ui:"tr"});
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

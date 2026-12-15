// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const api=globalThis.browser||chrome, $=id=>document.getElementById(id);
let tab,active=false,timer,ready=false;
async function message(op,extra={}){return api.tabs.sendMessage(tab,{channel:"hex-captions",op,...extra})}
function paint(s){
 active=s.active;$("state").textContent=active?"ON":"OFF";$("toggle").className=active?"off":"";
 $("toggle").textContent=active?"Altyazıyı kapat":"Altyazıyı aç";
 $("lead").disabled=$("speech").disabled=active;$("save").disabled=active||!s.count;
 if(active){$("lead").value=String(s.lead);$("speech").value=s.speech}
 $("status").textContent=(s.message||"Videoyu aç ve altyazıyı başlat.")+(s.count?" · "+s.count+" satır":"")
}
async function run(){
 tab=(await api.tabs.query({active:true,currentWindow:true}))[0].id;
 try{paint(await message("status"));ready=true}catch{}
 $("toggle").onclick=async()=>{
  $("toggle").disabled=true;
  try{
   if(!ready){await api.scripting.executeScript({target:{tabId:tab},files:["video.js"]});ready=true}
   paint(await message(active?"off":"on",{lead:Number($("lead").value),speech:$("speech").value}))
  }catch{ $("status").textContent="Sekmeye erişilemedi. Normal bir video sayfasında yeniden dene." }
  finally{$("toggle").disabled=false}
 };
 $("save").onclick=async()=>{
  $("save").disabled=true;
  try{paint(await message("save"))}catch{$("status").textContent="Oturum kaydedilemedi."}
 };
 timer=setInterval(async()=>{if(ready&&active)try{paint(await message("status"))}catch{clearInterval(timer)}},1000)
}
run().catch(()=>{$("status").textContent="Sekme açılamadı."});

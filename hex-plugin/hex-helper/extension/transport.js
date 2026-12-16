// SPDX-License-Identifier: AGPL-3.0-only
// Only loaded by the popup and background, never injected into a page.
"use strict";
globalThis.HexTransport=(()=>{
 const api=globalThis.browser||chrome,host="io.github.tihulu.hex_helper";
 const desktopOnly=api.runtime.getManifest?.().permissions?.includes("nativeMessaging")===false;
 const valid=info=>typeof info?.sources==="string"&&typeof info?.targets==="string";
 const missing=e=>/not found|no such native|unavailable|not installed|not available|could not establish|no application|not exist|native host has exited|bulunamadı|nicht gefunden|introuvable/i.test(String(e?.message||e));
 async function desktop(){
  // The installed engine rotates this restricted key on each launch. The extension
  // manifest exposes none of its files to sites. Never accept a URL from a tab.
  let pair;
  try{
   const file=api.runtime.getURL("desktop.json");
   const reply=await fetch(file,{cache:"no-store",redirect:"error",credentials:"omit"});
   if(reply.ok)pair=await reply.json()
  }catch{}
  const token=v=>typeof v==="string"&&/^[a-zA-Z0-9_-]{43}$/.test(v);
  if(pair?.service!=="hex-helper-captions"||!Number.isInteger(pair.port)||pair.port<1024||pair.port>65535||
     !token(pair.key)||!token(pair.proof))throw Error("DESKTOP_OFF");
  const url="http://127.0.0.1:"+pair.port+"/browser/captions";
  async function send(data){
   const controller=new AbortController();
   const timer=setTimeout(()=>controller.abort(),data.op==="hello"||data.op==="close"?5000:11000);
   try{
    const reply=await fetch(url,{
     method:"POST",cache:"no-store",redirect:"error",credentials:"omit",referrerPolicy:"no-referrer",
     headers:{"Content-Type":"application/json","Authorization":"Hex-Captions "+pair.key},
     body:JSON.stringify(data),signal:controller.signal,keepalive:data.op==="close"
    });
    if(reply.status===403)throw Error("DESKTOP_PAIR");
    const result=await reply.json();
    if(!reply.ok||result.error)throw Error(result.error||"DESKTOP_OFF");
    return result
   }finally{clearTimeout(timer)}
  }
  let hello;
  try{hello=await send({op:"hello"})}catch(e){throw Error(e.message==="DESKTOP_PAIR"?"DESKTOP_PAIR":"DESKTOP_OFF")}
  if(hello?.proof!==pair.proof||!valid(hello.info))throw Error("DESKTOP_PAIR");
  return {info:hello.info,send}
 }
 async function probe(){
  if(desktopOnly){const link=await desktop();return {info:link.info,mode:/Flatpak/.test(api.runtime.getManifest?.().name||"")?"flatpak":"desktop"}}
  try{
   const info=await api.runtime.sendNativeMessage(host,{op:"hello",id:1});
   if(!valid(info))throw Error(info?.error||"UPDATE");
   return {info,mode:"native"}
  }catch(e){
   if(!missing(e))throw e;
   const link=await desktop();
   return {info:link.info,mode:"desktop"}
  }
 }
 return {host,valid,missing,desktop,probe,desktopOnly}
})();

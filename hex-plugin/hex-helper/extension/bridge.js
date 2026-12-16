// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
if(typeof importScripts==="function")importScripts("transport.js");
const api=globalThis.browser||chrome;
const transport=globalThis.HexTransport;
api.runtime.onConnect.addListener(tab=>{
 const monitor=tab.name==="monitor";
 if((!monitor&&tab.name!=="captions")||tab.sender?.id!==api.runtime.id||!tab.sender?.tab||tab.sender.frameId!==0)return tab.disconnect();
 let active=true,native=null,ready=false,desktop=null,session="",starting=false;
 const queue=[];
 function post(packet){if(active)try{tab.postMessage(packet)}catch{stop()}}
 let closing=null,release=null;
 async function closeDesktop(){
  // If start is already on the wire, collect its session id before releasing it.
  if(starting&&!session)await pending;
  if(!session)return true;
  const id=session;session="";
  const result=await desktop.send({op:"close",session:id});
  return result.closed===true
 }
 function closeNative(port){
  return new Promise(resolve=>{
   function done(ok){
    if(release!==done)return;
    release=null;clearTimeout(timer);
    try{port.disconnect()}catch{}
    resolve(ok)
   }
   release=done;
   const timer=setTimeout(()=>done(false),4000);
   try{port.postMessage({op:"close",id:-2})}catch{done(false)}
  })
 }
 function stop(){
  if(!active)return closing;
  active=false;queue.length=0;
  closing=(native?closeNative(native):closeDesktop()).catch(()=>false);
  return closing
 }
 function fail(e){
  if(!active)return;
  const detail=e?.message||String(e);
  post({error:detail.startsWith("DESKTOP_")?"Open Hex Helper and retry the connection.":detail});
  stop();try{tab.disconnect()}catch{}
 }
 async function poll(){
  while(active&&session){
   const result=await desktop.send({op:"poll",session});
   if(!active)return;
   for(const packet of result.frames)post(packet);
   if(!result.frames.length)post({event:"heartbeat"})
  }
 }
 async function relay(data){
  if(data.op==="hello"){post({...desktop.info,id:data.id});return}
  if(data.op==="start"){
   if(starting||session)throw Error("Already started");
   starting=true;
   const result=await desktop.send({...data,session:undefined});
   if(!result.session)throw Error("No caption session");
   session=result.session;
   if(!active)return;
   for(const packet of result.frames)post(packet);
   poll().catch(fail);return
  }
  if(["pcm","pulse","cue"].includes(data.op)&&!session)throw Error("Start captions first");
  const r=await desktop.send({...data,session});
  for(const packet of r.frames)post(packet)
 }
 let pending=Promise.resolve();
 function forward(data){
  if(!active)return;
  if(native){try{native.postMessage(data.op==="start"?{...data,realtime:true}:data)}catch(e){fail(e)}}
  else pending=pending.then(()=>active&&relay(data)).catch(fail)
 }
 function connected(){
  ready=true;
  for(const data of queue.splice(0))forward(data)
 }
 async function fallback(error){
  if(!active)return;
  if(ready||!transport.missing(error))return fail(error);
  try{
   desktop=await transport.desktop();
   if(active)connected()
  }catch(e){fail(e)}
 }
 tab.onDisconnect.addListener(stop);
 tab.onMessage.addListener(data=>{
  if(!active)return;
  // A page port cannot issue an audio permit or switch a normal session to loopback.
  if(!(monitor?["start","pulse","close"]:["hello","start","pcm","cue","save","close"]).includes(data?.op))return;
  if(data.op==="start" && (data.input==="monitor")!==monitor)return fail("Invalid caption source");
  if(data.op==="close"){
   stop().then(closed=>{try{tab.postMessage({id:data.id,closed})}catch{}});
   return
  }
  if(ready)forward(data);
  else if(queue.length<5)queue.push(data);
  else fail("Connection stalled")
 });
 if(monitor||transport.desktopOnly){fallback("Native host unavailable");return}
 try{
  native=api.runtime.connectNative(transport.host);
  native.onDisconnect.addListener(()=>{
   const error=api.runtime.lastError?.message||"Native host has exited";
   native=null;
   if(release)release(false);
   if(active)fallback(error)
  });
  native.onMessage.addListener(data=>{
   if(data.id===-2&&release){release(data.closed===true);return}
   if(!active)return;
   if(!ready&&data.id===-1){
    if(transport.valid(data))connected();
    else fail(data.error||"Update Hex Helper");
    return
   }
   if(ready)post(data)
  });
  // Complete the handshake before accepting audio. Never replay a sent clip.
  native.postMessage({op:"hello",id:-1})
 }catch(e){native=null;fallback(e)}
});

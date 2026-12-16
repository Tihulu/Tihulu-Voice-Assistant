// SPDX-License-Identifier: AGPL-3.0-only
// Race the tab's stop/disconnect with startup and outstanding native requests.
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const code=fs.readFileSync(path.resolve(__dirname,"../extension/bridge.js"),"utf8");
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function event(){
 const handlers=[];
 return {addListener(f){handlers.push(f)},fire(m){for(const f of handlers)f(m)}}
}
function port(){
 return {name:"captions",sender:{id:"test",tab:{id:3},frameId:0},sent:[],closed:false,
  onMessage:event(),onDisconnect:event(),postMessage(m){this.sent.push(m)},
  disconnect(){if(!this.closed){this.closed=true;this.onDisconnect.fire()}}}
}
function connect(send=null){
 const tab=port(),native=port();
 const runtime={id:"test",onConnect:event(),connectNative:()=>native};
 const HexTransport={desktopOnly:!!send,desktop:async()=>({send}),missing:()=>true,valid:()=>true};
 vm.runInNewContext(code,{chrome:{runtime},HexTransport,setTimeout,clearTimeout});
 runtime.onConnect.fire(tab);
 return {tab,native}
}
async function nativeStop(disconnect){
 const {tab,native}=connect();
 assert.equal(native.sent[0].op,"hello");
 native.onMessage.fire({id:-1});
 tab.onMessage.fire({op:"start",id:1});
 assert.equal(native.sent[1].realtime,true);
 tab.onMessage.fire({op:"pcm",id:2});
 if(disconnect)tab.disconnect();else tab.onMessage.fire({op:"close",id:3});
 assert.equal(native.sent.at(-1).op,"close");
 assert.equal(native.closed,false);
 native.onMessage.fire({id:2,text:"late reply"});
 assert.equal(tab.sent.length,0);
 native.onMessage.fire({id:native.sent.at(-1).id,closed:true});
 await tick();
 assert.ok(native.closed);
 if(!disconnect){
  assert.ok(tab.sent[0].closed);assert.equal(tab.sent[0].id,3);
  tab.disconnect()
 }
 assert.equal(native.sent.filter(m=>m.op==="close").length,1)
}
async function desktopStart(disconnect){
 const requests=[];
 let start,release;
 const {tab}=connect(m=>{
  requests.push(m);
  if(m.op==="start")return new Promise(r=>{start=r});
  if(m.op==="close")return new Promise(r=>{release=r});
  throw Error("Unexpected request "+m.op)
 });
 tab.onMessage.fire({op:"start",id:1});
 tab.onMessage.fire({op:"pcm",id:2});
 await tick();
 if(disconnect)tab.disconnect();else tab.onMessage.fire({op:"close",id:3});
 start({session:"late-session",frames:[{id:1}]});
 await tick();
 assert.deepEqual(requests.map(m=>m.op),["start","close"]);
 assert.equal(requests[1].session,"late-session");
 assert.equal(tab.sent.length,0);
 release({closed:true});await tick();
 if(!disconnect)assert.ok(tab.sent[0].closed)
}
(async()=>{
 for(const gone of [false,true]){await nativeStop(gone);await desktopStart(gone)}
 const {tab,native}=connect();
 native.onMessage.fire({id:-1});
 tab.onMessage.fire({op:"close",id:4});native.disconnect();
 await tick();assert.equal(tab.sent[0].closed,false);
 console.log("PASS stop, native acknowledgement, disconnect, late desktop start and pending audio")
})().catch(err=>{console.error(err);process.exitCode=1});

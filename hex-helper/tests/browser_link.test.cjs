// SPDX-License-Identifier: AGPL-3.0-only
// Run with Node 20+ after building. Only the browser APIs and speech provider
// are simulated. The production scripts connect to an installed Rust engine.
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),vm=require("node:vm");
const {execFileSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),home=fs.mkdtempSync(path.join(os.tmpdir(),"hex test-"));
const bin=path.join(home,".local/bin/hex-helper");
const env={...process.env,HOME:home,XDG_CONFIG_HOME:path.join(home,".config"),XDG_DATA_HOME:path.join(home,".local/share"),
 XDG_RUNTIME_DIR:path.join(home,"run"),HEX_HELPER_NO_LAUNCH:"1",PATH:home+":"+process.env.PATH,
 HEX_HELPER_BINARY:process.env.HEX_TEST_BIN||path.join(root,"target/debug/hex-helper")};
delete env.HEX_HELPER_NO_HOSTS; delete env.HEX_HELPER_DISABLE_DESKTOP_LINK;
delete env.BRAVE_CONFIG_HOME;delete env.CHROME_CONFIG_HOME;
const run=(exe,...args)=>execFileSync(exe,args,{cwd:root,env,encoding:"utf8",timeout:20000});
const action=(...args)=>JSON.parse(run(bin,...args));
const dir=path.join(env.XDG_DATA_HOME,"jarvis/hex-helper/browser");
const read=file=>JSON.parse(fs.readFileSync(file,"utf8"));
const event=()=>{const entries=[];return {addListener(f){entries.push(f)},fire(d){entries.forEach(f=>f(d))}}};
const id="bccidkieaiejhikfjhdgonejgnbldjbp",origin="chrome-extension://"+id;
const err="Specified native messaging host not found.";
const runtime={id,onConnect:event(),getURL:p=>origin+"/"+p,
 async sendNativeMessage(){throw Error(err)},
 connectNative(){
  const port={onDisconnect:event(),onMessage:event(),disconnect(){},postMessage(){}};
  queueMicrotask(()=>{runtime.lastError={message:err};port.onDisconnect.fire();runtime.lastError=null});
  return port
 }};
const direct=async(url,params)=>{
 if(url===origin+"/desktop.json")return new Response(fs.readFileSync(path.join(dir,"brave/desktop.json")));
 assert.match(url,/^http:\/\/127\.0\.0\.1:\d+\/browser\/captions$/);
 return fetch(url,{...params,headers:{...params.headers,Origin:origin}})
};
const js=vm.createContext({chrome:{runtime},fetch:direct,AbortController,clearTimeout,setTimeout});
const script=file=>vm.runInContext(fs.readFileSync(path.join(dir,"brave",file),"utf8"),js,{filename:file});
const timeout=ms=>new Promise(r=>setTimeout(r,ms));
function channel(rt=runtime){
 const onMessage=event(),onDisconnect=event(),messages=[];
 const port={name:"captions",sender:{id,tab:{id:123},frameId:0},onMessage,onDisconnect,postMessage(m){messages.push(m)},disconnect(){onDisconnect.fire()}};
 rt.onConnect.fire(port);
 return {
  send(data){onMessage.fire(data)},close:()=>port.disconnect(),
  async read(id,event){
   for(let i=0;i<220;i++){
    const bad=messages.find(m=>m.error);assert.ok(!bad,bad?.error);
    const pos=messages.findIndex(m=>m.id===id&&m.event===event);
    if(pos>=0)return messages.splice(pos,1)[0];
    await timeout(40)
   }
   throw Error("No response to message "+id)
  }
 }
}
async function main(){
 const pkg=path.join(home,".var/app/com.brave.Browser");
 const actualProfile=path.join(pkg,"config/BraveSoftware/Brave-Browser/Default");
 fs.mkdirSync(actualProfile,{recursive:true});
 const custom=path.join(home,"Brave user data","Profile 3");
 fs.mkdirSync(custom,{recursive:true});fs.writeFileSync(path.join(custom,"Preferences"),"{}");
 fs.writeFileSync(path.join(home,"hex"),'#!/bin/sh\necho "This is an example of a sentence spoken by a person in the English language."\n',{mode:0o700});
 run("bash",path.join(root,"install.sh"));
 const standard=path.join(env.XDG_CONFIG_HOME,"BraveSoftware/Brave-Browser/NativeMessagingHosts/io.github.tihulu.hex_helper.json");
 fs.unlinkSync(standard);
 assert.ok(action("browser-check").missingOrDifferent.length);
 const checks=action("browser-repair","--profile-path",custom);
 assert.equal(checks.flatpakData,true);assert.ok(checks.desktopLinkReady&&checks.idMatches&&checks.nativeLauncher);
 assert.equal(read(standard).allowed_origins[0],origin+"/");
 assert.deepEqual(read(path.join(custom,"../NativeMessagingHosts/io.github.tihulu.hex_helper.json")),read(standard));
 const pair=read(path.join(dir,"brave/desktop.json")),engine=read(path.join(env.XDG_RUNTIME_DIR,"hex-helper-run/engine.json"));
 assert.notEqual(engine.token,pair.key);
 for(const secret of [pair.key,pair.proof,engine.token])assert.ok(!JSON.stringify(checks).includes(secret));
 const call=async(route,src,auth,request)=>{
  const reply=await fetch("http://127.0.0.1:"+pair.port+route,{
   method:"POST",headers:{"Content-Type":"application/json",Origin:src,Authorization:auth},body:JSON.stringify(request)});
  await reply.text();return reply.status
 };
 const auth="Hex-Captions "+pair.key;
 for(const [src,token] of [["https://example.com",auth],[origin,"Bearer "+engine.token],[origin,"Hex-Captions invalid"],["chrome-extension://wrong",auth]]){
  assert.equal(await call("/browser/captions",src,token,{op:"hello"}),403)
 }
 assert.equal(await call("/api/list",origin,auth,{}),403);
 assert.equal(await call("/browser/captions",origin,auth,{op:"list"}),400);
 assert.equal(await call("/browser/captions",origin,auth,{op:"shutdown"}),400);
 assert.equal(await call("/browser/captions",origin,auth,{op:"pcm",session:"unknown"}),400);
 const ff=read(path.join(dir,"firefox/desktop.json"));
 assert.equal(await call("/browser/captions","moz-extension://11111111-2222-3333-4444-555555555555","Hex-Captions "+ff.key,{op:"hello"}),200);
 script("transport.js");script("bridge.js");
 const probe=await js.HexTransport.probe();
 assert.equal(probe.mode,"desktop");assert.equal(probe.info.hex,true);
 const tab=channel();
 tab.send({op:"start",id:2,speech:"hex",sourceLanguage:"auto",targets:["en","tr"]});
 assert.match((await tab.read(2)).backend,/Hex CLI/);
 tab.send({op:"pcm",id:3,data:Buffer.alloc(96000,1).toString("base64")});
 const text=await tab.read(3);
 assert.equal(text.language,"en");assert.ok(text.text.includes("English"));
 const done=await tab.read(3,"translation");assert.ok(done.done&&done.missing.includes("tr"));
 tab.close();
 const saved=channel();saved.send({op:"save",id:4,title:"Test",cues:[{start:0,end:2000,text:text.text}]});
 assert.equal((await saved.read(4)).saved,1);saved.close();
 assert.equal(action("list").length,1);
 runtime.sendNativeMessage=async()=>probe.info;
 assert.equal((await js.HexTransport.probe()).mode,"native");
 runtime.sendNativeMessage=async()=>{throw Error("Access to the specified native messaging host is forbidden.")};
 await assert.rejects(js.HexTransport.probe(),/forbidden/);
 // Flatpak has no native messaging host. It must not try to open one.
 const flat=path.join(pkg,"data/hex-helper/brave");
 const report=action("browser-check","--profile-path",actualProfile);
 assert.equal(report.flatpakBrave,flat);assert.ok(report.flatpakLinkReady);
 assert.equal(action("browsers").flatpakBrave,flat);
 const manifest=read(path.join(flat,"manifest.json"));
 assert.ok(!manifest.permissions.includes("nativeMessaging"));
 assert.deepEqual(manifest.host_permissions,["http://127.0.0.1/*"]);
 assert.equal(manifest.key,read(path.join(dir,"brave/manifest.json")).key);
 const flatPair=read(path.join(flat,"desktop.json"));
 assert.notEqual(pair.key,flatPair.key);assert.notEqual(engine.token,flatPair.key);
 const ffRuntime={id,onConnect:event(),getURL:p=>origin+"/"+p,getManifest:()=>manifest};
 const localFetch=async(url,params)=>url===origin+"/desktop.json"?new Response(fs.readFileSync(path.join(flat,"desktop.json"))):direct(url,params);
 const frame=vm.createContext({chrome:{runtime:ffRuntime},fetch:localFetch,AbortController,setTimeout,clearTimeout});
 for(const name of ["transport.js","bridge.js"])vm.runInContext(fs.readFileSync(path.join(flat,name),"utf8"),frame);
 assert.equal((await frame.HexTransport.probe()).mode,"flatpak");
 const stream=channel(ffRuntime);
 stream.send({op:"start",id:1,speech:"hex",sourceLanguage:"en",targets:[]});
 assert.ok((await stream.read(1)).backend.includes("Hex"));
 stream.send({op:"pcm",id:2,data:Buffer.alloc(96000,1).toString("base64")});
 assert.equal((await stream.read(2)).language,"en");stream.close();
 console.log("PASS Flatpak path, independent link, no nativeMessaging, speech and stop");
 // Exercise the same Flatpak desktop transport with only a multilingual
 // ggml speech model, no Media Center translation package and no Jan server.
 const rt=path.join(env.XDG_DATA_HOME,"tihulu-tv-center");
 const cli=path.join(rt,"whisper-runtime/build/bin/whisper-cli");
 fs.mkdirSync(path.dirname(cli),{recursive:true});
 fs.writeFileSync(path.join(rt,"ggml-small.bin"),Buffer.concat([Buffer.from("lmgg"),Buffer.alloc(1048576)]));
 fs.writeFileSync(cli,'#!/usr/bin/env python3\nimport pathlib,sys\na=sys.argv\ntr="--translate" in a\nassert "-ng" in a and a[a.index("-l")+1]==("tr" if tr else "auto")\nprint("auto-detected language: tr",file=sys.stderr)\npathlib.Path(a[a.index("-of")+1]+".txt").write_text("Good morning" if tr else "Günaydın")\n',{mode:0o700});
 const features=(await frame.HexTransport.probe()).info.translation;
 assert.ok(features.whisperEnglish&&!features.worker);
 const captions=channel(ffRuntime);
 captions.send({op:"start",id:10,speech:"smart",sourceLanguage:"auto",targets:["en","de"],translator:"offline"});
 assert.match((await captions.read(10)).backend,/ggml-small.bin · CPU/);
 captions.send({op:"pcm",id:11,data:Buffer.alloc(96000,1).toString("base64")});
 const raw=await captions.read(11);
 assert.equal(raw.language,"tr");assert.equal(raw.text,"Günaydın");
 const en=await captions.read(11,"translation");
 assert.equal(en.engine,"whisper");assert.equal(en.target,"en");assert.equal(en.text,"Good morning");
 const status=await captions.read(11,"translation");
 assert.ok(status.done&&status.missing.join(",")==="de"&&status.issues.de==="need_target_model");
 captions.close();
 console.log("PASS Flatpak automatic Turkish, Whisper English, separate missing DE diagnosis");
 const wrapper=path.join(env.XDG_DATA_HOME,"jarvis/hex-helper/native-host");
 fs.unlinkSync(wrapper);fs.writeFileSync(standard,'{"description":"not ours"}');
 run(bin,"browser-repair","--no-start");
 assert.ok(fs.statSync(wrapper).mode&0o100);
 assert.equal(read(standard).description,"not ours");
 console.log("PASS missing native host, profile repair, protected local channel, captions, translation event, save, permissions")
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{
 try{run(bin,"shutdown")}catch{}
 await timeout(420);fs.rmSync(home,{recursive:true,force:true})
});

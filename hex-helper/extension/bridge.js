// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const api=globalThis.browser||chrome;
api.runtime.onConnect.addListener(tab=>{
 if(tab.name!=="captions"||tab.sender?.id!==api.runtime.id||!tab.sender?.tab||tab.sender.frameId!==0)return tab.disconnect();
 const host=api.runtime.connectNative("io.github.tihulu.hex_helper");
 let active=true;
 tab.onMessage.addListener(data=>{
  if(active&&["hello","start","pcm","save","close"].includes(data.op))host.postMessage(data)
 });
 host.onMessage.addListener(data=>{if(active)tab.postMessage(data)});
 host.onDisconnect.addListener(()=>{
  const error=api.runtime.lastError?.message;
  if(active){tab.postMessage({error:error||"Local host disconnected."});tab.disconnect()}
  active=false
 });
 tab.onDisconnect.addListener(()=>{active=false;host.disconnect()})
});

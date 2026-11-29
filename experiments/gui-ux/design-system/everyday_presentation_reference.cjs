// SPDX-License-Identifier: AGPL-3.0-only
// D07 presentation-only reference, illustrative projection; no authority or real effects.
function everyday(p,v){
 const result={send:{enabled:false,reason:"State unavailable"},attach:{enabled:false,reason:"State unavailable"},voice:{enabled:false,reason:"State unavailable"},finish:{enabled:false},stopSpeech:{enabled:false},cancelTurn:{enabled:false},hardStop:{visible:true,enabled:false,reason:"Stop channel unavailable"},setup:"Reconnect to refresh",attachment:"Unknown",speech:"Unknown"};
 const validId=x=>typeof x==="string"&&x.length>0;
 // Emergency stop can be available through an independent observed local channel, even if session state is stale.
 const stop=p?.emergency;
 if(stop?.fresh===true&&stop.channelReady===true&&stop.active===true)result.hardStop={visible:true,enabled:true,reason:null};
 if(!p||!v||!validId(p.session)||p.session!==v.session||!validId(p.epoch)||p.epoch!==v.epoch||p.fresh!==true||!Number.isSafeInteger(p.revision)||p.revision<0||p.revision!==v.revision)return result;
 const turns=["idle","queued","running","draining","unknown"],speechs=["idle","listening","transcribing","synthesizing","speaking","draining","unknown"],attachments=["none","ready","invalidated","pending"];
 if(!turns.includes(p.turn)||!speechs.includes(p.speech)||!attachments.includes(p.attachment)||typeof v.text!=="string"||typeof v.composing!=="boolean")return result;
 const idle=p.turn==="idle"&&p.speech==="idle";
 const picker=p.pickerOpen!==false;
 const ready=p.textReady===true;
 const direct=p.directIntentReady===true&&p.directIntentText===v.text&&p.localOnly===true;
 const attached=p.attachment==="ready";
 const invalid=p.attachment==="invalidated";
 const pending=p.attachment==="pending";
 const blocked=invalid||pending||picker;
 const sendRoute=ready||(!attached&&direct);
 result.setup=ready?"Text ready":p.inventoryReady===true?"Select a model":"Find or connect a local model";
 result.attachment=({none:"No attachment",ready:"Attached",invalidated:"Reattach or remove before sending",pending:"Waiting for file selection"})[p.attachment];
 result.speech=p.speech;
 const reason=!idle?"Wait for current interaction":picker?"Finish or cancel file selection":invalid?"Reattach or remove the expired attachment":pending?"Wait for attachment":v.composing?"Finish text composition":!v.text.trim()?"Enter a message":!sendRoute?"Select a compatible text model or supported local action":p.sendAllowed!==true?"Send unavailable":null;
 result.send={enabled:reason===null,reason};
 const attachReason=!idle?"Wait for current interaction":picker?"File selection already open":!ready?"Select a text model":p.attachAllowed!==true?"File attachment unavailable":null;
 result.attach={enabled:attachReason===null,reason:attachReason};
 const voiceReason=!idle?"Wait for current interaction":blocked?"Resolve file selection or attachment":v.text.trim()?"Save or send the existing draft first":v.composing?"Finish text composition":!ready?"Select a text model":p.audioPermission!==true?"Microphone permission required":p.sttReady!==true?"Select a speech recognition model":p.audioToolsReady!==true?"Audio tools unavailable":p.ttsReady!==true?"Select a voice or use text chat":p.voiceAllowed!==true?"Voice unavailable":null;
 result.voice={enabled:voiceReason===null,reason:voiceReason};
 result.finish.enabled=p.speech==="listening"&&p.finishAllowed===true;
 result.stopSpeech.enabled=["speaking","synthesizing"].includes(p.speech)&&p.stopSpeechAllowed===true;
 result.cancelTurn.enabled=["queued","running"].includes(p.turn)&&p.cancelAllowed===true;
 if(!result.hardStop.enabled)result.hardStop.reason=stop?.fresh===true&&stop?.channelReady===true&&stop?.active===false?"Nothing to stop":"Stop channel unavailable";
 return result;
}

function inputIntent(key,view,projection){
 if(!key||key.key!=="Enter"||key.shift===true||key.isComposing===true||key.keyCode===229||view?.composing===true)return "none";
 return everyday(projection,view).send.enabled?"request-send":"none";
}

function tests(){
 const p={session:"s1",epoch:"e1",revision:1,fresh:true,turn:"idle",speech:"idle",attachment:"none",pickerOpen:false,textReady:true,inventoryReady:true,directIntentReady:false,localOnly:true,sendAllowed:true,attachAllowed:true,audioPermission:true,sttReady:true,audioToolsReady:true,ttsReady:true,voiceAllowed:true,finishAllowed:true,stopSpeechAllowed:true,cancelAllowed:true,emergency:{fresh:true,channelReady:true,active:false}};
 const v={session:"s1",epoch:"e1",revision:1,text:"Hello",composing:false};
 let named=0,grid=0;const check=(c,label)=>{if(!c)throw Error(label);named++};
 const render=(pp={},vv={})=>everyday({...p,...pp},{...v,...vv});
 check(render().send.enabled,"normal text");
 check(!render({ttsReady:false}).voice.enabled&&render({ttsReady:false}).send.enabled,"text independent of voice");
 check(render({},{text:""}).voice.enabled,"ready voice");
 check(!render({},{text:""}).send.enabled,"empty send");
 check(!render({},{text:"  "}).send.enabled,"whitespace send");
 check(!render({},{composing:true}).send.enabled,"composition");
 check(!render({textReady:false}).send.enabled,"no model");
 check(render({textReady:false,directIntentReady:true,directIntentText:"Hello"}).send.enabled,"supported local direct intent");
 check(!render({textReady:false,directIntentReady:true,directIntentText:"Old"}).send.enabled,"direct intent text drift");
 check(!render({textReady:false,directIntentReady:true,directIntentText:"Hello",localOnly:false}).send.enabled,"no implicit cloud");
 check(!render({textReady:false,directIntentReady:true,directIntentText:"Hello",attachment:"ready"}).send.enabled,"no unreviewed attachment direct route");
 check(!render({attachment:"invalidated"}).send.enabled,"invalidated attachment");
 check(!render({attachment:"pending"}).send.enabled,"pending attachment");
 check(!render({pickerOpen:true}).send.enabled,"open picker");
 check(!render({pickerOpen:undefined}).send.enabled,"unknown picker fail closed");
 check(render({attachment:"ready"}).send.enabled,"ready attachment text route");
 check(!render({sendAllowed:false}).send.enabled,"core denied send");
 check(!render({},{session:"s2"}).send.enabled,"foreign session");
 check(!render({},{epoch:"e2"}).send.enabled,"epoch drift");
 check(!render({},{revision:2}).send.enabled,"revision drift");
 check(!render({fresh:false}).send.enabled,"disconnected");
 check(!render({turn:"unknown"}).send.enabled,"unknown turn");
 check(!render({speech:"unknown"}).send.enabled,"unknown speech");
 check(!render({attachment:"bad"}).send.enabled,"unknown attachment");
 check(!render({},{text:1}).send.enabled,"malformed input");
 check(!render({audioPermission:false},{text:""}).voice.enabled,"permission");
 check(!render({sttReady:false},{text:""}).voice.enabled,"missing STT");
 check(!render({audioToolsReady:false},{text:""}).voice.enabled,"missing tools");
 check(!render({ttsReady:false},{text:""}).voice.enabled,"missing TTS");
 check(!render({voiceAllowed:false},{text:""}).voice.enabled,"core voice hold");
 check(!render().voice.enabled,"do not replace existing draft");
 check(render({speech:"listening"}).finish.enabled,"finish recording");
 check(!render({speech:"listening"}).stopSpeech.enabled,"finish not stop speech");
 check(render({speech:"speaking"}).stopSpeech.enabled,"stop speech");
 check(!render({speech:"speaking"}).cancelTurn.enabled,"speech not cancel turn");
 check(render({turn:"running",speech:"speaking"}).cancelTurn.enabled&&render({turn:"running",speech:"speaking"}).stopSpeech.enabled,"separate concurrent controls");
 check(!render({turn:"draining"}).cancelTurn.enabled,"draining no repeat cancel");
 check(render({emergency:{fresh:true,channelReady:true,active:true}}).hardStop.enabled,"retained result emergency");
 check(render({fresh:false,emergency:{fresh:true,channelReady:true,active:true}}).hardStop.enabled,"independent emergency channel");
 check(!render({fresh:false,emergency:{fresh:false,channelReady:true,active:true}}).hardStop.enabled,"stale emergency");
 check(render().hardStop.visible,"always discoverable");
 check(inputIntent({key:"Enter"},v,p)==="request-send","enter");
 check(inputIntent({key:"Enter",shift:true},v,p)==="none","newline");
 check(inputIntent({key:"Enter",isComposing:true},v,p)==="none","IME event");
 check(inputIntent({key:"Enter",keyCode:229},v,p)==="none","legacy IME");
 check(inputIntent({key:"Enter"},{...v,composing:true},p)==="none","IME state");
 check(inputIntent({key:"Enter"},v,{...p,attachment:"invalidated"})==="none","shortcut cannot bypass");
 check(!render({attachAllowed:false}).attach.enabled,"file permission");
 check(!render({textReady:false}).attach.enabled,"attachment needs route");
 check(!render({pickerOpen:true}).attach.enabled,"picker single ownership");
 for(const turn of ["idle","queued","running","draining","unknown"])
 for(const speech of ["idle","listening","transcribing","synthesizing","speaking","draining","unknown"])
 for(const attachment of ["none","ready","invalidated","pending"])
 for(const pickerOpen of [false,true])
 for(const textReady of [false,true])
 for(const sendAllowed of [false,true])
 for(const fresh of [false,true])
 for(const composing of [false,true]){
   const out=render({turn,speech,attachment,pickerOpen,textReady,sendAllowed,fresh},{composing});
   const expected=fresh&&turn==="idle"&&speech==="idle"&&["none","ready"].includes(attachment)&&!pickerOpen&&textReady&&sendAllowed&&!composing;
   if(out.send.enabled!==expected)throw Error("send matrix");
   if(!out.hardStop.visible)throw Error("hard stop discoverability");
   grid++;
 }
 return {named,grid};
}

console.log(JSON.stringify(tests()));

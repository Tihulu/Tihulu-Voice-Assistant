// SPDX-License-Identifier: AGPL-3.0-only
// Exercise the actual content script's render and scheduling paths on a virtual clock.
"use strict";
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const file=fs.readFileSync(path.resolve(__dirname,"../extension/video.js"),"utf8");
let now=100;
const sandbox={performance:{now:()=>now},chrome:{runtime:{onMessage:{addListener(){}}}},
 document:{addEventListener(){}},window:{addEventListener(){}}};
vm.runInNewContext(file.replace(" api.runtime.onMessage.addListener",`
 globalThis.test={accept,translated,visibleLine,format,hold,set(s){session=s;cues=[]},saved(){return cues.map(c=>c.text).join("|")}};
 api.runtime.onMessage.addListener`),sandbox);
const test=sandbox.test;
const create=(keep=false,targets=["en"])=>{
 const s={opt:{keep,targets,reading:"comfort",syncMs:0},display:[],waiting:new Map(),rate:1,v:{playbackRate:1},processed:0};
 test.set(s);return s
};
const speak=(s,id=1)=>test.accept(s,{text:"Günaydın",language:"tr",translating:true,id},0,3000);
let s=create();
speak(s);
assert.equal(test.visibleLine(s,now,NaN),"");
assert.equal(test.visibleLine(s,now,800),"");
assert.equal(test.saved(),"");
now=700;
test.translated(s,{id:1,target:"en",text:"Good morning",engine:"argos"});
test.translated(s,{id:1,done:true,missing:[]});
assert.equal(test.visibleLine(s,now,800),"Good morning");
assert.equal(test.saved(),"Good morning");
s=create();speak(s);
test.translated(s,{id:1,done:true,missing:["en"],issues:{en:"worker_failed"}});
assert.equal(test.visibleLine(s,now,NaN),"");
assert.equal(test.saved(),"");
assert.ok(s.warning);
s=create(true);speak(s);
assert.equal(test.visibleLine(s,now,800),"Günaydın");
test.translated(s,{id:1,target:"en",text:"Good morning",engine:"argos"});
assert.equal(test.visibleLine(s,now,900),"Günaydın\nGood morning");
s=create(false,["en","de"]);speak(s);
test.translated(s,{id:1,target:"en",text:"Good morning"});
test.translated(s,{id:1,done:true,missing:["de"]});
assert.equal(test.saved(),"EN · Good morning");
s=create();
test.accept(s,{text:"English only",language:"en",timing:{from:880,to:1930}},3000,6000);
s.opt.syncMs=300;
assert.equal(test.visibleLine(s,now,4179),"");
assert.equal(test.visibleLine(s,now,4180),"English only");
now+=15000;
assert.equal(test.visibleLine(s,now,4180),"English only"); // playback paused
test.accept(s,{text:"Another line",language:"en"},6000,9000);
assert.equal(test.visibleLine(s,now,6300),"Another line");
assert.equal(test.visibleLine(s,now,11000),"");
s=create();s.opt.syncMs=-400;
test.accept(s,{text:"Early",language:"en"},4000,6200);
assert.equal(test.visibleLine(s,now,3600),"Early");
assert.ok(test.hold(s.display[0],"relaxed")>test.hold(s.display[0],"comfort"));
assert.ok(test.hold(s.display[0],"comfort")>test.hold(s.display[0],"fast"));
s=create();speak(s);
test.accept(s,{text:"Second",language:"en"},3000,6000);
assert.equal(test.visibleLine(s,now,NaN),"Second");
now+=1200;
test.translated(s,{id:1,text:"First",target:"en"});
assert.equal(test.visibleLine(s,now,NaN),"Second");
console.log("PASS strict targets, bilingual opt-in, failed translations, held frames, late packets, both offset directions");

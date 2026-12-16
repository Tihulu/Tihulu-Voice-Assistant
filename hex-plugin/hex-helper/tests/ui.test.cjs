// SPDX-License-Identifier: AGPL-3.0-only
// Unit-test the presentation logic with an in-memory view double and fake data.
// No browser, microphone, disk access to user notes or external client.
const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=name=>fs.readFileSync(path.join(__dirname,"..","ui",name),"utf8");
class View {
  constructor(tag="",name=""){
    this.nodeName=tag;this.id=name;this.value="";this.textContent="";this.title="";
    this.style={};this.dataset={};this.hidden=false;this.checked=false;this.children=[];this.options=[];
    this.classList={remove(){},add(){},toggle(){}};
  }
  querySelector(){return new View()}
  addEventListener(){}
  getContext(){}
  append(...items){for(const x of items){if(typeof x==="object")x.parentElement=this;this.children.push(x)}}
  click(){return this.onclick?.()}
  replaceChildren(...items){this.children=items;if(this.nodeName==="select")this.options=items}
  add(item){this.options.push(item)}
  get childElementCount(){return this.children.length}
  setAttribute(key,value){this[key]=value}
  showModal(){this.open=true}
  close(){this.open=false}
  focus(){}
  scrollIntoView(){}
}
const fields={};
for(const [,tag,attrs,id] of source("index.html").matchAll(/<(\w+)([^>]*? id="([\w-]+)"[^>]*)>/g)){
  let node=fields[id]=new View(tag,id);
  node.hidden=attrs.includes(" hidden");
}
let current={state:"idle"},entries=[],requests=[],share=false,writes=[],sent=[];
const session={id:"aa",title:"Laboratuvar",path:"/test/Lab.txt",created:900,source:"mic",
               duration:2000,backend:"Hex"};
const settings={folder:"/test",title:"",mode:"auto",device:"",ui:"en",model:"m",
                language:"",port:1337,stt:"",fmt:"txt",timestamps:true};
const handlers={
 connections:()=>({accounts:{profiles:[],pending:[],cli:[],tools:{},errors:{}},runtime:{running:false,installed:{}}}),
 prepare:args=>({...args,count:1,calls:1}),
 compose:()=>({ticket:"temp"}),
 production:()=>({state:"ready",draft:{title:"Örnek",summary:"Yazı",lang:"tr",actions:["Test"],sources:["Deneme"],
    sections:[{title:"Başlık",body:"İçerik",points:["Fikir"],notes:"Not",refs:[1]}]}}),
 "publish-file":()=>({path:"/test/report.docx"}),
 setup:()=>({settings,audio:{cli:true,api:true,devices:[{id:"d",name:"Mic"}]}}),
 status:()=>current,preferences:a=>a.settings, list:()=>current.id?[session]:[],
 start:()=>current={...current,id:"aa",state:"recording",elapsed:1000,partial:true,draft:"Draft"},
 read:args=>({session:{...session,shared:share},rows:entries.filter(e=>e.seq>args.after)}),
 mark:a=>{entries.push({seq:2,kind:"mark",text:a.label,start:1200});return current},
 stop:()=>current={...current,state:"done",draft:""},
 pause:()=>current={...current,state:"paused"}, resume:()=>current={...current,state:"recording"},
 live:a=>({text:"Live output",after:a.after+1,start:1000}),
 excerpt:a=>({text:"A recent line",path:a.save?"/test/Last.txt":undefined}),
 search:a=>({items:[{...session,seq:1,start:1000,offset:0,text:"İstanbul denemesi"}]}),
 answer:a=>({text:"İstanbul [1]"}),
 share:a=>{share=a.enabled;return {}},assist:()=>({text:"Done"}),export:()=>({path:"/test/copy.txt"})
};
const pip={closed:false,document:{documentElement:{},head:new View(),body:new View(),createElement:t=>new View(t)},
           close(){this.closed=true},addEventListener(){}};
const context=vm.createContext({
 AbortController,location:{hash:"#fake",origin:"http://127.0.0.1:1234"},
 navigator:{clipboard:{writeText:async text=>writes.push(text)}},
 document:{getElementById:key=>fields[key],body:new View(),documentElement:{},createElement:t=>new View(t),
           querySelectorAll:()=>[],addEventListener(){}},
 sessionStorage:{setItem(){}},window:{documentPictureInPicture:{requestWindow:async()=>pip},addEventListener(){},history:{replaceState(){}}},
 setTimeout(fn,delay){if(delay===75||delay===650)queueMicrotask(fn)},clearTimeout(){},setInterval(){},confirm(){return true},Option:View,
 fetch:async (url,opt)=>{
    if(url.endsWith("/window"))return {ok:false};
    const op=url.slice(5);
    requests.push(op);
    sent.push([op,JSON.parse(opt.body)]);
    const payload=handlers[op](JSON.parse(opt.body));
    return {ok:true,json:async()=>payload}
 }
});
const evaluate=s=>vm.runInContext(s,context);
(async()=>{
 evaluate(source("create.js"));
 evaluate(source("../extension/appearance.js"));
 evaluate(source("studio.js"));
 evaluate(source("market.js"));
 await evaluate(source("app.js").replace(/init\(\)\.catch.*$/m,"init()"));
 assert.equal(fields.stage.textContent,"New session");
 assert(!requests.includes("start"));
 await fields.lang.onclick();
 assert.equal(fields.stage.textContent,"Yeni oturum");
 fields.title.value="Laboratuvar";
 await fields.record.onclick();
 assert.equal(fields.draft.textContent,"Draft");
 assert.equal(fields.pause.hidden,false);
 await fields.captions.onclick();
 assert.equal(evaluate("floating.draft.textContent").trim(),"Draft");
 assert.equal(evaluate("hasCaptions()"),true);
 evaluate("floating.larger.click()");
 assert.equal(evaluate("captionStyle.size"),20);
 assert.equal(evaluate("floating.sheet.style.fontSize"),"20pt");
 await evaluate("saveQueue");
 assert.equal(sent.filter(([op])=>op==="preferences").at(-1)[1].settings.captionStyle.size,20);
 assert(!requests.includes("live"));
 fields.liveTask.value="translate";
 fields.liveLang.value="tr";
 await fields.liveToggle.onclick();
 assert(evaluate("assistantJob.active"));
 entries.push({seq:1,start:1000,kind:"speech",text:"İstanbul denemesi"});
 await evaluate("poll()");
 assert.equal(fields.rows.childElementCount,1);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(evaluate("assistantJob.latest"),"Live output");
 assert.equal(evaluate("floating.translated.textContent"),"Live output");
 assert.equal(requests.filter(op=>op==="live").length,1);
 assert.deepEqual(writes,[]);
 evaluate('studioKeys({altKey:true,code:"KeyS",target:{tagName:"INPUT"}})');
 assert(!requests.includes("stop"));
 evaluate('studioKeys({altKey:true,code:"KeyR",preventDefault(){}})');
 await new Promise(resolve=>setImmediate(resolve));
 assert(fields.modal.open);
 assert.equal(fields.content.children.find(n=>n.nodeName==="pre").textContent,"A recent line");
 assert.deepEqual(writes,[]);
 await fields.content.children.find(n=>n.textContent==="Metni kaydet").click();
 assert(!fields.modal.open);
 assert.equal(sent.filter(([name])=>name==="excerpt").at(-1)[1].save,true);
 assert.deepEqual(writes,[]);
 await fields.liveToggle.onclick();
 assert(!evaluate("assistantJob.active"));
 await fields.liveToggle.onclick();
 assert(evaluate("assistantJob.active"));
 await evaluate('openSession("bb")');
 assert.equal(evaluate("assistantJob"),null);
 assert.equal(evaluate("floating.translated.textContent"),"");
 await evaluate('openSession("aa")');
 await evaluate('poll()');
 assert.equal(requests.filter(op=>op==="live").length,1);
 await fields.captions.onclick();
 assert(!evaluate("hasCaptions()"));
 await fields.bookmark.onclick();
 assert.equal(fields.rows.childElementCount,2);
 await fields.pause.onclick();
 assert.equal(fields.state.textContent,"Duraklatıldı");
 await fields.pause.onclick();
 assert.equal(fields.state.textContent,"Kaydediliyor");
 await fields.record.onclick();
 assert.equal(fields.state.textContent,"Kaydedildi");
 fields.search.value="istanbul";fields.search.oninput();
 assert.equal(fields.rows.childElementCount,1);
 await fields.export.onclick();
 assert(fields.modal.open);
 await fields.content.children.at(-1).onclick();
 assert(requests.includes("export"));
 await fields.aiTab.onclick();await fields.run.onclick();
 assert.equal(fields.result.textContent,"Done");
 assert.equal(share,false);
 fields.share.checked=true;await fields.share.onchange();
 assert(share);
 await fields.new.onclick();
 assert.equal(fields.rows.childElementCount,0);
 assert.equal(fields.title.value,"");
 assert.equal(evaluate("assistantJob"),null);
 assert.equal(fields.assistStrip.hidden,true);
 await fields.shortcuts.onclick();
 assert(fields.modal.open);
 await fields.close.onclick();
 await fields.memory.onclick();
 assert(fields.modal.open);
 assert(!requests.includes("search"));
 const area=fields.content.children;
 area[0].children[0].value="İstanbul";
 await area.find(n=>n.textContent==="Geçmişte ara").click();
 const results=area.at(-1);
 const ask=results.children.find(n=>n.textContent==="Seçilen metinleri sor");
 await ask.click();
 assert(!requests.includes("answer"));
 results.children.find(n=>n.className==="sourceCard").children[0].children[0].checked=true;
 await ask.click();
 assert.deepEqual(sent.filter(([name])=>name==="answer").at(-1)[1].refs,[{id:"aa",seq:1,offset:0}]);
 assert(!requests.includes("index"));
 assert.deepEqual(writes,[]);
 await fields.close.onclick();
 await evaluate('openSession("aa")');
 assert.equal(fields.copy.disabled,false);
 await fields.copy.onclick();
 assert.equal(writes.length,1);
 assert(writes[0].includes("İstanbul denemesi"));
 await fields.make.onclick();
 assert(fields.creator.open);
 assert(fields.docSource.value.includes("İstanbul"));
 await fields.appendNote.onclick();
 assert(fields.modal.open);
 await fields.content.children.at(-1).children[0].click();
 assert(!fields.modal.open);
 assert(fields.docSource.value.split("İstanbul").length>2);
 assert(!requests.includes("catalog")&&!requests.includes("compose"));
 fields.makeSize.value="4";fields.makeMode.value="general";
 fields.makeProvider.value="openai";await fields.makeProvider.onchange();
 fields.makeKey.value="secret";fields.makeModel.value="model";
 context.confirm=()=>false;
 await fields.createDoc.onclick();
 assert(!requests.includes("compose"));
 context.confirm=()=>true;
 fields.makeProvider.value="offline";await fields.makeProvider.onchange();
 assert.equal(fields.makeKey.value,"");
 await fields.createDoc.onclick();
 assert.equal(evaluate("maker.tab"),"brief");
 assert.equal(evaluate("maker.draft.title"),"Örnek");
 assert.equal(sent.filter(([name])=>name==="compose").at(-1)[1].allowCloud,false);
 await fields.reportTab.onclick();
 assert.equal(evaluate("maker.tab"),"report");
 await fields.editTab.onclick();
 assert.equal(evaluate("maker.tab"),"edit");
 await fields.slidesTab.onclick();
 assert.equal(evaluate("chapters(maker.draft).length"),3);
 assert.equal(fields.draftView.children[0].className,"deckViewer");
 await fields.saveTab.onclick();
 const exportBox=fields.draftView.children[0];
 await exportBox.children.find(n=>n.textContent==="Dosyayı kaydet").click();
 assert(requests.includes("publish-file"));
 assert(!JSON.stringify(sent).includes("secret"));
 assert.equal(writes.length,1);
 await fields.closeMaker.onclick();
 await fields.openAI.onclick();
 assert.equal(fields.makeProvider.value,"chatgpt");
 await fields.apiSwitch.onclick();
 assert.equal(fields.makeProvider.value,"openai");
 assert(!requests.includes("link"));
 for(const [id,kind] of [["actionSlides","slides"],["actionReport","report"],["actionWeb","web"]]){
  await fields[id].onclick();
  assert.equal(evaluate("maker.intent"),kind);
  assert(fields.docSource.value.includes("İstanbul"));
 }
 assert(fields.researchBox.open);
 await fields.useDemo.onclick();
 assert.equal(evaluate("maker.intent"),"web");
 assert(fields.researchBox.open);
 assert(!requests.includes("research"));
 console.log("UI logic OK");
})().catch(err=>{console.error(err);process.exitCode=1});

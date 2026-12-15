// SPDX-License-Identifier: AGPL-3.0-only
// Unit-test the presentation logic with an in-memory view double and fake data.
// No browser, microphone, disk access to user notes or external client.
const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=name=>fs.readFileSync(path.join(__dirname,"..","ui",name),"utf8");
class View {
  constructor(tag="",name=""){
    this.nodeName=tag;this.id=name;this.value="";this.textContent="";this.title="";
    this.dataset={};this.hidden=false;this.checked=false;this.children=[];this.options=[];
    this.classList={remove(){},add(){},toggle(){}};
  }
  querySelector(){return new View()}
  addEventListener(){}
  getContext(){}
  append(...items){this.children.push(...items)}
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
let current={state:"idle"},entries=[],requests=[],share=false;
const session={id:"aa",title:"Laboratuvar",path:"/test/Lab.txt",created:900,source:"mic",
               duration:2000,backend:"Hex"};
const settings={folder:"/test",title:"",mode:"auto",device:"",ui:"en",model:"m",
                language:"",port:1337,stt:"",fmt:"txt",timestamps:true};
const handlers={
 setup:()=>({settings,audio:{cli:true,api:true,devices:[{id:"d",name:"Mic"}]}}),
 status:()=>current,preferences:a=>a.settings, list:()=>current.id?[session]:[],
 start:()=>current={...current,id:"aa",state:"recording",elapsed:1000,partial:true,draft:"Draft"},
 read:args=>({session:{...session,shared:share},rows:entries.filter(e=>e.seq>args.after)}),
 mark:a=>{entries.push({seq:2,kind:"mark",text:a.label,start:1200});return current},
 stop:()=>current={...current,state:"done",draft:""},
 pause:()=>current={...current,state:"paused"}, resume:()=>current={...current,state:"recording"},
 share:a=>{share=a.enabled;return {}},assist:()=>({text:"Done"}),export:()=>({path:"/test/copy.txt"})
};
const context=vm.createContext({
 document:{getElementById:key=>fields[key],body:new View(),documentElement:{},createElement:t=>new View(t),
           querySelectorAll:()=>[],addEventListener(){}},
 sessionStorage:{setItem(){}},location:{hash:"#fake"},window:{history:{replaceState(){}}},
 setTimeout(){},clearTimeout(){},setInterval(){},confirm(){return true},Option:View,
 fetch:async (url,opt)=>{
    if(url.endsWith("/window"))return {ok:false};
    const op=url.slice(5);
    requests.push(op);
    const payload=handlers[op](JSON.parse(opt.body));
    return {ok:true,json:async()=>payload}
 }
});
const evaluate=s=>vm.runInContext(s,context);
(async()=>{
 await evaluate(source("app.js").replace(/init\(\)\.catch.*$/m,"init()"));
 assert.equal(fields.stage.textContent,"New session");
 assert(!requests.includes("start"));
 await fields.lang.onclick();
 assert.equal(fields.stage.textContent,"Yeni oturum");
 fields.title.value="Laboratuvar";
 await fields.record.onclick();
 assert.equal(fields.draft.textContent,"Draft");
 assert.equal(fields.pause.hidden,false);
 entries.push({seq:1,start:1000,kind:"speech",text:"İstanbul denemesi"});
 await evaluate("poll()");
 assert.equal(fields.rows.childElementCount,1);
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
 console.log("UI logic OK");
})().catch(err=>{console.error(err);process.exitCode=1});

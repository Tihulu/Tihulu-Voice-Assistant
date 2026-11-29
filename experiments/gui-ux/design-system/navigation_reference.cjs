// SPDX-License-Identifier: AGPL-3.0-only
// Isolated presentation-state reference fixture. No runtime/authority, persistence, GTK or job dispatch.
function initial() {
  return {sessions:[{id:"s1",draft:"",revision:0},{id:"s2",draft:"",revision:0}],views:[{id:"v1",session:"s1",window:"main",panel:"chat",inspector:false}],windows:[{id:"main",active:"v1"}],next:2};
}

function transition(s,a){
  const fail=reason=>({state:s,reason});
  if(!a||typeof a.type!=="string")return fail("invalid-action");
  const view=s.views.find(v=>v.id===a.view),win=s.windows.find(w=>w.id===a.window);
  const ok=state=>({state,reason:null});
  const withView=(v,patch)=>({...s,views:s.views.map(x=>x.id===v.id?{...x,...patch}:x)});
  switch(a.type){
    case "open":{
      if(!win||!s.sessions.some(x=>x.id===a.session))return fail("unknown-target");
      if(s.views.length>=64)return fail("view-limit");
      const id="v"+s.next;
      return ok({...s,next:s.next+1,views:[...s.views,{id,session:a.session,window:win.id,panel:"chat",inspector:false}],windows:s.windows.map(w=>w.id===win.id?{...w,active:id}:w)});
    }
    case "select":{
      if(!win||!view||view.window!==win.id)return fail("wrong-window");
      return ok({...s,windows:s.windows.map(w=>w.id===win.id?{...w,active:view.id}:w)});
    }
    case "draft":{
      if(!view||typeof a.text!=="string"||a.text.length>65536)return fail("invalid-draft");
      const session=s.sessions.find(x=>x.id===view.session);
      if(a.revision!==session.revision)return fail("draft-drift");
      return ok({...s,sessions:s.sessions.map(x=>x.id===session.id?{...x,draft:a.text,revision:x.revision+1}:x)});
    }
    case "panel":{
      if(!view||!["chat","research","development","activity"].includes(a.panel))return fail("invalid-panel");
      return ok(withView(view,{panel:a.panel}));
    }
    case "inspector":{
      if(!view||typeof a.open!=="boolean")return fail("invalid-inspector");
      return ok(withView(view,{inspector:a.open}));
    }
    case "detach":{
      if(!view||view.window!=="main")return fail("invalid-detach");
      if(s.windows.length>=16)return fail("window-limit");
      const id="w"+s.next;
      const views=s.views.map(v=>v.id===view.id?{...v,window:id}:v);
      const replacement=views.find(v=>v.window==="main")?.id??null;
      return ok({...s,next:s.next+1,views,windows:[...s.windows.map(w=>w.id==="main"&&w.active===view.id?{...w,active:replacement}:w),{id,active:view.id}]});
    }
    case "rejoin":{
      if(!view||view.window==="main")return fail("invalid-rejoin");
      const views=s.views.map(v=>v.id===view.id?{...v,window:"main"}:v);
      const old=view.window,remaining=views.filter(v=>v.window===old);
      const windows=s.windows.filter(w=>w.id!==old||remaining.length).map(w=>w.id==="main"?{...w,active:view.id}:w.id===old&&w.active===view.id?{...w,active:remaining[0].id}:w);
      return ok({...s,views,windows});
    }
    case "close":{
      if(!view)return fail("unknown-view");
      const views=s.views.filter(v=>v.id!==view.id),remaining=views.filter(v=>v.window===view.window);
      const windows=s.windows.filter(w=>w.id==="main"||w.id!==view.window||remaining.length).map(w=>w.id===view.window&&w.active===view.id?{...w,active:remaining[0]?.id??null}:w);
      return ok({...s,views,windows});
    }
    default:return fail("unsupported-action");
  }
}

function invariant(s){
  const ids=a=>new Set(a.map(x=>x.id)).size===a.length;
  return ids(s.views)&&ids(s.windows)&&ids(s.sessions)&&s.windows.some(w=>w.id==="main")&&s.views.every(v=>s.sessions.some(x=>x.id===v.session)&&s.windows.some(w=>w.id===v.window))&&s.windows.every(w=>w.active===null?!s.views.some(v=>v.window===w.id):s.views.some(v=>v.id===w.active&&v.window===w.id));
}

function runTests(){
 let count=0,s=initial();const results=[];
 const check=(condition,label)=>{if(!condition)throw Error(label);count++;results.push(label)};
 const act=(a)=>{const old=JSON.stringify(s),prev=s,x=transition(s,a);if(JSON.stringify(prev)!==old)throw Error("mutation");s=x.state;if(!invariant(s))throw Error("invariant");return x.reason};
 check(invariant(s),"initial invariant");
 check(act({type:"draft",view:"v1",text:"TNO notes",revision:0})===null,"edit session draft");
 check(act({type:"open",window:"main",session:"s1"})===null,"duplicate view");
 check(s.views.length===2&&s.sessions.length===2,"duplicate view does not create session");
 check(s.sessions[0].draft==="TNO notes","shared draft retained");
 check(act({type:"draft",view:"v2",text:"stale",revision:0})==="draft-drift","stale view cannot overwrite draft");
 check(act({type:"draft",view:"v2",text:"updated",revision:1})===null,"current revision accepted");
 check(act({type:"open",window:"main",session:"s2"})===null,"independent session");
 check(s.sessions[1].draft===""&&s.sessions[0].draft==="updated","session isolation");
 check(act({type:"panel",view:"v2",panel:"research"})===null,"research panel");
 check(s.views.find(v=>v.id==="v1").panel==="chat","view-local panel");
 check(act({type:"inspector",view:"v2",open:true})===null,"view-local inspector");
 check(act({type:"detach",view:"v2"})===null,"detach");
 check(s.views.find(v=>v.id==="v2").window==="w4"&&s.windows.length===2,"same view identity after detach");
 check(act({type:"select",window:"main",view:"v2"})==="wrong-window","cross-window selection refused");
 check(act({type:"rejoin",view:"v2"})===null,"rejoin");
 check(s.windows.length===1&&s.windows[0].active==="v2"&&s.views.find(v=>v.id==="v2").inspector,"view state preserved");
 check(act({type:"close",view:"v2"})===null,"close view");
 check(s.sessions[0].draft==="updated"&&s.views.some(v=>v.id==="v1"),"closing view does not delete draft or other view");
 check(act({type:"close",view:"v1"})===null,"close last view of session");
 check(s.sessions[0].draft==="updated","closed session draft retained");
 check(act({type:"open",window:"main",session:"s1"})===null,"reopen session");
 check(s.sessions[0].draft==="updated","reopened draft retained");
 check(act({type:"open",window:"main",session:"missing"})==="unknown-target","unknown session rejected");
 check(act({type:"panel",view:"v5",panel:"shell"})==="invalid-panel","unknown panel rejected");
 check(act({type:"draft",view:"v5",text:"a".repeat(65537),revision:2})==="invalid-draft","oversized draft rejected");
 check(act({type:"detach",view:"v5"})===null,"detach reopened view");
 check(act({type:"close",view:"v5"})===null&&s.windows.length===1,"closing detached view removes empty window");
 check(act({type:"cancel",view:"v3"})==="unsupported-action","no task cancellation via navigation");
 check(act({type:"end-session",view:"v3"})==="unsupported-action","no session deletion via navigation");
 check(act({type:"close",view:"v3"})===null&&s.windows[0].active===null,"empty main shell remains");
 check(s.sessions.length===2,"sessions remain after all views closed");
 for(let i=0;i<64;i++){if(act({type:"open",window:"main",session:"s1"})!==null)throw Error("limit early");}
 check(act({type:"open",window:"main",session:"s1"})==="view-limit","bounded view count");
 return {count,results};
}

const results = runTests();
for (const label of results.results) console.log('PASS '+label);
console.log(`${results.count}/${results.count} fixture assertions PASS`);

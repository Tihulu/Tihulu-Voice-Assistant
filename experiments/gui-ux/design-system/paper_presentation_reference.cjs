// SPDX-License-Identifier: AGPL-3.0-only
// Presentation-only reference. No core approval, PDF validation, filesystem, transport or compiler.
function paperView(p, v) {
  // Illustrative projection fields only. The core must produce/verify them.
  const phases=["idle","queued","running","draining","failed","cancelled","unknown"];
  const hold={status:"unknown",pdfLabel:"Not verified",canRequestCompile:false,canRequestCancel:false,canRequestExport:false,canReviewEdit:false};
  if(!p||!v||typeof p.project!=="string"||!p.project||p.project!==v.project||typeof p.revision!=="string"||!p.revision||!phases.includes(p.phase)||typeof v.dirty!=="boolean"||v.base!==p.revision||p.fresh!==true)return hold;
  const busy=["queued","running","draining","unknown"].includes(p.phase);
  const artifact=p.pdf;
  const exact=!!(artifact&&artifact.currentVerified===true&&artifact.project===p.project&&artifact.revision===p.revision&&artifact.policy===p.policy&&typeof artifact.id==="string"&&artifact.id);
  const isCurrent=exact&&!v.dirty&&!busy&&p.phase==="idle";
  const available=!!(artifact&&artifact.displayAllowed===true&&artifact.project===p.project&&typeof artifact.id==="string"&&artifact.id);
  const showCurrent=isCurrent&&available;
  const proposal=p.edit;
  return {
    status:p.phase==="idle"?(v.dirty?"unsaved":showCurrent?"current":"ready"):p.phase,
    pdfLabel:showCurrent?"Current verified revision":available?"Previous PDF — not current":"No displayable PDF",
    canRequestCompile:!busy&&!v.dirty&&p.compileAvailable===true,
    canRequestCancel:["queued","running"].includes(p.phase)&&p.cancelAvailable===true,
    canRequestExport:showCurrent&&p.exportAvailable===true,
    canReviewEdit:!v.dirty&&!busy&&!!(proposal&&proposal.project===p.project&&proposal.base===p.revision&&proposal.status==="pending")
  };
}

function draftConflict(local, observed) {
  if(!local||!observed||local.session!==observed.session||typeof local.text!=="string"||typeof observed.text!=="string"||!Number.isSafeInteger(local.base)||!Number.isSafeInteger(observed.revision)||local.base<0||observed.revision<0)return {state:"hold"};
  if(observed.revision<local.base)return {state:"hold",localText:local.text};
  if(observed.revision===local.base)return {state:"ready",localText:local.text};
  if(observed.text===local.text)return {state:"synced",localText:local.text};
  return {state:"conflict",localText:local.text,observedText:observed.text,observedRevision:observed.revision};
}

function runTests(){
 const base={project:"p1",revision:"r2",policy:3,phase:"idle",fresh:true,compileAvailable:true,cancelAvailable:true,exportAvailable:true,pdf:{id:"pdf2",project:"p1",revision:"r2",policy:3,currentVerified:true,displayAllowed:true},edit:{project:"p1",base:"r2",status:"pending"}};
 const view={project:"p1",base:"r2",dirty:false};
 let n=0;const check=(v,label)=>{if(!v)throw Error(label);n++;};
 const render=(patch={},vp={})=>paperView({...base,...patch},{...view,...vp});
 check(render().canRequestExport,"exact current");
 check(render().canReviewEdit,"exact edit");
 check(!render({},{dirty:true}).canRequestExport,"dirty");
 check(!render({},{dirty:true}).canReviewEdit,"dirty edit");
 check(!render({},{base:"r1"}).canRequestCompile,"stale view");
 check(!render({fresh:false}).canRequestExport,"disconnect");
 check(!render({pdf:{...base.pdf,project:"other"}}).canRequestExport,"foreign PDF");
 check(render({pdf:{...base.pdf,project:"other"}}).pdfLabel==="No displayable PDF","foreign preview");
 check(!render({pdf:{...base.pdf,displayAllowed:false}}).canRequestExport,"display revoked");
 check(!render({pdf:{...base.pdf,policy:2}}).canRequestExport,"policy drift");
 check(!render({pdf:{...base.pdf,revision:"r1"}}).canRequestExport,"old revision");
 check(!render({pdf:{...base.pdf,currentVerified:false}}).canRequestExport,"unverified result");
 check(!render({exportAvailable:false}).canRequestExport,"core export hold");
 check(!render({compileAvailable:false}).canRequestCompile,"missing compiler");
 check(render({phase:"running"}).canRequestCancel,"running cancellation intent");
 check(!render({phase:"draining"}).canRequestCancel,"draining not repeated cancel");
 check(!render({phase:"failed"}).canRequestExport,"failed output");
 check(!render({edit:{...base.edit,base:"r1"}}).canReviewEdit,"stale edit");
 check(!render({edit:{...base.edit,project:"other"}}).canReviewEdit,"foreign edit");
 check(!render({edit:{...base.edit,status:"accepted"}}).canReviewEdit,"already accepted");
 check(!render({phase:"invalid"}).canRequestCompile,"unknown phase");
 const l={session:"s1",text:"my edit",base:2},o={session:"s1",text:"remote edit",revision:3};
 check(draftConflict(l,o).state==="conflict","draft conflict");
 check(draftConflict(l,o).localText==="my edit","retain local");
 check(draftConflict(l,o).observedText==="remote edit","retain observed");
 check(draftConflict(l,{...o,text:"my edit"}).state==="synced","same text");
 check(draftConflict(l,{...o,revision:2}).state==="ready","same revision");
 check(draftConflict(l,{...o,revision:1}).state==="hold","old observation");
 check(draftConflict(l,{...o,session:"other"}).state==="hold","foreign session");
 check(draftConflict(l,{...o,revision:NaN}).state==="hold","invalid revision");
 const named=n;let grid=0;
 for(const phase of ["idle","queued","running","draining","failed","cancelled","unknown"])
 for(const dirty of [false,true])for(const fresh of [false,true])for(const sameRevision of [false,true])
 for(const verified of [false,true])for(const displayAllowed of [false,true])for(const exportAvailable of [false,true]){
  const result=render({phase,fresh,exportAvailable,pdf:{...base.pdf,revision:sameRevision?"r2":"r1",currentVerified:verified,displayAllowed}},{dirty});
  const expected=phase==="idle"&&!dirty&&fresh&&sameRevision&&verified&&displayAllowed&&exportAvailable;
  if(result.canRequestExport!==expected)throw Error("export truth table");
  if(result.canRequestExport&&result.pdfLabel!=="Current verified revision")throw Error("label");
  grid++;
 }
 return {named,grid};
}

console.log(JSON.stringify(runTests()));

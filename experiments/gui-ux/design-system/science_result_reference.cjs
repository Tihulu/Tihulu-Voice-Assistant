// SPDX-License-Identifier: AGPL-3.0-only
// GUI-only projection fixture. No calculation, proof checking, authority or IO.
"use strict";
const kinds=["explanation","symbolic","proof","numerical","observation","simulation"];
const states=["reported","validating","accepted","failed","partial","unknown"];
const keyFields=["project","session","task","attempt","artifact","revision","policy"];
const nonempty=x=>typeof x==="string"&&x.trim().length>0;
const same=(a,b)=>!!(a&&b&&keyFields.every(k=>nonempty(a[k])&&a[k]===b[k]));
const req={
 explanation:[],
 symbolic:["expression","domain","assumptions","method"],
 proof:["statement","domain","assumptions","steps","verification"],
 numerical:["method","parameters","units","precision","error"],
 observation:["source","datasetVersion","units","frame","epoch","uncertainty"],
 simulation:["engineVersion","method","parameters","units","initialConditions","boundaryConditions","convergence","uncertainty"]
};
const labels={explanation:"Explanation — not a verified result",symbolic:"Symbolic result",proof:"Proof candidate",numerical:"Numerical result",observation:"Observation",simulation:"Simulation — not an observation"};
// Only explicitly enumerated fields may be nonapplicable with a trusted reason.
// Proof verification, mathematical domain, methods and essential metadata cannot be skipped.
const optionalNA={explanation:[],symbolic:[],proof:[],numerical:["error"],observation:["frame","epoch"],simulation:["uncertainty","boundaryConditions"]};
function missingFields(kind,fields){
 return req[kind].filter(k=>{
   const f=fields?.[k];
   return !(f&&nonempty(f.text)&&(f.status==="provided"||(f.status==="notApplicable"&&optionalNA[kind].includes(k))));
 });
}
function resultView(result,live,mode="simple"){
 const hold={state:"held",label:"Result unavailable or changed",missing:[],canUseInPaper:false,canExport:false,canRerun:false,canExplain:false};
 if(!result||!live||live.connected!==true||live.visible!==true||!same(result.identity,live.identity)||
    !kinds.includes(result.kind)||!states.includes(result.state))return hold;
 const missing=missingFields(result.kind,result.fields);
 const complete=result.state==="accepted"&&result.drained===true&&result.evidenceVerified===true&&missing.length===0&&result.kind!=="explanation";
 const canUseInPaper=complete&&live.paperAllowed===true;
 const canExport=complete&&live.exportAllowed===true;
 // Rerun only via owner, never infer authority from ability to see prior artifact.
 const canRerun=complete&&live.rerunAllowed===true;
 const state=result.state==="accepted"&&!complete?"reported":result.state;
 const label=result.kind==="proof"&&complete?"Verified proof result":labels[result.kind];
 return {state,label,missing,canUseInPaper,canExport,canRerun,canExplain:live.explainAllowed===true,
   summary:mode==="simple"?"Summary with limitations":"Methods, assumptions and provenance",
   // Always retain warnings/unknowns even in simple mode. No proof/certainty by UI.
   caution:complete?"Accepted evidence — inspect limitations":result.kind==="explanation"?"Educational explanation only":"Not a verified complete result"};
}
function resultIntent(kind,result,live){
 const v=resultView(result,live);
 const gate={RequestExport:"canExport",RequestRerun:"canRerun",RequestExplanation:"canExplain"}[kind];
 if(!gate||!v[gate])return null;
 return {kind,identity:{...result.identity}};
}
// Exact two-sided owner projection. Request preview only; no cross-project
// transfer in this conservative fixture. The actual owner decides permissions.
function paperHandoff(result,live,manuscript,review){
 if(!resultView(result,live).canUseInPaper||!manuscript||!review||
    !same(result.identity,review.artifact)||manuscript.project!==result.identity.project||
    !["project","document","revision","policy"].every(k=>nonempty(manuscript[k])&&manuscript[k]===review.target?.[k])||
    manuscript.policy!==result.identity.policy||manuscript.fresh!==true||manuscript.dirty!==false||
    review.previewAllowed!==true||!nonempty(review.id)||live.handoffId!==review.id)return null;
 return {kind:"RequestPaperEvidencePreview",artifact:{...result.identity},
   target:{project:manuscript.project,document:manuscript.document,revision:manuscript.revision,policy:manuscript.policy},reviewId:review.id};
}
function runChecks(){
 let named=0,matrix=0;
 const check=(ok,label)=>{if(!ok)throw Error(label);named++};
 const identity=Object.fromEntries(keyFields.map(k=>[k,k+"-1"]));
 const fields=kind=>Object.fromEntries(req[kind].map(k=>[k,{status:"provided",text:k+" fixture"}]));
 const result={identity,kind:"simulation",state:"accepted",drained:true,evidenceVerified:true,fields:fields("simulation")};
 const live={identity,connected:true,visible:true,paperAllowed:true,exportAllowed:true,rerunAllowed:true,explainAllowed:true};
 const patch=(r={},l={},mode)=>resultView({...result,...r},{...live,...l},mode);
 check(patch().canUseInPaper,"accepted artifact");
 check(patch().label==="Simulation — not an observation","simulation distinction");
 check(!patch({state:"partial"}).canExport,"partial not final");
 check(!patch({state:"reported"}).canUseInPaper,"model report not accepted");
 check(!patch({state:"validating"}).canRerun,"validation incomplete");
 check(!patch({drained:false}).canExport,"draining");
 check(!patch({evidenceVerified:false}).canUseInPaper,"unverified evidence");
 check(!patch({},{paperAllowed:false}).canUseInPaper,"paper grant separate");
 check(!patch({},{exportAllowed:false}).canExport,"export grant separate");
 check(!patch({},{rerunAllowed:false}).canRerun,"rerun grant separate");
 check(!patch({},{visible:false}).canExplain,"hidden evidence");
 check(!patch({},{connected:false}).canExport,"disconnection");
 for(const k of keyFields)check(!patch({},{identity:{...identity,[k]:"changed"}}).canExport,"drift "+k);
 for(const kind of kinds){
   const r={kind,fields:fields(kind)};
   check(patch(r).canExport===(kind!=="explanation"),"kind "+kind);
   for(const k of req[kind]){
     const f=fields(kind);delete f[k];
     const v=patch({kind,fields:f});
     check(v.missing.includes(k)&&!v.canUseInPaper,"missing "+kind+" "+k);
   }
 }
 check(patch({kind:"proof",fields:fields("proof"),state:"reported"}).label==="Proof candidate","proof not established");
 check(patch({kind:"proof",fields:fields("proof")}).label==="Verified proof result","accepted proof");
 check(!patch({kind:"proof",fields:{...fields("proof"),verification:{status:"notApplicable",text:""}}}).canExport,"empty exception");
 check(!patch({kind:"proof",fields:{...fields("proof"),verification:{status:"notApplicable",text:"not checked"}}}).canExport,"proof verification cannot be skipped");
 check(!patch({kind:"proof",fields:{...fields("proof"),domain:{status:"notApplicable",text:"not stated"}}}).canUseInPaper,"domain cannot be skipped");
 check(!patch({kind:"observation",fields:{...fields("observation"),source:{status:"notApplicable",text:"not provided"}}}).canExport,"source cannot be skipped");
 check(!patch({fields:{...fields("simulation"),convergence:{status:"notApplicable",text:"not checked"}}}).canExport,"convergence cannot be skipped");
 check(patch({fields:{...fields("simulation"),uncertainty:{status:"notApplicable",text:"deterministic fixture, no statistical uncertainty"}}}).canExport,"explicit nonapplicable");
 check(!patch({fields:{...fields("simulation"),convergence:{status:"unknown",text:"unknown"}}}).canExport,"unknown convergence");
 check(patch({state:"partial"},{},"simple").caution===patch({state:"partial"},{},"advanced").caution,"simple preserves caution");
 const target={project:identity.project,document:"paper",revision:"r2",policy:identity.policy,fresh:true,dirty:false};
 const review={id:"handoff1",artifact:identity,target,previewAllowed:true};
 const boundLive={...live,handoffId:"handoff1"};
 check(!resultIntent("RequestPaperArtifact",result,live),"unbound handoff forbidden");
 const handoff=paperHandoff(result,boundLive,target,review);
 check(handoff.kind==="RequestPaperEvidencePreview"&&handoff.target.revision==="r2","exact two-sided preview");
 check(!paperHandoff(result,boundLive,{...target,dirty:true},review),"unsaved manuscript");
 check(!paperHandoff(result,boundLive,{...target,fresh:false},review),"stale manuscript");
 check(!paperHandoff(result,boundLive,{...target,revision:"r3"},review),"changed manuscript revision");
 check(!paperHandoff(result,boundLive,{...target,document:"other"},review),"wrong manuscript");
 check(!paperHandoff(result,boundLive,{...target,project:"other"},{...review,target:{...target,project:"other"}}),"no cross-project transfer");
 check(!paperHandoff(result,boundLive,{...target,policy:"new"},{...review,target:{...target,policy:"new"}}),"policy change");
 check(!paperHandoff(result,boundLive,target,{...review,artifact:{...identity,attempt:"other"}}),"wrong result attempt");
 check(!paperHandoff(result,boundLive,target,{...review,previewAllowed:false}),"owner preview refused");
 check(!paperHandoff(result,{...boundLive,handoffId:"old"},target,review),"stale handoff identity");
 check(!paperHandoff(result,{...boundLive,paperAllowed:false},target,review),"revoked paper handoff");
 check(!paperHandoff({...result,state:"partial"},boundLive,target,review),"partial result refused");
 check(!resultIntent("Apply",result,live),"unknown action");
 check(!resultIntent("RequestExport",result,{...live,exportAllowed:false}),"no bypass");
 for(const kind of kinds)for(const state of states)for(const drained of [true,false])for(const evidenceVerified of [true,false])for(const connected of [true,false])for(const visible of [true,false])for(const paperAllowed of [true,false]){
   const v=patch({kind,state,drained,evidenceVerified,fields:fields(kind)},{connected,visible,paperAllowed});
   const expected=kind!=="explanation"&&state==="accepted"&&drained&&evidenceVerified&&connected&&visible&&paperAllowed;
   if(v.canUseInPaper!==expected)throw Error("matrix");
   matrix++;
 }
 return {named,matrix};
}
if(typeof module!=="undefined")module.exports={resultView,resultIntent,paperHandoff,runChecks};
if(typeof require!=="undefined"&&require.main===module)console.log(JSON.stringify(runChecks()));

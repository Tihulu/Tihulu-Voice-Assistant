// SPDX-License-Identifier: AGPL-3.0-only
// Isolated presentation fixture, NOT a runtime or authority boundary.
// Opaque identity strings stand for trusted core projections, not client hashes.
"use strict";
const E = ["MetadataOnly","AbstractReviewed","FullTextReviewed","Contradicts"];
const D = ["Accept","Reject","Later"];
const same = (a,b) => a && b && ["project","revision","review","style","policy"].every(k =>
  typeof a[k] === "string" && a[k].length > 0 && a[k] === b[k]);
const validRows = rows => Array.isArray(rows) && rows.length <= 256 &&
  rows.every(r => r && Number.isInteger(r.id) && r.id > 0 && r.id <= 65535 && E.includes(r.evidence)) &&
  new Set(rows.map(r=>r.id)).size === rows.length;
const eligible = r => ["AbstractReviewed","FullTextReviewed"].includes(r.evidence);
function bindChoices(identity, entries=[]) {
  const map=new Map(entries);
  Object.defineProperty(map,"identity",{value:Object.freeze({...identity})});
  return map;
}
function project(review, live, choices) {
  const rows = review?.rows;
  const current = !!(live?.connected === true && live?.reviewVisible === true &&
    same(review?.identity,live?.identity) && validRows(rows));
  if (!current) return {state:"Held",rows:[],canPreview:false,accepted:0,reason:"Review unavailable or changed"};
  if (!(choices instanceof Map) || !same(choices.identity,review.identity))
    return {state:"Held",rows:[],canPreview:false,accepted:0,reason:"Decisions belong to another review"};
  const selected = choices;
  const known = new Set(rows.map(r=>r.id));
  const foreign = [...selected.keys()].some(id=>!known.has(id));
  const mapped = rows.map(r=>{
    const choice = selected.get(r.id);
    return {id:r.id,evidence:r.evidence,choice:D.includes(choice)?choice:null,
      canAccept:eligible(r)&&live.canDecide===true, canReject:live.canDecide===true,
      canLater:live.canDecide===true};
  });
  const invalid = foreign || mapped.some(r=>r.choice==="Accept"&&!eligible(r));
  const missing = mapped.filter(r=>r.choice===null).length;
  const accepted = mapped.filter(r=>r.choice==="Accept").length;
  const canPreview = !invalid && !missing && accepted>0 && live.canRequestPreview===true;
  return {state:invalid?"Held":missing?"Undecided":"Reviewed",rows:mapped,accepted,missing,
    canPreview,reason:invalid?"Invalid or foreign decision":missing?"Decide every suggestion":
      !accepted?"No accepted citations":!live.canRequestPreview?"Preview unavailable":null};
}
function choose(review,live,choices,id,decision) {
  const p=project(review,live,choices);
  const row=p.rows.find(r=>r.id===id);
  if(!row||!D.includes(decision)||!row["can"+decision]) return null;
  const next=bindChoices(review.identity,choices);
  next.set(id,decision);
  return next;
}
function previewIntent(review,live,choices) {
  if(!project(review,live,choices).canPreview)return null;
  return {kind:"RequestCitationDiff",identity:{...review.identity},
    decisions:review.rows.map(r=>({id:r.id,decision:choices.get(r.id)}))};
}
function diffPresentation(review,live,choices,diff) {
  const request=previewIntent(review,live,choices);
  const matched=!!(request && diff && same(request.identity,diff.identity) &&
    JSON.stringify(request.decisions)===JSON.stringify(diff.decisions) &&
    typeof diff.diffId==="string" && diff.diffId.length>0 &&
    diff.visible===true && live.diffId===diff.diffId);
  return {visible:matched,canRequestFinalReview:matched&&live.canRequestFinalReview===true,
    // Only a request to the owner, never apply. Receipt is a separate trusted projection.
    intent:matched&&live.canRequestFinalReview===true ?
      {kind:"RequestFinalCitationReview",identity:request.identity,diffId:diff.diffId}:null};
}
function runChecks(){
  let n=0, matrix=0;
  function check(value,label){if(!value)throw Error(label);n++;}
  const identity={project:"P",revision:"R1",review:"Q",style:"S",policy:"G"};
  const rows=E.map((evidence,i)=>({id:i+1,evidence}));
  const review={identity,rows};
  const live={identity,connected:true,reviewVisible:true,canDecide:true,canRequestPreview:true,
    canRequestFinalReview:true,diffId:"D1"};
  const none=bindChoices(identity), choices=bindChoices(identity,[[1,"Reject"],[2,"Accept"],[3,"Later"],[4,"Reject"]]);
  check(project(review,live,none).missing===4,"no implicit choice");
  check(!previewIntent(review,live,none),"incomplete blocked");
  check(choose(review,live,none,1,"Accept")===null,"metadata blocked");
  check(choose(review,live,none,4,"Accept")===null,"contradiction blocked");
  check(choose(review,live,none,2,"Accept").get(2)==="Accept","abstract allowed");
  check(choose(review,live,none,3,"Accept").get(3)==="Accept","full text allowed");
  check(choose(review,live,none,1,"Later").get(1)==="Later","metadata may defer");
  check(choose(review,live,none,4,"Reject").get(4)==="Reject","contradiction may reject");
  check(choose(review,live,none,99,"Accept")===null,"foreign id");
  check(choose(review,live,none,2,"unknown")===null,"unknown choice");
  check(none.size===0,"input unchanged");
  check(!choose(review,{...live,canDecide:false},none,2,"Accept"),"disabled intent");
  check(project(review,live,choices).accepted===1,"accepted count");
  const intent=previewIntent(review,live,choices);
  check(intent.kind==="RequestCitationDiff","preview is not mutation");
  check(intent.decisions.length===4,"every decision sent");
  check(!previewIntent(review,live,bindChoices(identity,[...choices,[99,"Later"]])),"foreign decision blocked");
  check(!previewIntent(review,live,bindChoices(identity,[...choices,[1,"Accept"]])),"invalid acceptance blocked");
  check(!previewIntent(review,live,bindChoices(identity,rows.map(r=>[r.id,"Reject"]))),"empty accepted subset no edit");
  check(!previewIntent(review,{...live,canRequestPreview:false},choices),"owner preview gate");
  for(const k of Object.keys(identity)){
    check(!previewIntent(review,{...live,identity:{...identity,[k]:"new"}},choices),"drift "+k);
  }
  check(!previewIntent(review,{...live,connected:false},choices),"disconnect");
  check(!previewIntent(review,{...live,reviewVisible:false},choices),"hidden review");
  check(!previewIntent({...review,rows:[rows[0],rows[0]]},live,choices),"duplicate id");
  check(!previewIntent({...review,rows:[{id:1,evidence:"unknown"}]},live,choices),"unknown evidence");
  const nextIdentity={...identity,review:"Q2"};
  check(!previewIntent({...review,identity:nextIdentity},{...live,identity:nextIdentity},choices),"old choices cannot carry into reused ids");
  check(!choose({...review,identity:nextIdentity},{...live,identity:nextIdentity},choices,2,"Accept"),"stale decisions cannot be extended");
  check(project({...review,identity:nextIdentity},{...live,identity:nextIdentity},bindChoices(nextIdentity)).missing===4,"fresh review explicitly resets choices");
  check(!previewIntent(review,live,new Map(choices)),"unbound choices blocked");
  const diff={identity,decisions:intent.decisions,diffId:"D1",visible:true};
  check(diffPresentation(review,live,choices,diff).visible,"current diff");
  check(diffPresentation(review,live,choices,diff).intent.kind==="RequestFinalCitationReview","review only");
  check(!diffPresentation(review,live,choices,{...diff,diffId:"D0"}).visible,"old diff");
  check(!diffPresentation(review,live,bindChoices(identity,[...choices,[3,"Accept"]]),diff).visible,"changed choices");
  check(!diffPresentation(review,live,choices,{...diff,visible:false}).visible,"revoked diff");
  check(!diffPresentation(review,{...live,canRequestFinalReview:false},choices,diff).intent,"approval gate");
  check(!diffPresentation(review,{...live,connected:false},choices,diff).visible,"disconnect hides diff");
  for(const a of [null,...D])for(const b of [null,...D])for(const c of [null,...D])for(const d of [null,...D]){
    const vector=[a,b,c,d], map=bindChoices(identity,vector.flatMap((v,i)=>v===null?[]:[[i+1,v]]));
    for(const connected of [true,false])for(const canRequestPreview of [true,false]){
      const expected=connected&&canRequestPreview&&vector.every(v=>v!==null)&&a!=="Accept"&&d!=="Accept"&&(b==="Accept"||c==="Accept");
      if(!!previewIntent(review,{...live,connected,canRequestPreview},map)!==expected)throw Error("matrix");
      matrix++;
    }
  }
  return {named:n,matrix};
}
if(typeof module!=="undefined")module.exports={bindChoices,project,choose,previewIntent,diffPresentation,runChecks};
if(typeof require!=="undefined"&&require.main===module)console.log(JSON.stringify(runChecks()));

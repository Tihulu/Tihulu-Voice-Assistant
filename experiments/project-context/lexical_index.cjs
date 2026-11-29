// SPDX-License-Identifier: AGPL-3.0-only
// Deterministic sparse lexical feature vectors, NOT neural embeddings.
// No network, checkout, file scanning, execution, or authority.
"use strict";
const D=4096, SCHEMA="jarvis-lexical-v1", MAX_DOCS=128, MAX_TEXT=512*1024;
const hex=(s,n)=>typeof s==="string"&&s.length===n&&/^[a-f0-9]+$/.test(s)&&!/^0+$/.test(s);
const pathOk=p=>typeof p==="string"&&p.length<=256&&/^[A-Za-z0-9_.\/-]+$/.test(p)&&!p.startsWith("/")&&p.split("/").every(x=>x&&x!=="."&&x!=="..");
function vector(text){
 if(typeof text!=="string"||text.length>MAX_TEXT)throw Error("bounded text");
 const counts=new Map();
 for(const t of text.normalize("NFKC").toLowerCase().match(/[\p{L}\p{N}_-]+/gu)||[]){
  let h=2166136261;
  for(let i=0;i<t.length;i++)h=Math.imul(h^t.charCodeAt(i),16777619)>>>0;
  const b=h%D; counts.set(b,(counts.get(b)||0)+1);
 }
 return [...counts].sort((a,b)=>a[0]-b[0]);
}
function build(documents){
 if(!Array.isArray(documents)||!documents.length||documents.length>MAX_DOCS)throw Error("document count");
 const seen=new Set(), files=[], chunks=[];
 for(const doc of documents){
  if(!doc||!pathOk(doc.path)||!hex(doc.commit,40)||!hex(doc.blob,40)||typeof doc.text!=="string"||doc.text.length>MAX_TEXT)throw Error("document identity");
  const key=doc.commit+":"+doc.path;if(seen.has(key))throw Error("duplicate document");seen.add(key);
  const lines=doc.text.split("\n"), file=files.length;
  files.push({path:doc.path,commit:doc.commit,blob:doc.blob,lines:lines.length});
  for(let start=0;start<lines.length;start+=32){
   const end=Math.min(start+40,lines.length), v=vector(lines.slice(start,end).join("\n"));
   if(v.length)chunks.push({file,start:start+1,end,vector:v});
   if(end===lines.length)break;
  }
 }
 return {schema:SCHEMA,dimensions:D,scope:"explicit-documents-only",files,chunks};
}
function rank(index, text, limit){
 if(!index||index.schema!==SCHEMA||index.dimensions!==D||!Array.isArray(index.files)||!Array.isArray(index.chunks)||index.files.length>MAX_DOCS||index.chunks.length>32768||!Number.isInteger(limit)||limit<1||limit>30)throw Error("index shape");
 const q=vector(text), qm=new Map(q), norm=Math.sqrt(q.reduce((s,x)=>s+x[1]**2,0));if(!norm)return [];
 const hits=[];
 for(const c of index.chunks){
  if(!c||!Number.isInteger(c.file)||c.file<0||c.file>=index.files.length)throw Error("chunk file identity");
  const f=index.files[c.file];
  if(!f||!pathOk(f.path)||!hex(f.commit,40)||!hex(f.blob,40)||!Number.isSafeInteger(f.lines)||!Number.isInteger(c.start)||!Number.isInteger(c.end)||c.start<1||c.end<c.start||c.end>f.lines||c.end-c.start>=40||!Array.isArray(c.vector)||c.vector.length>D)throw Error("chunk identity");
  let last=-1,dot=0,mag=0,matched=0;
  for(const pair of c.vector){
   if(!Array.isArray(pair)||pair.length!==2)throw Error("vector pair");
   const [b,n]=pair;
   if(!Number.isInteger(b)||b<=last||b>=D||!Number.isSafeInteger(n)||n<1||n>MAX_TEXT)throw Error("vector value");
   last=b;mag+=n*n;dot+=(qm.get(b)||0)*n;if(qm.has(b))matched++;
  }
  if(dot&&mag)hits.push({path:f.path,commit:f.commit,blob:f.blob,start:c.start,end:c.end,matchedQueryBins:matched,queryBins:q.length,score:dot/(norm*Math.sqrt(mag))});
 }
 return hits.sort((a,b)=>b.matchedQueryBins-a.matchedQueryBins||b.score-a.score||a.path.localeCompare(b.path)||a.start-b.start);
}
function query(index,text,limit=5){return rank(index,text,limit).slice(0,limit);}
// File-diversified retrieval: retain the best evidence chunk per pinned file.
// Path terms are only a ranking hint, not semantic evidence or a grant.
function queryFiles(index,text,limit=5){
 const hits=rank(index,text,limit), best=new Map();
 const words=new Set(text.normalize("NFKC").toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]);
 for(const h of hits){
  const key=h.commit+":"+h.path;
  if(best.has(key))continue;
  const basename=h.path.split("/").pop().replace(/\.[^.]+$/,"");
  const parts=new Set(basename.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]);
  const pathMatches=[...words].filter(w=>parts.has(w)).length;
  best.set(key,{...h,pathMatches});
 }
 return [...best.values()].sort((a,b)=>Number(b.pathMatches>=2)-Number(a.pathMatches>=2)||b.matchedQueryBins-a.matchedQueryBins||b.score-a.score||a.path.localeCompare(b.path)||a.start-b.start).slice(0,limit);
}
function runChecks(){
 let n=0;const ok=(x,label)=>{if(!x)throw Error(label);n++};const bad=(f,label)=>{let held=false;try{f()}catch{held=true}ok(held,label)};
 const a={path:"docs/a.md",commit:"a".repeat(40),blob:"b".repeat(40),text:"citation manuscript bibliography"};
 const b={path:"docs/b.md",commit:"c".repeat(40),blob:"d".repeat(40),text:"wine proton windows runner"};
 const i=build([a,b]);
 ok(JSON.stringify(build([a,b]))===JSON.stringify(i),"deterministic");
 ok(query(i,"citation bibliography")[0].path===a.path,"citation lookup");
 ok(query(i,"wine proton")[0].path===b.path,"runner lookup");
 ok(query(i,"wine")[0].commit===b.commit,"commit provenance");
 ok(query(i,"wine")[0].blob===b.blob,"blob provenance");
 ok(query(i,"").length===0,"empty query");
 const c=build([{...a,text:Array.from({length:100},(_,j)=>"line "+j).join("\n")}]);
 ok(c.chunks.length===3&&c.chunks[1].start===33&&c.chunks[2].end===100,"line ranges overlap");
 ok(vector("MATH")===""?false:JSON.stringify(vector("MATH"))===JSON.stringify(vector("math")),"case normalization");
 bad(()=>build([a,a]),"duplicate file");bad(()=>build([{...a,path:"../secret"}]),"path traversal");
 bad(()=>build([{...a,commit:"main"}]),"unpinned source");
 bad(()=>query({...i,dimensions:0},"wine"),"wrong schema");
 bad(()=>query({...i,chunks:[{...i.chunks[0],vector:[[1,2],[1,3]]}]},"wine"),"duplicate bins");
 bad(()=>query({...i,chunks:[{...i.chunks[0],end:999}]},"wine"),"invalid range");
 bad(()=>query(i,"wine",100),"bounded output");
 const extra=build([{...a,text:"darling runner compatibility long long long long long long long long long long long"},{...b,text:"darling"}]);
 ok(query(extra,"darling runner compatibility")[0].path===a.path,"coverage before single-term cosine");
 const repeated=build([{...a,text:Array.from({length:100},()=>"agent ui snapshot revocation").join("\n")},{...b,path:"src/agent_ui_view.rs",text:"snapshot revoked agent ui"}]);
 ok(queryFiles(repeated,"agent ui snapshot revocation",2).length===2,"distinct files not repeated chunks");
 ok(queryFiles(repeated,"agent ui snapshot revocation",2)[0].path==="src/agent_ui_view.rs","path hint for code discovery");
 bad(()=>queryFiles({...i,chunks:[{...i.chunks[0],file:"0"}]},"wine"),"typed file index");
 return n;
}
if(typeof module!=="undefined")module.exports={build,query,queryFiles,vector,runChecks};
if(typeof require!=="undefined"&&require.main===module)console.log(JSON.stringify({checks:runChecks()}));

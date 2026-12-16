// SPDX-License-Identifier: AGPL-3.0-only
// Shared by the extension's isolated world, popup and local desktop UI.
// Only predefined CSS and normalized scalar values reach the renderer.
globalThis.HexAppearance=(()=>{
 "use strict";
 const fonts={
  system:"system-ui, sans-serif",Arial:"Arial, 'Liberation Sans', sans-serif",
  Verdana:"Verdana, 'DejaVu Sans', sans-serif",Georgia:"Georgia, 'Liberation Serif', serif",
  "Trebuchet MS":"'Trebuchet MS', 'Trebuchet', sans-serif",
  Mono:"'Cascadia Mono', 'DejaVu Sans Mono', monospace"
 };
 const base={font:"system",size:18,auto:true,bold:true,color:"#ffffff",opacity:100,
   background:"#080e17",boxOpacity:92,bottom:15,edge:"none"};
 const effects={
  none:"none",shadow:"0 .07em .16em #000,0 .025em .05em #000",
  outline:"-1px -1px #000,1px -1px #000,-1px 1px #000,1px 1px #000,0 1px 2px #000"
 };
 function normalize(raw){
  const a=raw&&typeof raw==="object"?raw:{};
  const n=(k,min,max)=>Number.isFinite(a[k])?Math.round(Math.min(max,Math.max(min,a[k]))):base[k];
  const flag=k=>typeof a[k]==="boolean"?a[k]:base[k];
  const hex=k=>typeof a[k]==="string"&&/^#[0-9a-f]{6}$/i.test(a[k])?a[k].toLowerCase():base[k];
  const one=(k,options)=>typeof a[k]==="string"&&Object.hasOwn(options,a[k])?a[k]:base[k];
  return {font:one("font",fonts),size:n("size",10,44),auto:flag("auto"),bold:flag("bold"),
   color:hex("color"),opacity:n("opacity",10,100),background:hex("background"),
   boxOpacity:n("boxOpacity",0,100),bottom:n("bottom",0,55),edge:one("edge",effects)}
 }
 const alpha=p=>Math.round(p*255/100).toString(16).padStart(2,"0");
 function apply(line,box,ink,value,autoSize="1em"){
  const a=normalize(value);
  Object.assign(line.style,{fontFamily:fonts[a.font],fontSize:a.auto?autoSize:a.size+"pt",
   fontWeight:a.bold?"650":"400",lineHeight:"1.42"});
  Object.assign(box.style,{backgroundColor:a.background+alpha(a.boxOpacity),padding:".06em .35em",
   borderRadius:".2em",boxDecorationBreak:"clone",webkitBoxDecorationBreak:"clone"});
  Object.assign(ink.style,{color:a.color,opacity:String(a.opacity/100),textShadow:effects[a.edge]})
 }
 // Wrap whole words first. Only shrink oversized multi-line cues when the
 // visible area would clip them, keeping the requested point size in settings.
 function fit(line,value,height,automatic){
  if(!height||line.hidden||!line.textContent)return;
  const px=value.auto?automatic:value.size*4/3;
  const limit=height*(.98-value.bottom/100);
  line.style.fontSize=px+"px";
  if(line.scrollHeight<=limit||px<=10)return;
  let lo=9,hi=Math.ceil(px);
  while(hi-lo>1){
   const mid=(lo+hi)>>1;
   line.style.fontSize=mid+"px";
   if(line.scrollHeight<=limit)lo=mid;else hi=mid
  }
  line.style.fontSize=lo+"px"
 }
 function editor(root,value,t,change,{position=true}={}){
  const d=root.ownerDocument||document,refs={},outputs={};
  let a=normalize(value);
  root.replaceChildren();
  const add=(parent,tag,cls,text)=>{
   const el=d.createElement(tag);if(cls)el.className=cls;
   if(text!==undefined)el.textContent=text;
   parent.append(el);return el
  };
  const form=add(root,"div","hh-editor");
  const scene=add(form,"div","hh-scene");
  add(scene,"div","hh-ridge");
  const line=add(scene,"div","hh-sample"),box=add(line,"span"),ink=add(box,"span","",t("The night is ours.","Gece bizim."));
  const presets=add(form,"div","hh-presets");
  const button=(row,label,fn)=>{
   const b=add(row,"button","",label);b.type="button";b.onclick=fn;return b
  };
  button(presets,t("Cinema","Sinema"),()=>update({...base,font:"Georgia",edge:"outline",boxOpacity:0,bottom:10},true));
  button(presets,t("High contrast","Yüksek kontrast"),()=>update({...base,color:"#ffe769",background:"#000000",boxOpacity:100,edge:"shadow"},true));
  button(presets,t("Reset","Sıfırla"),()=>update(base,true)).className="hh-reset";
  const pair=()=>add(form,"div","hh-pair");
  function input(parent,key,type,label){
   const e=refs[key]=add(parent,type==="select"?"select":"input");
   e.dataset.hh=key;e.setAttribute("aria-label",label);
   if(type!=="select")e.type=type;
   const val=()=>type==="range"?Number(e.value):type==="checkbox"?e.checked:e.value;
   const edit=commit=>update({[key]:val(),...(key==="size"?{auto:false}:{})},commit);
   if(type==="range"||type==="color")e.oninput=()=>edit(false);
   e.onchange=()=>edit(true);
   return e
  }
  function select(row,key,title,options){
   const wrap=add(row,"label","hh-select");
   add(wrap,"span","",title);
   const el=input(wrap,key,"select",title);
   for(const [id,label] of options)add(el,"option","",label).value=id
  }
  function check(row,key,title){
   const label=add(row,"label","hh-flag");
   input(label,key,"checkbox",title);add(label,"span","",title)
  }
  function range(row,key,title,min,max,unit){
   const wrap=add(row,"label","hh-range"),head=add(wrap,"span","hh-label");
   add(head,"span","",title);const out=add(head,"output");
   outputs[key]=v=>{out.textContent=key==="size"&&a.auto?t("Adaptive","Otomatik"):v+unit};
   Object.assign(input(wrap,key,"range",title),{min,max,step:1})
  }
  function paint(row,key,title,opacity){
   const col=add(row,"div","hh-col");
   const swatch=add(col,"label","hh-swatch");
   input(swatch,key,"color",title);
   const label=add(swatch,"span");
   add(label,"strong","",title);
   const out=add(label,"output");outputs[key]=v=>{out.textContent=v.toUpperCase()};
   range(col,opacity,t("Opacity","Opaklık"),key==="color"?10:0,100,"%");
   refs[opacity].setAttribute("aria-label",title+" · "+t("Opacity","Opaklık"))
  }
  const fontRow=pair();
  select(fontRow,"font",t("Font","Yazı tipi"),Object.keys(fonts).map(f=>[f,f==="system"?t("System","Sistem"):f]));
  select(fontRow,"edge",t("Text edge","Kenar efekti"),[["none",t("None","Yok")],["shadow",t("Shadow","Gölge")],["outline",t("Outline","Kontur")]]);
  const sizes=add(form,"div","hh-sizes");
  range(sizes,"size",t("Size","Punto"),10,44," pt");
  check(sizes,"auto",t("Auto","Oto"));check(sizes,"bold",t("Bold","Kalın"));
  const colors=pair();
  paint(colors,"color",t("Text","Yazı"),"opacity");
  paint(colors,"background",t("Background","Arka plan"),"boxOpacity");
  if(position)range(form,"bottom",t("Distance from bottom","Alttan uzaklık"),0,55,"%");
  function draw(){
   for(const [k,e] of Object.entries(refs)){
    if(e.type==="checkbox")e.checked=a[k];else if(e.value!==String(a[k]))e.value=a[k];
    outputs[k]?.(a[k])
   }
   apply(line,box,ink,a,"17px");
   line.style.bottom=(position?a.bottom:15)+"%";
   if(!a.auto){
    const sample=Math.round(a.size*.92);
    line.style.fontSize=sample+"px";
    const scale=Math.min(1,line.clientWidth/Math.max(1,line.scrollWidth),
      (scene.clientHeight*(1-(position?a.bottom:15)/100))/Math.max(1,line.scrollHeight));
    if(scale<1&&scale>0)line.style.fontSize=Math.floor(sample*scale)+"px"
   }
  }
  function update(patch,commit){
   a=normalize({...a,...patch});draw();change({...a},commit)
  }
  draw();
  return {set(value){a=normalize(value);draw()}}
 }
 return {normalize,apply,fit,editor}
})();

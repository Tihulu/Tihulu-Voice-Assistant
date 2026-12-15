// SPDX-License-Identifier: AGPL-3.0-only
// Only an explicit generation request may send studio text to a model.
"use strict";
const maker={draft:null,bound:undefined,tab:"source",page:0,theme:"ink",ticket:null,busy:false,
             sources:[],intent:"",hub:null,serial:0,pollTimer:null,files:[],review:false,ready:false};
const ports={jan:1337,ollama:11434,lm:1234,local:0};
const remoteHosts={chatgpt:"OpenAI · ChatGPT",openai:"OpenAI API",gemini:"Google Gemini API",
  "google-account":"Google Cloud · Gemini",claude:"Claude API","claude-account":"Claude Console",
  deepseek:"DeepSeek API",router:"OpenRouter","router-account":"OpenRouter"};
const loginTypes=["chatgpt","google-account","claude-account","router-account"];
function makeStatus(msg="",error=false){
 const n=$("makeStatus");n.hidden=!msg;n.textContent=msg;n.className=error?"bad":""
}
function protect(fn){
 return async(...args)=>{try{return await fn(...args)}catch(e){makeStatus(e.message||String(e),true)}}
}
function hook(id,fn){$(id).onclick=protect(fn)}
function controlButton(parent,label,fn,cls="outline"){
 return button(parent,label,protect(fn),cls)
}
function modelKind(){return val("makeProvider")}
function providerArgs(){
 const p=modelKind();
 const args={provider:p in ports?"local":p,model:val("makeModel").trim()};
 if(p==="managed")args.port=maker.hub?.runtime?.port||0;
 if(p in ports)args.port=Number(val("makePort"));
 if(p==="chatgpt")args.profile=val("profile");
 if(p==="google-account")args.project=val("googleProject").trim();
 if(p in ports||p in remoteHosts&&!loginTypes.includes(p))args.key=val("makeKey").trim();
 return args
}
function refreshCount(){
 const text=val("docSource");
 set("sourceMeta",text.length.toLocaleString()+" / 90 000 "+tr("characters","karakter")+
    (text.length>90000?tr(" · shorten this selection"," · seçimi kısalt"):""));
 $("createDoc").disabled=maker.busy||!text.trim()||text.length>90000;
}
function replaceSource(source,title){
 $("docSource").value=source;$("docTitle").value=title||"";refreshCount();showPanel("source")
}
function snapshotText(){
 return visibleRows().map(r=>(session?.source==="mic"?"["+clock(r.start)+"] ":"")+
           (r.kind==="mark"?"★ ":"")+r.text).join("\n")
}
function sourceArgs(){
 return {title:val("docTitle"),source:val("docSource"),web:maker.sources.filter(x=>x.on).map(x=>x.item),guidance:modelKind()==="offline"?"":val("instructions")}
}
function resetModel(){
 maker.serial++;$("makeModel").value="";$("catalog").replaceChildren();
 $("modelScan").disabled=false;
}
function showAccess(){
 const p=modelKind(),a=maker.hub?.accounts,r=maker.hub?.runtime;
 if(!a||!r)return;
 const useAccount=loginTypes.includes(p);
 $("accountLine").hidden=!useAccount;
 $("accountSelect").hidden=$("usageLink").hidden=p!=="chatgpt";
 $("routerLink").hidden=p!=="router-account";
 $("googleSetup").hidden=p!=="google-account";
 $("claudeSetup").hidden=p!=="claude-account";
 $("projectLine").hidden=p!=="google-account";
 if(useAccount){
  const profile=a.profiles.find(user=>user.id===val("profile"));
  const waiting=a.pending.includes(p),linked=p==="chatgpt"?profile?.active:p==="router-account"?a.router:a.cli.includes(p);
  const tool=p==="google-account"?"gcloud":p==="claude-account"?"ant":"";
  const missing=tool&&!a.tools[p];
  set("connectAccount",p==="chatgpt"?"Continue with ChatGPT":linked?tr("Reconnect","Yeniden bağlan"):tr("Connect account","Hesabı bağla"));
  $("connectAccount").disabled=waiting||!!missing;
  $("disconnectAccount").hidden=!linked;
  const state=missing?tr("Install ","Önce şu aracı kur ")+tool+tr(" or use an API key."," veya API anahtarı kullan."):
      waiting?tr("Complete sign-in in your browser.","Tarayıcıdaki girişi tamamla."):
      a.errors[p]||(linked?(p==="chatgpt"&&!profile.plan?tr("Grant plan usage to continue.","Devam etmek için plan kullanımına izin ver."):
                 tr("Connected","Bağlandı")):tr("Disconnected","Bağlı değil"));
  set("accountStatus",state)
 }
 $("modelRunner").hidden=p!=="managed";
 if(p==="managed"){
  if(r.running)$("runner").value=r.kind;
  $("runner").disabled=r.running;
  $("ggufField").hidden=r.running||val("runner")!=="gguf";
  set("runModel",r.running?tr("Stop managed server","Sunucuyu durdur"):tr("Start local server","Yerel sunucuyu başlat"));
  $("runModel").disabled=!r.running&&!r.installed[val("runner")];
  const exe=val("runner")==="gguf"?"llama-server":"ollama";
  set("providerHint",r.running?tr("Started on 127.0.0.1:","127.0.0.1 üzerinde başlatıldı · ")+r.port+
    tr(". List models after loading finishes.",". Yükleme bitince modelleri listele."):
    !r.installed[val("runner")]?tr("Missing executable · ","Kurulu değil · ")+exe:
    tr("Starts your installed runtime on loopback. Use trusted model files only.","Kurulu çalıştırıcıyı yerelde başlatır. Yalnız güvendiğin model dosyalarını kullan."))
 }
}
async function loadAccess(){
 const old=maker.hub?.accounts, next=await api("connections");
 maker.hub=next;
 const a=next.accounts;
 let profile=val("profile");
 if(old?.pending.includes("chatgpt")&&!a.pending.includes("chatgpt")&&!a.errors.chatgpt){
   profile=a.profiles.find(x=>!old.profiles.some(y=>y.id===x.id))?.id||profile;
   if(modelKind()==="chatgpt")resetModel()
 }
 if(!old)profile=a.profiles.find(x=>x.active)?.id||a.profiles[0]?.id||"";
 $("profile").replaceChildren(...a.profiles.map(x=>new Option(x.label,x.id)),
    new Option(tr("Add account","Hesap ekle"),""));
 $("profile").value=profile;
 showAccess();clearTimeout(maker.pollTimer);
 if(a.pending.length&&$("creator").open)maker.pollTimer=setTimeout(protect(loadAccess),1500)
}
function setProvider(initial=false){
 const p=modelKind(),remote=p in remoteHosts,offline=p==="offline",account=loginTypes.includes(p);
 $("apiSwitch").hidden=!["openai","chatgpt"].includes(p);
 set("apiSwitch",p==="openai"?tr("Use ChatGPT login","ChatGPT ile giriş yap"):tr("Use an OpenAI API key","OpenAI API anahtarı kullan"));
 resetModel();$("makeKey").value="";
 $("portLine").hidden=!(p in ports);
 $("keyLine").hidden=offline||account||p==="managed";
 $("modelLine").hidden=offline;
 $("modelScan").hidden=p==="google-account";
 $("instructionsLine").hidden=offline;
 $("makeLang").disabled=$("makeMode").disabled=offline;
 if(p in ports){
  $("makePort").value=ports[p]||Number(val("port"));
  if(initial&&Number(val("makePort"))===Number(val("port")))$("makeModel").value=val("model")
 }
 $("cloudBadge").classList.toggle("remote",remote);
 set("cloudBadge",remote?tr("External","Harici"):offline?tr("Offline","Çevrimdışı"):tr("Local","Yerel"));
 const hints={
  offline:tr("Selects original sentences. No AI, translation or network.","Özgün cümleleri seçer. Model, çeviri veya ağ bağlantısı kullanmaz."),
  chatgpt:tr("Eligible requests use your ChatGPT plan or credits.","Uygun istekler ChatGPT planını veya kredilerini kullanır."),
  "google-account":tr("Uses gcloud OAuth with a billed Vertex AI project and a model available globally.",
     "gcloud OAuth kullanır. Faturalandırması açık Vertex AI projesi ve global bölgede kullanılabilir model gerekir."),
  "claude-account":tr("Uses the Anthropic ant CLI and your Claude Console workspace billing.",
     "Anthropic ant aracıyla Claude Console çalışma alanını ve onun faturalandırmasını kullanır."),
  "router-account":tr("OpenRouter OAuth creates a key. Pick a model such as deepseek/… . OpenRouter and its provider receive the text and OpenRouter bills you.",
     "OpenRouter OAuth bir anahtar oluşturur. deepseek/… gibi bir model seç. Metin OpenRouter ve model sağlayıcısına gider. Ücreti OpenRouter alır."),
  router:tr("OpenRouter routes the text to the selected provider.","OpenRouter metni seçilen sağlayıcıya aktarır.")
 };
 set("providerHint",hints[p]||(remote?tr("API calls may incur charges. The key stays in this window.",
  "API istekleri ücretli olabilir. Anahtar bu pencerede tutulur."):
  tr("Key optional. Check whether your server relays data.","Anahtar isteğe bağlı. Sunucunun verileri dışarı aktarıp aktarmadığını kontrol et.")));
 set("sendInfo",offline?tr("The original text stays on this computer.","Kaynak metin bu bilgisayarda kalır."):
  tr("Review your source before sending. Only the title, visible source, instructions and writing options are used. No audio.",
  "Göndermeden önce metni incele. Yalnızca başlık, bu alandaki metin, istekler ve yazım ayarları kullanılır. Ses gönderilmez."));
 showAccess()
}
async function scanCatalog(){
 const rev=++maker.serial;
 $("modelScan").disabled=true;
 makeStatus(tr("Looking for models…","Modeller aranıyor…"));
 try{
  const result=await api("catalog",providerArgs());
  if(rev!==maker.serial)return;
  $("catalog").replaceChildren(...result.map(m=>new Option(m.label,m.id)));
  if(!result.some(m=>m.id===val("makeModel")))$("makeModel").value="";
  if(result.length===1)$("makeModel").value=result[0].id;
  makeStatus(result.length+tr(" models. Choose a text model in the model field."," model bulundu. Model alanından bir metin modeli seç."));
  $("makeModel").focus();
  if($("makeModel").showPicker)try{$("makeModel").showPicker()}catch{}
 }finally{if(rev===maker.serial)$("modelScan").disabled=false}
}
async function connectAccount(){
 const p=modelKind();
 if(!confirm(tr("Open the sign-in flow and save this connection on this device for ","Girişi açıp bağlantıyı bu bilgisayara kaydetmek istiyor musun?\n")+
            remoteHosts[p]+"?"))return;
 await api("link",{provider:p,profile:p==="chatgpt"?val("profile"):""});
 resetModel();await loadAccess()
}
async function endAccount(){
 const p=modelKind();
 if(!confirm(tr("Sign out of this Hex Helper connection?","Bu Hex Helper bağlantısından çıkış yapılsın mı?")))return;
 const result=await api("unlink",{provider:p,profile:val("profile")});
 resetModel();await loadAccess();
 if(!result.revoked)makeStatus(tr("Disconnected in the app. Revoke the grant or key in your provider settings.",
   "Uygulamadaki bağlantı kesildi. Sağlayıcı ayarlarından anahtarı veya izni de iptal et."),true)
}
async function runModel(){
 resetModel();
 const r=maker.hub.runtime;
 if(r.running){
  if(!confirm(tr("Stop the server started by Hex Helper?","Hex Helper’ın başlattığı sunucu durdurulsun mu?")))return;
  await api("runtime-stop")
 }else{
  await api("runtime-start",{kind:val("runner"),path:val("modelFile"),compute:val("modelCompute")});
  if(val("runner")==="gguf")$("makeModel").value="hex-helper"
 }
 await loadAccess()
}
function saveSourceComments(){
 const remote=modelKind() in remoteHosts;
 return remote?tr("Your provider may store data and charge for these calls.","Sağlayıcı verileri saklayabilir ve ücret alabilir."):
   tr("The local server may forward data.","Yerel sunucu veriyi dışarı aktarabilir.")
}
function lockMaker(value){
 maker.busy=value;$("makeFields").disabled=value;
 $("createDoc").hidden=value;$("cancelDoc").hidden=!value;
 for(const id of ["searchWeb","researchQuery","researchEngine","docSource","docTitle","instructions","useRows","appendNote","useDemo","loadDoc","redact"])$(id).disabled=value;
 refreshCount()
}
async function generate(){
 if(maker.busy)return;
 if(maker.tab!=="source"){showPanel("source");makeStatus(tr("Review the source and generate again.","Kaynağı kontrol et, sonra yeniden oluştur."));return}
 const kind=modelKind(),opts=providerArgs();
 if(kind!=="offline"&&!opts.model)throw Error(tr("Choose a model first.","Önce bir model seç."));
 if(maker.draft&&!confirm(tr("Replace the current draft when ready?","Yeni sonuç hazır olduğunda mevcut taslak değiştirilsin mi?")))return;
 const input=sourceArgs();
 const src=await api("prepare",input);
 if(kind!==modelKind()||JSON.stringify(input)!==JSON.stringify(sourceArgs())||
    JSON.stringify(opts)!==JSON.stringify(providerArgs())||maker.busy||!$("creator").open)return;
 const remote=kind in remoteHosts;
 const total=src.source.length+(src.web||[]).reduce((n,x)=>n+x.title.length+x.text.length,0);
 const target=remote?remoteHosts[kind]:"127.0.0.1:"+opts.port;
 if(kind!=="offline"&&!confirm(tr("Send the reviewed text to ","İncelenen metin şuraya gönderilsin mi?\n")+
   target+" · "+opts.model+"\n"+total+tr(" source characters · "," kaynak karakteri · ")+
   src.calls+tr(" requests\n"," istek\n")+saveSourceComments()))return;
 lockMaker(true);makeStatus(tr("Preparing…","Hazırlanıyor…"));
 try{
  const result=await api("compose",{...opts,...src,size:Number(val("makeSize")),lang:val("makeLang"),
     mode:val("makeMode"),allowCloud:remote});
  maker.ticket=result.ticket;
  while(maker.ticket===result.ticket){
   await new Promise(resolve=>setTimeout(resolve,kind==="offline"?75:650));
   if(maker.ticket!==result.ticket)return;
   const state=await api("production",result);
   if(maker.ticket!==result.ticket)return;
   if(state.state==="running"){
    makeStatus(tr("Preparing draft","Taslak hazırlanıyor")+" · "+Math.max(1,state.step)+" / "+state.total);
    continue
   }
   if(state.state==="error")throw Error(state.message);
   if(state.state==="ready"){
    if(state.unstructured){
      maker.draft={title:src.title||tr("Model notes","Model notları"),summary:state.unstructured.slice(0,800),
        sections:[],web:src.web||[],lang:val("makeLang"),actions:[],sources:src.source.split("\n")};
      const chunks=state.unstructured.match(/[\s\S]{1,3600}/g)||[];
      maker.draft.sections=chunks.slice(0,14).map((t,i)=>({title:tr("Section ","Bölüm ")+(i+1),body:t,points:[],notes:"",refs:[]}));
      maker.raw=state.unstructured;
      makeStatus(tr("The model returned plain text. Review and edit the sections. The full response is available below.",
        "Model düz metin döndürdü. Bölümleri gözden geçir ve düzenle. Tam yanıt aşağıda."),true)
    }else{
     maker.draft=state.draft;maker.raw="";
     makeStatus(kind==="offline"?tr("Sentence selection ready. Edit before sharing.","Cümle seçkisi hazır. Paylaşmadan önce düzenleyebilirsin."):
        tr("Draft ready. Verify the claims against source excerpts.","Taslak hazır. İddiaları kaynak satırlarıyla karşılaştır."))
    }
    maker.page=0;maker.files=[];showPanel(maker.intent==="web"?"save":maker.intent||"brief");
   }
   break
  }
 }finally{maker.ticket=null;lockMaker(false)}
}
async function stopGeneration(){
 const ticket=maker.ticket;
 if(!ticket)return;
 maker.ticket=null;
 await api("production",{ticket,cancel:true});
 makeStatus(tr("No further requests will be made. A running request may still complete.",
  "Yeni istek gönderilmeyecek. Başlamış istek yine de tamamlanabilir."))
}

function showPanel(name){
 const d=maker.draft;
 if(!d)name="source";
 maker.tab=name;
 for(const n of ["source","brief","report","slides","edit","save"]){
  const btn=$(n+"Tab");btn.disabled=n!=="source"&&!d;
  btn.classList.toggle("on",n===name);
  btn.setAttribute("aria-pressed",n===name?"true":"false")
 }
 $("sourceView").hidden=name!=="source";$("draftView").hidden=name==="source";
 $("makeBody").scrollTop=0;
 const body=$("draftView");body.replaceChildren();
 if(name==="source")return;
 if(name==="edit"){editDraft(body,d);return}
 if(name==="slides"){deckPreview(body,d);return}
 if(name==="save"){savePanel(body,d);return}
 const paper=el("article",null,"reportPage");
 paper.append(el("small",name==="report"?tr("REPORT","RAPOR"):tr("BRIEF","ÖZET")),
  el("h1",d.title),el("p",d.summary,"lead"));
 if(name==="report")for(const [i,s] of d.sections.entries()){
  paper.append(el("h2",String(i+1).padStart(2,"0")+"   "+s.title));
  if(s.body)paper.append(el("p",s.body));
  const bullets=el("ul");
  for(const item of s.points)if(!s.body.includes(item.replace(/…$/,"")))bullets.append(el("li",item));
  if(bullets.childElementCount)paper.append(bullets);
  if(s.refs.length){
   const list=el("details",null,"citations");
   list.append(el("summary",tr("Source passages","Kaynak satırları")+"   "+s.refs.map(i=>"["+i+"]").join(" ")));
   for(const id of s.refs)list.append(el("p","["+id+"] "+d.sources[id-1]));
   paper.append(list)
  }
  for(const id of s.webRefs||[])if(d.web?.[id-1])paper.append(sourceLink(d.web[id-1],id))
 }
 if(d.web?.length){
  paper.append(el("h2",tr("Web sources","İnternet kaynakları")));
  d.web.forEach((v,i)=>paper.append(sourceLink(v,i+1)))
 }
 if(d.actions.length){
  paper.append(el("h2",tr("Next steps","Sonraki adımlar")));
  const tasks=el("ul",null,"checkList");
  for(const a of d.actions)tasks.append(el("li",a));
  paper.append(tasks)
 }
 if(maker.raw){
  const more=el("details");more.append(el("summary",tr("Full response","Tam yanıt")),el("pre",maker.raw));paper.append(more)
 }
 if(name==="brief"){
  const row=el("div",null,"flexLine rowActions");
  controlButton(row,tr("Copy brief","Özeti kopyala"),()=>clipboard(d.summary),"outline");
  controlButton(row,tr("View report","Raporu gör"),()=>showPanel("report"),"outline");
  controlButton(row,tr("Present","Sunumu aç"),()=>showPanel("slides"),"primary");
  paper.append(row)
 }
 body.append(paper)
}
function chapters(d){
 const pages=[{title:d.title,body:d.summary,points:[],notes:"",refs:[]}];
 const parts=[...d.sections];
 if(d.actions.length)parts.push({title:tr("Next steps","Sonraki adımlar"),points:d.actions,notes:"",refs:[]});
 for(const s of parts){
  const lines=s.points.length?s.points:[s.body];
  for(let n=0;n<lines.length;n+=4)pages.push({...s,points:lines.slice(n,n+4),
   title:s.title+(lines.length>4?" · "+(1+n/4):"")})
 }
 return pages
}
function deckPreview(body,d){
 const deck=chapters(d);
 maker.page=Math.min(maker.page,deck.length-1);
 const viewer=el("div",null,"deckViewer");
 const frame=el("div",null,"previewFrame"),toolbar=el("div",null,"flexLine deckControls"),
   label=el("b"),notes=el("div",null,"talkingPoints");
 const go=dir=>{maker.page=Math.max(0,Math.min(deck.length-1,maker.page+dir));drawSlide()};
 const prev=controlButton(toolbar,"←",()=>go(-1));toolbar.append(label);
 const next=controlButton(toolbar,"→",()=>go(1));
 toolbar.append(el("div",null,"spacer"));
 controlButton(toolbar,tr("Theme","Tema"),()=>{maker.theme=maker.theme==="ink"?"paper":"ink";drawSlide()});
 controlButton(toolbar,tr("Full screen","Tam ekran"),async()=>{
  if(document.fullscreenElement)await document.exitFullscreen();
  else if(viewer.requestFullscreen)await viewer.requestFullscreen();
  else throw Error(tr("Use browser full screen.","Tarayıcı tam ekranını kullan."))
 },"primary");
 function drawSlide(){
   const p=deck[maker.page],cover=!maker.page;
   label.textContent=(maker.page+1)+" / "+deck.length;
   prev.disabled=cover;next.disabled=maker.page===deck.length-1;
   frame.className="previewFrame "+maker.theme+(cover?" cover":"");
   const head=el("div",null,"previewHead");
   head.append(el("b","HEX HELPER     /     JARVIS"),el("span",label.textContent));
   const pageTitle=el("h1",p.title);
   frame.replaceChildren(head,pageTitle);
   if(cover){
    const abstract=el("p",p.body);
    const wave=el("div",null,"soundGlyph");
    for(let i=0;i<27;i++)wave.append(el("b",null,"meter"+(1+Math.round(8*Math.abs(Math.sin(i*1.1))*Math.sin(i*Math.PI/26)))));
    frame.append(abstract,wave)
   }else{
    const list=el("ol");
    p.points.forEach((v,i)=>{const li=el("li");li.append(el("b",String(i+1).padStart(2,"0")),el("span",v));list.append(li)});
    frame.append(list)
   }
   frame.append(el("small",p.refs.map(n=>"["+n+"]").join(" ")));
   notes.replaceChildren(el("h2",tr("Speaker notes","Konuşmacı notları")),
      el("p",p.notes||p.body||p.points.join("\n")))
 }
 viewer.tabIndex=0;
 viewer.onkeydown=ev=>{
  if(["ArrowLeft","ArrowRight"].includes(ev.key)){ev.preventDefault();go(ev.key==="ArrowLeft"?-1:1)}
 };
 viewer.append(frame,toolbar);body.append(viewer,notes,
    el("p",tr("Outline preview. Long slide text is shortened in PowerPoint. The full text stays in the speaker notes.",
      "Taslak önizlemesi. PowerPoint’te uzun metinler kısaltılır. Tam metin konuşmacı notlarına eklenir."),"fineprint"));
 drawSlide();viewer.focus()
}
function editorField(parent,title,value,fn,lines,limit){
 const label=el("label",title),input=el(lines?"textarea":"input");
 input.value=value;if(lines)input.rows=lines;input.maxLength=limit;
 input.oninput=()=>fn(input.value);
 label.append(input);parent.append(label);return input
}
function editDraft(body,d){
 const wrap=el("div",null,"editor");
 const many=t=>t.split("\n").map(x=>x.trim()).filter(Boolean);
 editorField(wrap,tr("Title","Başlık"),d.title,v=>d.title=v,0,180);
 editorField(wrap,tr("Brief","Özet"),d.summary,v=>d.summary=v,4,4000);
 for(const [i,s] of d.sections.entries()){
  const block=el("section",null,"editBlock"),head=el("div",null,"flexLine");
  head.append(el("b",tr("Section ","Bölüm ")+(i+1)),el("div",null,"spacer"));
  function move(n){[d.sections[i],d.sections[n]]=[d.sections[n],d.sections[i]];redraw(n)}
  controlButton(head,"↑",()=>move(i-1),"").disabled=!i;
  controlButton(head,"↓",()=>move(i+1),"").disabled=i===d.sections.length-1;
  controlButton(head,tr("Remove","Sil"),()=>{
   if(confirm(tr("Remove this section?","Bu bölüm silinsin mi?"))){d.sections.splice(i,1);redraw(Math.max(i-1,0))}
  },"").disabled=d.sections.length<2;
  block.append(head);
  editorField(block,tr("Heading","Bölüm başlığı"),s.title,v=>s.title=v,0,160);
  editorField(block,tr("Report paragraph","Rapor paragrafı"),s.body,v=>s.body=v,4,4000);
  editorField(block,tr("Slide points · one per line, up to 6","Slayt maddeleri · her satıra bir, en fazla 6"),
    s.points.join("\n"),v=>s.points=many(v),4,2705);
  editorField(block,tr("Speaker notes","Konuşmacı notları"),s.notes,v=>s.notes=v,3,2400);
  editorField(block,tr("Study question","Çalışma sorusu"),s.question||"",v=>s.question=v,2,400);
  editorField(block,tr("Answer","Yanıt"),s.answer||"",v=>s.answer=v,3,1100);
  if(d.web?.length)editorField(block,tr("Web source numbers","İnternet kaynak numaraları"),(s.webRefs||[]).join(", "),v=>s.webRefs=[...new Set((v.match(/\d+/g)||[]).map(Number).filter(n=>n>0&&n<=d.web.length))],0,70);
  const refField=editorField(block,tr("Source numbers","Kaynak numaraları"),s.refs.join(", "),v=>{
    s.refs=[...new Set((v.match(/\d+/g)||[]).map(Number).filter(n=>n>0&&n<=d.sources.length))].slice(0,12)
  },0,120);
  refField.onchange=()=>refField.value=s.refs.join(", ");
  wrap.append(block)
 }
 function redraw(n){
  showPanel("edit");$$("#draftView .editBlock")[n]?.scrollIntoView({block:"start"})
 }
 controlButton(wrap,tr("+ Add section","+ Bölüm ekle"),()=>{
  d.sections.push({title:"",body:"",points:[],notes:"",refs:[]});redraw(d.sections.length-1)
 }).disabled=d.sections.length>=14;
 editorField(wrap,tr("Next steps · one per line","Sonraki adımlar · her satıra bir"),d.actions.join("\n"),v=>d.actions=many(v),4,16800);
 const refs=el("details");
 refs.append(el("summary",tr("All source passages","Tüm kaynak satırları")),
    el("pre",d.sources.map((v,i)=>"["+(i+1)+"] "+v).join("\n")));
 wrap.append(refs);
 controlButton(wrap,tr("Review changes","Değişiklikleri incele"),async()=>{
   maker.draft=await api("draft",{draft:d});showPanel("report")
 },"primary full");
 body.append(wrap)
}
function savePanel(body,d){
 const box=el("section",null,"exports");
 box.append(el("h2",tr("Save a copy","Kopyayı kaydet")));
 const list=[["slides","PowerPoint · PPTX"],["report","Word · DOCX"],["web",tr("Interactive lesson · HTML","İnteraktif anlatım · HTML")],
  ["brief",tr("Brief · TXT","Özet · TXT")],["markdown","Markdown · MD"],["handoff","OpenCode · MD"],
  ["draft",tr("Editable draft · JSON","Düzenlenebilir taslak · JSON")]];
 const kind=field(box,tr("File type","Dosya türü"),maker.output||"slides",list);
 const theme=field(box,tr("Slide theme","Sunum teması"),maker.theme,[["ink",tr("Night · mint","Gece · nane")],["paper",tr("Paper · blue","Kâğıt · mavi")]]);
 const append=el("label",null,"flexLine");const cb=el("input");cb.type="checkbox";
 append.append(cb,el("span",tr("Append cited source excerpts","Atıf yapılan kaynak satırlarını sona ekle")));box.append(append);
 const name=field(box,tr("File name","Dosya adı"),d.title);
 const folder=field(box,tr("Destination","Hedef klasör"),maker.folder||folderOfSession());
 controlButton(box,tr("Browse folders","Klasör seç"),()=>choose("directory",folder.value,p=>folder.value=p),"outline");
 const hint=el("p",null,"fineprint");box.append(hint);
 const update=()=>{
  maker.output=kind.value;
  theme.parentElement.hidden=kind.value!=="slides";
  append.hidden=!["report","markdown","web"].includes(kind.value);
  hint.textContent=kind.value==="draft"?tr("Includes all source text. Reopen this JSON via Open.",
    "Tüm kaynak metni içerir. JSON dosyasını Aç düğmesiyle tekrar yükleyebilirsin."):
   kind.value==="handoff"?tr("Saves a development brief. OpenCode is never launched automatically.",
    "Görev dosyası kaydedilir. OpenCode kendiliğinden çalışmaz."):
   kind.value==="web"?tr("Standalone lesson, source links, local narration, study cards and print view.","Tek dosyada anlatım, kaynaklar, yerel seslendirme, soru kartları ve yazdırma görünümü."):
   kind.value==="slides"?tr("Editable text and speaker notes. The original transcript stays unchanged.",
    "Düzenlenebilir metinler ve konuşmacı notları içerir. Asıl transkript değişmez."):
   tr("Creates a new file without overwriting existing copies.","Var olan dosyaları koruyarak yeni kopya oluşturur.")
 };
 update();kind.onchange=update;theme.onchange=()=>maker.theme=theme.value;
 const save=controlButton(box,tr("Save file","Dosyayı kaydet"),async()=>{
  save.disabled=true;
  try{
   const r=await api("publish-file",{draft:d,format:kind.value,theme:theme.value,name:name.value,
                folder:folder.value,evidence:!append.hidden&&cb.checked});
   maker.folder=folder.value;maker.files.unshift(r.path);makeStatus(tr("Saved · ","Kaydedildi · ")+r.path);renderFiles()
  }finally{save.disabled=false}
 },"primary full");
 const files=el("div",null,"savedFiles");box.append(files);
 function renderFiles(){
  files.replaceChildren();
  for(const path of maker.files){
   controlButton(files,"↗   "+path,()=>api("open",{folder:path.slice(0,path.lastIndexOf("/"))||"/"}),"")
  }
 }
 renderFiles();body.append(box)
}
async function addSession(){
 const box=dialog(tr("Add a session","Oturum ekle"));
 const q=field(box,tr("Title or phrase","Başlık veya ifade"),"");
 const list=el("div",null,"files");box.append(list);
 let req=0;
 const load=async(offset=0)=>{
  const id=++req;
  const results=await api("list",{query:q.value,offset});
  if(req!==id)return;
  list.replaceChildren();
  if(offset)button(list,tr("Previous","Önceki"),()=>load(offset-100));
  if(!results.length)list.append(el("p",tr("No matches","Sonuç yok")));
  for(const item of results){
   const label=item.title+" · "+labelDate(item.created);
   button(list,label,async()=>{
    const rows=[];let cursor=0;
    for(;;){
     const page=await api("read",{id:item.id,after:cursor});
     for(const row of page.rows){
      cursor=row.seq;
      rows.push((item.source==="mic"?"["+clock(row.start)+"] ":"")+row.text)
     }
     if(!page.more)break
    }
    if(!rows.length)throw Error(tr("No text yet","Henüz metin yok"));
    if(!$("modal").open||!$("creator").open||req!==id||maker.busy)return;
    ++req;closeDialog();
    $("docSource").value=[val("docSource").trim(),[label,...rows].join("\n")].filter(Boolean).join("\n\n");
    refreshCount();$("docSource").scrollTop=$("docSource").scrollHeight
   },"")
  }
  if(results.length===100)button(list,tr("More","Devam"),()=>load(offset+100))
 };
 let wait;
 q.oninput=()=>{clearTimeout(wait);wait=setTimeout(()=>load().catch(failure),220)};
 q.focus();await load()
}
async function loadSourceFile(){
 const file=$("sourceFile").files[0];$("sourceFile").value="";
 if(!file)return;
 if(file.size>2500000)throw Error(tr("File too large","Dosya çok büyük"));
 const data=await file.text();
 if(/\.json$/i.test(file.name)){
  const obj=JSON.parse(data);
  if(obj.version!==1)throw Error(tr("Unknown draft version","Bilinmeyen taslak sürümü"));
  if(maker.draft&&!confirm(tr("Replace the open draft?","Açık taslak değiştirilsin mi?")))return;
  maker.draft=await api("draft",{draft:obj.draft});
  maker.page=0;maker.files=[];maker.raw="";
  resetResearch(maker.draft.web||[]);replaceSource(maker.draft.sources.join("\n"),maker.draft.title);showPanel("report")
 }else{
  resetResearch([],true);replaceSource(data,file.name.replace(/\.(txt|md)$/i,""))
 }
}
async function openMaker(){
 const first=!maker.ready;
 if(first){
  const localPort=Number(val("port"));
  $("makeProvider").value=val("model")?(Object.keys(ports).find(k=>ports[k]===localPort)||"local"):"offline";
  $("makeLang").value=language;maker.ready=true;
  setProvider(true)
 }
 if(!maker.busy&&maker.bound!==view){
  if(first||!val("docSource").trim()&&!maker.draft||confirm(tr("Use the selected session instead of the current studio content?",
      "Stüdyodaki mevcut içeriğin yerine seçili oturumu yüklemek ister misin?"))){
    maker.draft=null;maker.files=[];maker.raw="";maker.folder=folderOfSession();maker.bound=view;
    resetResearch();$("instructions").value="";replaceSource(snapshotText(),session?.title||"");makeStatus()
  }
 }
 if(!$("creator").open)$("creator").showModal();
 showPanel(maker.tab);refreshCount();await loadAccess()
}
function makeBind(){
 for(const id of ["openAI","actionOpenAI"])action(id,openOpenAI);
 hook("apiSwitch",async()=>{if(maker.busy)return;$("makeProvider").value=modelKind()==="openai"?"chatgpt":"openai";setProvider();await loadAccess();focusConnector()});
 for(const [id,kind] of [["actionSlides","slides"],["actionReport","report"],["actionWeb","web"]])action(id,()=>fromAction(kind));
 hook("searchWeb",researchWeb);
 $("researchQuery").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();$("searchWeb").click()}};
 hook("make",openMaker);hook("makeFromAI",openMaker);hook("closeMaker",()=>$("creator").close());
 $("creator").addEventListener("close",()=>{clearTimeout(maker.pollTimer);$("makeKey").value="";document.body.append($("toast"))});
 for(const tab of ["source","brief","report","slides","edit","save"])hook(tab+"Tab",()=>showPanel(tab));
 $("makeProvider").onchange=protect(async()=>{makeStatus();setProvider();await loadAccess()});
 $("makePort").oninput=()=>{$("makeKey").value="";resetModel()};
 $("profile").onchange=()=>{resetModel();showAccess()};
 $("runner").onchange=showAccess;
 $("docSource").oninput=refreshCount;
 hook("modelScan",scanCatalog);hook("connectAccount",connectAccount);hook("disconnectAccount",endAccount);
 hook("findModelFile",()=>choose("gguf",setup.home,p=>$("modelFile").value=p));hook("runModel",runModel);
 hook("redact",async()=>{
  const data=await api("prepare",{...sourceArgs(),guidance:val("instructions"),mask:true});
  $("docTitle").value=data.title;$("docSource").value=data.source;$("instructions").value=data.guidance;
  refreshCount();makeStatus(tr("Check the masked text. Names, unusual numbers and other identifiers may remain.",
   "Maskelenen metni kontrol et. Adlar, alışılmadık numaralar ve başka tanımlayıcılar kalabilir."))
 });
 hook("loadDoc",()=>$("sourceFile").click());$("sourceFile").onchange=protect(loadSourceFile);
 hook("appendNote",addSession);
 hook("useRows",()=>{replaceSource(snapshotText(),session?.title||"");maker.bound=view;maker.folder=folderOfSession()});
 hook("useDemo",()=>{resetResearch([],true);replaceSource(tr(
  "We tested two microphone positions. The first recording had a strong echo.\nMoving the microphone closer reduced the echo. The second sample was easier to understand.\nNext time, repeat both trials at the same input level and save the comparison.",
  "İki farklı mikrofon konumunu denedik. İlk kayıtta güçlü bir yankı vardı.\nMikrofonu yaklaştırınca yankı azaldı. İkinci örnekte konuşma daha anlaşılırdı.\nBir sonraki denemede iki ölçümü aynı giriş seviyesinde tekrarlayıp sonuçları kaydedeceğiz."),
  tr("Microphone placement","Mikrofon konumunun etkisi"))});
 hook("createDoc",generate);hook("cancelDoc",stopGeneration)
}

function focusConnector(){
 const id=modelKind()==="openai"?"makeKey":"connectAccount";
 $(id).scrollIntoView({block:"center"});$(id).focus()
}
async function openOpenAI(){
 await openMaker();
 if(maker.busy)return;
 if(!["openai","chatgpt"].includes(modelKind())){
  $("makeProvider").value="chatgpt";setProvider()
 }
 await loadAccess();focusConnector()
}
function resetResearch(source=[],keepIntent=false){
 maker.sources=source.map(item=>({item,on:true}));if(!keepIntent)maker.intent="";
 $("researchQuery").value="";$("researchBox").open=maker.intent==="web";paintSources()
}
function sourceLink(item,i){
 const a=el("a","[W"+i+"]  "+item.title+" ↗","sourceLink");
 if(item.url?.startsWith("https://"))a.href=item.url;
 a.target="_blank";a.rel="noopener noreferrer";return a
}
function paintSources(){
 const target=$("webResults");target.replaceChildren();
 for(const [i,x] of maker.sources.entries()){
  const row=el("section"),label=el("label"),check=el("input");
  check.type="checkbox";check.checked=x.on;
  check.onchange=()=>{
   if(maker.busy||check.checked&&maker.sources.filter(s=>s.on).length>=8){
    check.checked=x.on;makeStatus(tr("Choose up to eight sources before generating.","Üretimden önce en fazla sekiz kaynak seç."),true);return
   }
   x.on=check.checked
  };
  label.append(check,el("span",tr("Use this source","Kaynağı kullan")));
  row.append(label,sourceLink(x.item,i+1),el("p",x.item.text));target.append(row)
 }
}
async function researchWeb(){
 const query=val("researchQuery").trim(),engine=val("researchEngine");
 if(!query)throw Error(tr("Enter a search term.","Arama metni yaz."));
 if(maker.busy)return;
 const params={query,engine,allowSearch:true,lang:val("makeLang")==="auto"?language:val("makeLang")};
 if(engine==="openai"){
  if(modelKind()!=="openai"||!val("makeKey")||!val("makeModel"))
   throw Error(tr("Choose OpenAI API key and a web search model first.","Önce OpenAI API anahtarı ve web aramasını destekleyen bir model seç."));
  Object.assign(params,providerArgs())
 }
 const host=engine==="wiki"?"Wikipedia":engine==="openai"?"OpenAI Web Search · API":"Crossref";
 if(!confirm(tr("Send only this search query to ","Yalnız bu sorgu şuraya gönderilsin mi?\n")+host+"\n\n"+query))return;
 const initial=maker.sources;
 $("searchWeb").disabled=true;
 try{
  makeStatus(tr("Searching…","Aranıyor…"));
  const r=await api("research",params);if(initial!==maker.sources||maker.busy)return;
  maker.sources=initial.filter(x=>x.on);
  for(const item of r.items)if(!maker.sources.some(x=>x.item.url===item.url))maker.sources.push({item,on:false});
  paintSources();makeStatus(tr("Review and select results. Only checked sources enter the draft.","Sonuçları inceleyip seç. Taslağa yalnız işaretli kaynaklar girer."))
 }finally{$("searchWeb").disabled=maker.busy}
}
async function fromAction(kind,scoped=false){
 if(maker.busy)return notify(tr("Generation in progress","Üretim sürüyor"));
 await openMaker();if(maker.busy||maker.bound!==view)return;
 let source=visibleRows();
 if(scoped&&val("scope")==="recent")source=source.slice(-15);
 if(scoped&&val("scope")==="marks"){
  const marks=source.filter(x=>x.kind==="mark");
  source=source.filter(x=>x.kind==="mark"||marks.some(m=>x.start-3000<=m.start&&m.start<=x.end+10000))
 }
 const input=source.map(r=>(session?.source==="mic"?"["+clock(r.start)+"] ":"")+(r.kind==="mark"?"★ ":"")+r.text).join("\n");
 if(input&&input!==val("docSource")&&(!val("docSource")||confirm(tr("Refresh the source from the current recording?","Kaynak metni güncel kayıttan yenilemek ister misin?"))))replaceSource(input,session?.title);
 maker.intent=maker.output=kind;showPanel("source");
 if(scoped&&val("output")&&val("output")!=="auto")$("makeLang").value=val("output");
 if(kind==="web"){
  $("makeMode").value="class";$("researchBox").open=true;
  if(!val("researchQuery"))$("researchQuery").value=val("docTitle").slice(0,120);
  $("researchQuery").focus()
 }
 makeStatus(kind==="web"?tr("Review search terms, add sources, then generate an interactive lesson.","Sorguyu kontrol et, kaynakları seç ve interaktif anlatımı oluştur."):
  (kind==="slides"?"PowerPoint":"Word")+" · "+tr("Review the selected lines and generate a draft.","Seçilen satırları incele ve taslak oluştur."))
}

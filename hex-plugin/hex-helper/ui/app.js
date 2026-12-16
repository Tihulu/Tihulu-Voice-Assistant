// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const $=id=>document.getElementById(id);
const $$=sel=>[...document.querySelectorAll(sel)];
const icons={
 captions:"M3 5h18v14H3ZM6 11h4m3 0h5M6 15h7m3 0h2",
 rewind:"M4 10a8 8 0 1 1 1 7M4 4v6h6M12 8v5l3 2",
 keys:"M2 5h20v14H2ZM6 9h1m4 0h1m4 0h1M6 12h1m4 0h1m4 0h1M8 15h8",
 stack:"M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5",
 plus:"M12 5v14M5 12h14", import:"M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
 download:"M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5",
 refresh:"M20 5v6h-6M4 19v-6h6M5 9a8 8 0 0 1 14-2l1 4M4 13l1 4a8 8 0 0 0 14-2",
 search:"M16 16l5 5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0",
 plug:"M14 4l6 6M16 6l4-4M18 8l4-4M3 11l10 10M5 13l5-5 6 6-5 5M8 16l-6 6",
 pulse:"M2 12h5l3-9 4 18 3-9h5",
 sidebar:"M3 4H21V20H3ZM9 4v16", right:"M9 5l7 7-7 7",
 globe:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18M12 3c-5 5-5 13 0 18 5-5 5-13 0-18",
 focus:"M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5M8 12h8",
 settings:"M3 4H21V20H3ZM15 4v16",pen:"M4 16 17 3l4 4L8 20l-5 1ZM14 6l4 4",
 wave:"M2 10v4m4-8v12m4-15v18m4-12v6m4-9v12m4-8v4", flag:"M5 21V4q4-3 8 0t7 0v10q-3 3-7 0t-8 0",
 mic:"M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1M12 19v3",
 pause:"M8 5v14m8-14v14",play:"M6 4v16l13-8Z",stop:"M6 6h12v12H6Z",
 copy:"M9 9h12v12H9ZM15 6V3H3v12h3",down:"M6 8l6 6 6-6M5 19h14",
 lines:"M4 5h16M4 10h10M4 15h7m-7 5h6M15 14v4m3-7v10m3-7v4",
 file:"M5 3h9l5 5v13H5ZM14 3v6h5M8 13h8m-8 4h6",
 open:"M14 3h7v7M21 3 10 14M10 5H4v15h15v-6",
 sliders:"M3 6h4m4 0h10M3 18h10m4 0h4M7 3v6h4V3ZM13 15v6h4v-6Z",
 spark:"M10 3c0 6 3 9 8 9-5 0-8 3-8 9 0-6-3-9-8-9 5 0 8-3 8-9ZM19 2v6m-3-3h6",
 folder:"M3 5h7l2 3h9v12H3ZM3 10h18",
 shield:"M12 2c3 2 6 3 8 3v7q0 6-8 10-8-4-8-10V5q4-1 8-3ZM8 12l3 3 5-6",
 trash:"M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
 x:"M6 6l12 12M6 18 18 6"
};
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[k]+'"/></svg>';
$$("[data-icon]").forEach(el=>el.innerHTML=icon(el.dataset.icon));
const el=(tag,txt,cls)=>{const a=document.createElement(tag);if(txt!=null)a.textContent=txt;if(cls)a.className=cls;return a};
const set=(id,txt)=>{if($(id).textContent!==txt)$(id).textContent=txt};
const val=id=>$(id).value;
const active=()=>["recording","paused","starting","finishing","pausing","importing"].includes(job.state);
const ongoing=()=>active()&&view===job.id;
const tr=(a,b)=>language==="tr"?b:a;
const any=s=>s.split("|")[language==="tr"?1:0];
const clock=ms=>[3600,60,1].map((n,i)=>String(Math.floor((ms||0)/1000/n)%(i?60:10000)).padStart(2,"0")).join(":");
let language="en",cfg={},audio={},setup={},job={state:"idle"},view=null,session=null,rows=[],seq=0,
    marking=false,following=true,format="txt",sessionList=[],page=0,busy=false,historyRequest=0,
    connected=false,sending=false,report="",level=0,peaks=[],edit=0;
const token=location.hash.slice(1)||sessionStorage.getItem("access");
if(token){sessionStorage.setItem("access",token);window.history.replaceState(null,"","/")}
const auth={"Content-Type":"application/json","Authorization":"Bearer "+token};
async function api(name,data={},signal){
 const r=await fetch("/api/"+name,{method:"POST",headers:auth,body:JSON.stringify(data),signal});
 const value=await r.json();if(!r.ok)throw Error(value.error||"Connection error");
 return value
}
async function windowConnection(){
 while(true){
  try{
   const r=await fetch("/api/window",{method:"POST",headers:auth,body:"{}"});
   if(!r.ok)break;
   const body=r.body.getReader();
   while(!(await body.read()).done){}
  }catch{}
  await new Promise(resolve=>setTimeout(resolve,1500))
 }
}
let toastTimer;
function notify(msg,error=false){
 const t=$("toast");t.hidden=false;t.textContent=msg;t.className=error?"error":"";
 if($("modal").open)$("modal").append(t);else if($("creator").open)$("creator").append(t);else document.body.append(t);
 clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true,error?6500:3500)
}
function failure(e){notify(e.message||String(e),true)}
function action(id,fn){
 $(id).onclick=async()=>{try{await fn()}catch(e){failure(e)}}
}
$("modal").addEventListener("close",()=>document.body.append($("toast")));
const closeDialog=()=>$("modal").close();
function dialog(title){
 set("modalTitle",title);$("content").replaceChildren();
 if(!$("modal").open)$("modal").showModal();
 return $("content")
}
function button(parent,label,fn,cls="outline"){
 const btn=el("button",label,cls);
 btn.onclick=async()=>{try{await fn()}catch(e){failure(e)}};
 parent.append(btn);return btn
}
function field(parent,title,value,options){
 const l=el("label",title), node=el(options?"select":"input");
 if(options)for(const [v,name] of options)node.add(new Option(name,v));
 node.value=value;l.append(node);parent.append(l);return node
}
function translate(){
 document.documentElement.lang=language;
 $$("[data-tr]").forEach(n=>{n.dataset.en??=n.textContent;n.textContent=tr(n.dataset.en,n.dataset.tr)});
 $$("[data-ph]").forEach(n=>{n.placeholder=any(n.dataset.ph);n.setAttribute("aria-label",n.placeholder)});
 $$("[data-tip]").forEach(n=>{n.title=any(n.dataset.tip);n.setAttribute("aria-label",n.title)});
 $("lang").querySelector("span").textContent=language.toUpperCase();
 updateInputs();paintDevices();formatUI();renderHistory();renderRows();render();modelTarget()
}
function updateInputs(){
 for(const [id,list,preferred] of [["device",audio.devices||[],audio.default],["monitor",audio.monitors||[],audio.monitor]]){
  const node=$(id),selected=node.options.length?node.value:cfg[id]||"",linked=list.find(d=>d.id===preferred);
  const title=linked?tr("Default · ","Varsayılan · ")+linked.name:tr("System default","Sistem varsayılanı");
  node.replaceChildren(new Option(title,""));
  for(const d of list)node.add(new Option(d.name,d.id));
  if(selected&&!list.some(d=>d.id===selected))node.add(new Option(tr("Unavailable","Kullanılamıyor"),selected));
  node.value=selected;node.title=selected||preferred||""
 }
}
function preferences(){
 return {folder:val("folder").trim(),fmt:format,timestamps:$("timestamps").checked,
         input:val("captureSource")||"mic",speech:val("speechEngine")||"hex",compute:val("compute")||"auto",mediaModel:val("mediaModel"),chunk:Number(val("chunk")),delay:Number(val("captionDelay")),
         device:val("device"),monitor:val("monitor"),mode:val("mode"),language:val("language"),stt:val("stt").trim(),
         model:val("model").trim(),port:Number(val("port")),ui:language,liveLanguage:val("liveLang")||"en",documentLanguage:val("makeLang")||"en"}
}
let saveQueue=Promise.resolve();
function persist(){
 const settings=preferences();
 saveQueue=saveQueue.catch(()=>{}).then(async()=>{cfg=await api("preferences",{settings})});
 return saveQueue
}
function formatUI(){
 $$("#formats button").forEach(b=>b.classList.toggle("on",b.dataset.fmt===format));
 $("timestamps").disabled=format==="srt";
 set("formatTip",format==="srt"?tr("Timed subtitle cues. Bookmarks stay in history.","Zamanlı altyazı. İşaretler geçmişte kalır."):
      format==="md"?tr("Markdown with a heading and highlighted bookmarks.","Başlık ve işaretlerle Markdown."):
      tr("UTF-8 plain text.","UTF-8 düz metin."))
}
function stateLabel(state){
 const strings={idle:"Ready|Hazır",starting:"Starting|Başlıyor",recording:"Recording|Kaydediliyor",
  paused:"Paused|Duraklatıldı",pausing:"Pausing|Duraklatılıyor",finishing:"Saving|Kaydediliyor",
  done:"Saved|Kaydedildi",error:"Check session|Oturumu kontrol et",interrupted:"Interrupted|Kesildi",
  importing:"Transcribing|Çevriliyor"};
 return any(strings[state]||strings.idle)
}
function labelDate(ms){
 return new Date(ms).toLocaleString(language==="tr"?"tr-TR":"en-GB",
    {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"})
}
function renderHistory(){
 const box=$("history");box.replaceChildren();
 if(!sessionList.length)box.append(el("p",val("query")?tr("No matches","Sonuç yok"):tr("Your recordings will appear here.","Kayıtların burada görünecek.")));
 for(const s of sessionList){
  const btn=button(box,"",()=>openSession(s.id),s.id===view?"on":"");
  btn.title=s.title;btn.append(el("strong",s.title));
  let when=el("small",labelDate(s.created)+" · "+(s.state==="active"?tr("Live","Canlı"):clock(s.duration)));
  if(s.shared){const symbol=el("i");symbol.innerHTML=icon("plug");when.append(symbol)}
  btn.append(when)
 }
 if(page)button(box,tr("Previous","Önceki"),()=>loadHistory(page-1));
 if(sessionList.length===100)button(box,tr("Next","Sonraki"),()=>loadHistory(page+1))
}
async function loadHistory(p=page){
 const req=++historyRequest;
 const items=await api("list",{query:val("query"),offset:p*100});
 if(req===historyRequest){page=p;sessionList=items;renderHistory()}
}
function resetSession(){
 studioReset();
 rows=[];seq=0;session=null;marking=false;following=true;edit++;
 $("response").hidden=true;report="";set("result","");$("question").value="";
 $("search").value="";$("search").hidden=true;
 $("filter").classList.remove("on");$("follow").classList.add("on");
 $("rail").scrollTop=0;document.body.classList.remove("showRail","showPanel");
 $("sheet").scrollTop=0;tab(false);renderRows()
}
async function openSession(id){
 view=id;resetSession();captionDraw();
 if(!id){$("title").value="";render();renderHistory();return}
 await readPage();render();renderHistory()
}
async function newSession(){
 if(active())return openSession(job.id);
 await openSession(null);$("title").focus()
}
async function readPage(){
 const id=view, version=edit;
 if(!id)return;
 let more=true;
 while(more){
  const data=await api("read",{id,after:seq});
  if(view!==id||edit!==version)return;
  session=data.session;
  if($("title").value!==session.title)$("title").value=session.title;
  const fresh=data.rows.filter(row=>row.seq>seq);
  if(fresh.length){
   rows.push(...fresh);seq=fresh[fresh.length-1].seq;
   renderRows(fresh)
  }
  more=data.more
 }
}
const fold=text=>text.toLowerCase().replaceAll("i\u0307","i");
const visibleRows=()=>rows.filter(r=>(!marking||r.kind==="mark")&&fold(r.text).includes(fold(val("search"))));
function scrollDown(){if(following)$("sheet").scrollTop=$("sheet").scrollHeight}
function renderRows(fresh){
 const body=$("rows"),q=fold(val("search"));
 if(!fresh)body.replaceChildren();
 for(const r of fresh||rows){
  if(marking&&r.kind!=="mark"||!fold(r.text).includes(q))continue;
  const node=el("div",null,"row "+r.kind);node.dataset.seq=r.seq;
  if(session?.source!=="file")node.append(el("time",clock(r.start)));
  node.append(el("span",(r.kind==="mark"?"★  ":"")+r.text));
  body.append(node)
 }
 const words=rows.reduce((n,r)=>n+(r.kind==="speech"?r.text.split(/\s+/).length:0),0);
 set("count",words.toLocaleString()+" "+tr(words===1?"word":"words","kelime"));
 $("copy").disabled=!body.childElementCount;
 scrollDown()
}
function folderOfSession(){return session?session.path.slice(0,session.path.lastIndexOf("/"))||"/":val("folder")}
function renderMeta(){
 if(!session)return;
 const m=$("meta");
 const entries=[
  [tr("Created","Oluşturuldu"),labelDate(session.created)],
  [tr("Source","Kaynak"),session.source==="file"?tr("Imported file","İçe aktarılan dosya"):tr("Microphone","Mikrofon")],
  [tr("Engine","Motor"),session.backend||"Hex CLI"],
  [tr("File","Dosya"),session.path]
 ];
 if(m.dataset.entries!==JSON.stringify(entries)){
  m.dataset.entries=JSON.stringify(entries);m.replaceChildren();
  entries.forEach(([key,value])=>{const p=el("p",key);p.append(el("b",value));m.append(p)})
 }
 $("share").checked=Boolean(session.shared);
 $("forget").hidden=$("again").hidden=ongoing()
}
function render(){
 const live=ongoing(),selected=Boolean(view),historyView=selected&&!live;
 const state=view&&view===job.id?job.state:session?.state||"idle";
 $("lamp").classList.toggle("off",!connected);
 $("liveLink").hidden=!active()||live;
 $("title").disabled=selected;
 $("setup").hidden=selected;$("detail").hidden=!selected;
 $("stage").textContent=live?tr("Live session","Canlı oturum"):selected?tr("History","Geçmiş"):tr("New session","Yeni oturum");
 set("state",stateLabel(state));$("state").classList.toggle("hot",state==="recording");
 set("timer",session?.source==="file"?"– – : – –":clock(live?job.elapsed:session?.duration));
 set("modeInfo",live?((job.lag>1?job.lag+" s · ":"")+(job.backend||"Hex")):
   selected?session?.backend||"Hex CLI":val("speechEngine")==="media"?"Whisper · "+val("compute").toUpperCase():(val("mode")==="clips"||val("language")||val("stt")?"Hex CLI":"Hex · "+tr("Local","Yerel")));
 $("record").disabled=busy||!connected||(live&&["finishing","pausing"].includes(state));
 $("record").classList.toggle("stop",live);
 const recLabel=live?(state==="importing"?tr("Cancel","İptal"):tr("Stop & save","Bitir ve kaydet")):
    historyView?(active()?tr("Return to live","Canlıya dön"):tr("New session","Yeni oturum")):tr("Start recording","Kaydı başlat");
 $("record").title=recLabel;$("record").setAttribute("aria-label",recLabel);
 if($("record").dataset.label!==recLabel){
  const sym=el("i");sym.innerHTML=icon(live?"stop":historyView?"plus":"mic");
  $("record").replaceChildren(sym,el("span",recLabel));$("record").dataset.label=recLabel
 }
 $("pause").hidden=$("bookmark").hidden=!live||!["recording","paused"].includes(state);
 const paused=state==="paused";
 $("pause").title=paused?tr("Resume","Sürdür"):tr("Pause","Duraklat");
 $("pause").setAttribute("aria-label",$("pause").title);
 if($("pause").dataset.state!==state){
  $("pause").innerHTML=icon(paused?"play":"pause");$("pause").dataset.state=state
 }
 $("import").disabled=active()||busy;
 $("export").disabled=!rows.length;
 const draft=live&&!marking&&!val("search")?job.draft||"":"";
 if($("draft").textContent!==draft){set("draft",draft);scrollDown()}
 const filtered=marking||val("search");
 $("empty").hidden=Boolean($("rows").childElementCount||draft);
 set("emptyTitle",filtered?tr("No matching lines","Eşleşen satır yok"):live?stateLabel(state):
    selected?tr("No text yet","Henüz metin yok"):tr("Ready when you are","Hazır olduğunda başla"));
 set("emptyBody",filtered?tr("Try another filter.","Filtreyi değiştir."):live?
    state==="importing"?tr("Hex is processing the file.","Hex dosyayı işliyor."):
    paused?tr("The microphone is off.","Mikrofon kapalı."):
    job.partial?tr("Waiting for audio…","Ses bekleniyor…"):
      tr("Text appears as speech segments finish.","Konuşma parçaları tamamlandıkça metin görünür."):
    selected?"":tr("Start recording or transcribe a file to see text here.","Metni burada görmek için kayıt başlat veya bir dosya seç."));
 const error=!connected?tr("Connection lost. Reopen Hex Helper.","Bağlantı kesildi. Hex Helper'ı tekrar aç."):
    session?.error||(!selected?(audio.error||(val("speechEngine")!=="media"&&!audio.cli&&!audio.api?tr("Open Hex and load a speech model.","Hex'i aç ve bir konuşma modeli yükle."):"")):"");
 $("issue").hidden=!error;set("issue",error);
 const path=session?.path||val("folder")+"  /  "+format.toUpperCase();
 set("path",path);$("path").title=path;
 $("run").disabled=sending||!rows.length;
 $("new").disabled=active()&&live;
 renderMeta();studioRender();
 const caption=live?stateLabel(state)+" · "+clock(job.elapsed):"Hex Helper";
 if(document.title!==caption+" · Jarvis")document.title=caption+" · Jarvis"
}
async function poll(){
 try{
  const prev=job;
  const snapshot=await api("status");connected=true;
  if(prev!==job){setTimeout(poll,150);return}
  job=snapshot;
  const change=prev.id!==job.id||prev.state!==job.state;
  if(active()&&!view&&!busy)await openSession(job.id);
  if(view&&view===job.id&&(change||active()||session?.state==="active"))await readPage();
  if(change)await loadHistory();
  if(job.state==="recording"){
   level=job.level||0;peaks.push(level);
   if(peaks.length>250)peaks.shift()
  }else level=0;
  liveTick();render()
 }catch(e){connected=false;stopLive();render()}
 setTimeout(poll,active()&&(!document.hidden||hasCaptions())?280:1300)
}
async function start(file=""){
 if(active()||busy)return;
 if(!file&&["mix","system"].includes(val("captureSource"))&&!confirm(tr("Record all apps on the selected audio output?","Seçili çıkıştaki tüm uygulamaların sesleri kaydedilsin mi?")))return;
 busy=true;render();
 try{
  await persist();
  const settings={...preferences(),title:val("title").trim()};
  if(file&&settings.fmt==="srt")settings.fmt="txt";
  if(file&&view)settings.title="";
  job=await api("start",{ui:true,file,settings,buffer:file?0:Number(val("buffer"))||0});
  $("buffer").value="0";
  peaks=[];await openSession(job.id);await loadHistory(0)
 }finally{busy=false;render()}
}
async function control(op,args={}){
 job=await api(op,args);if(view===job.id)await readPage();render();if(!active())await loadHistory()
}
async function choose(kind,initial,done){
 const v=await api("choose",{kind,path:initial});
 if(!v.fallback){if(v.path)await done(v.path);return}
 const list=async path=>{
  const dir=await api("browse",{kind,path});
  const box=dialog(kind!=="directory"?tr("Choose a file","Dosya seç"):tr("Choose a folder","Klasör seç"));
  const text=field(box,tr("Location","Konum"),dir.path);
  text.onkeydown=e=>{if(e.key==="Enter")list(text.value).catch(failure)};
  button(box,tr("Home","Ev dizini"),()=>list(dir.home),"");
  button(box,tr("Parent folder","Üst klasör"),()=>list(dir.parent),"");
  button(box,tr("Go","Git"),()=>list(text.value),"");
  const files=el("div",null,"files");box.append(files);
  for(const entry of dir.items){
   const b=button(files,entry.name,async()=>{
    if(entry.dir)await list(entry.path);
    else{closeDialog();await done(entry.path)}
   },"");
   const sym=el("i");sym.innerHTML=icon(entry.dir?"folder":"file");b.prepend(sym)
  }
  if(kind==="directory")button(box,tr("Use this folder","Klasörü kullan"),async()=>{closeDialog();await done(dir.path)},"primary")
 };
 await list(v.path)
}
function exportDialog(isReport=false,preset="",saved={}){
 const id=view,original=session,body=dialog(isReport?tr("Save response","Yanıtı kaydet"):tr("Export a copy","Kopya aktar"));
 const title=field(body,tr("File name","Dosya adı"),saved.title||original.title+(isReport?tr(" notes"," notları"):""));
 const folder=field(body,tr("Folder","Klasör"),preset||folderOfSession());
 button(body,tr("Browse folders","Klasörlere göz at"),()=>choose("directory",folder.value,p=>exportDialog(isReport,p,{title:title.value,fmt:formatField?.value,stamps:stamps?.value})),"");
 const options=[["txt","TXT"],["md","Markdown"],["json","JSON"]];
 if(original.source==="mic")options.push(["srt","SRT"]);
 const formatField=isReport?null:field(body,tr("Format","Biçim"),saved.fmt||"txt",options);
 const stamps=isReport?null:field(body,tr("Timestamps · TXT / MD","Zaman damgası · TXT / MD"),saved.stamps||"yes",
   [["yes",tr("Include","Ekle")],["no",tr("Hide","Gizle")]]);
 body.append(el("p",tr("Existing files are kept. Copies get a new name.","Var olan dosyalar korunur. Kopyalara yeni ad verilir.")));
 button(body,tr("Save copy","Kopyayı kaydet"),async()=>{
  const result=await api("export",{id,folder:folder.value,title:title.value,fmt:isReport?"md":formatField.value,
    timestamps:stamps?.value==="yes",report:isReport?report:null});
  closeDialog();notify(result.path)
 },"primary")
}
async function clipboard(text){
 try{await navigator.clipboard.writeText(text);notify(tr("Copied","Kopyalandı"))}
 catch{const box=dialog(tr("Select and copy","Seç ve kopyala"));box.append(el("pre",text))}
}
function tab(ai){
 $("settingsTab").classList.toggle("on",!ai);$("aiTab").classList.toggle("on",ai);
 $("assistant").hidden=!ai;$("settings").hidden=ai
}
function modelTarget(){
 const dest="127.0.0.1:"+val("port");
 set("target",tr("Send selected text to "+dest+". Check whether the provider forwards data.",
       "Seçilen metin "+dest+" adresine gönderilir. Sunucunun veriyi dışarı aktarıp aktarmadığını kontrol et."))
}
function connections(){
 const box=dialog("OpenCode & MCP");
 box.append(el("p",tr("Only sessions you share are readable. The MCP tools can search, read and list bookmarks. They cannot start recording.",
   "Sadece paylaştığın oturumlar okunabilir. MCP araçları arar, okur ve işaretleri listeler. Kayıt başlatamaz.")));
 const select=field(box,tr("Client","İstemci"),"2",[["2","OpenCode v2"],["1","OpenCode v1"],["0","MCP · stdio"]]);
 const pre=el("pre");box.append(pre);
 const update=()=>{pre.textContent=select.value==="0"?JSON.stringify({mcpServers:{"hex-helper":{command:setup.home+"/.local/bin/hex-helper",args:["mcp"]}}},null,2):
    JSON.stringify(select.value==="1"?setup.opencode1:setup.opencode2,null,2)};
 update();select.onchange=update;
 box.append(el("p",tr("Merge this into the client configuration and restart it. Then open a session and turn on Share with MCP.",
  "Bunu istemci ayarlarına ekle ve istemciyi yeniden başlat. Ardından oturumu açıp MCP ile paylaş seçeneğini etkinleştir.")));
 button(box,tr("Copy configuration","Ayarı kopyala"),()=>clipboard(pre.textContent),"primary")
}
async function diagnostics(){
 audio=await api("devices");updateInputs();render();
 const box=dialog("Hex Helper · "+job.version);
 for(const [k,v] of [
   [tr("Engine","Motor"),connected?tr("Connected","Bağlı"):tr("Offline","Bağlı değil")],
   ["Hex CLI",audio.cli?"✓":"—"],["Hex API",audio.api?tr("Discovery file found","Bağlantı dosyası var"):"—"],
   [tr("System input","Sistem girişi"),audio.default||"—"],
   [tr("Microphones","Mikrofonlar"),audio.devices.length],
   [tr("Session","Oturum"),stateLabel(job.state)]]){
    const p=el("p");p.append(el("b",k+"   "),el("span",v));box.append(p)
 }
 box.append(el("pre","hex-helper engine\nhex-helper start\nhex-helper watch --text\nhex-helper stop\nhex-helper toggle"));
 box.append(el("p",tr("Closing all windows stops a microphone session started here after about 15 seconds. CLI sessions continue until stopped.",
  "Tüm pencereler kapandığında arayüzden başlatılan mikrofon kaydı yaklaşık 15 saniyede durur. Komut satırından başlatılan kayıtlar sen durdurana kadar sürer.")));
 if(!active())button(box,tr("Quit engine","Motoru kapat"),async()=>{await api("shutdown");closeDialog();window.close()},"outline full")
}
function bind(){
 studioBind();makeBind();
 action("record",()=>ongoing()?control("stop"):view?newSession():start());
 action("pause",()=>control(job.state==="paused"?"resume":"pause"));
 action("bookmark",async()=>{
  const backup=tr("Bookmark","İşaret")+" "+(rows.filter(r=>r.kind==="mark").length+1);
  const recent=[...rows].reverse().find(r=>r.kind==="speech");
  const label=job.draft?.trim()||recent?.text||backup;
  await control("mark",{label:label.length>115?"…"+label.slice(-114):label});
  notify(tr("Bookmark added","İşaret eklendi"))
 });
 action("new",newSession);action("again",newSession);
 action("liveLink",()=>openSession(job.id));
 action("import",async()=>{
  const box=dialog(tr("Transcribe a file","Dosyayı yazıya çevir"));
  box.append(el("p",tr("Choose local audio or video. Hex returns continuous text without word timing. SRT settings switch to TXT for this import.",
   "Yerel ses veya video seç. Hex metni zaman bilgisi olmadan verir. Bu aktarımda SRT yerine TXT kullanılır.")));
  const text=field(box,tr("File path","Dosya yolu"),"");
  text.placeholder="~/Downloads/voice.m4a";
  button(box,tr("Browse files","Dosyalara göz at"),()=>choose("file",setup.home,p=>{closeDialog();return start(p)}),"");
  button(box,tr("Transcribe","Yazıya çevir"),()=>{if(!text.value.trim())throw Error(tr("Choose a file","Dosya seç"));closeDialog();return start(text.value.trim())},"primary")
 });
 action("export",()=>exportDialog());
 action("saveResult",()=>exportDialog(true));
 action("choose",()=>choose("directory",val("folder"),async path=>{$("folder").value=path;await persist();render()}));
 action("reveal",()=>api("open",{folder:folderOfSession()}));
 action("refresh",async()=>{audio=await api("devices");Object.assign(setup,await api("media"));updateInputs();paintDevices();render();notify(tr("Inputs refreshed","Girişler yenilendi"))});
 action("integration",connections);action("diagnostics",diagnostics);action("close",closeDialog);
 action("lang",async()=>{language=tr("tr","en");translate();await persist()});
 action("railToggle",()=>{document.body.classList.toggle(matchMedia("(max-width:1040px)").matches?"showRail":"hideRail");document.body.classList.remove("showPanel")});
 action("rightToggle",()=>{document.body.classList.toggle("showPanel");document.body.classList.remove("showRail")});
 action("compact",()=>{document.body.classList.remove("showPanel","showRail");document.body.classList.toggle("focus");$("compact").classList.toggle("on");scrollDown()});
 document.addEventListener("keydown",ev=>{
  if(ev.key==="Escape"&&!$("modal").open&&!$("creator").open){
   document.body.classList.remove("showPanel","showRail","focus");$("compact").classList.remove("on")
  }
 });
 action("filter",()=>{marking=!marking;$("filter").classList.toggle("on",marking);renderRows();render()});
 action("find",()=>{$("search").hidden=!$("search").hidden;$("search").value="";if(!$("search").hidden)$("search").focus();renderRows();render()});
 $("search").oninput=()=>{renderRows();render()};
 action("follow",()=>{following=!following;$("follow").classList.toggle("on",following);scrollDown()});
 action("copy",()=>clipboard(visibleRows().map(r=>r.text).join("\n")));
 action("reload",()=>loadHistory(0));
 $("folder").addEventListener("input",()=>{$("path").textContent=val("folder")+"  /  "+format.toUpperCase()});
 let delay;
 $("query").oninput=()=>{clearTimeout(delay);delay=setTimeout(()=>loadHistory(0).catch(failure),200)};
 for(const id of ["makeLang","liveLang","captureSource","speechEngine","mediaModel","compute","chunk","captionDelay","folder","device","monitor","mode","stt","language","timestamps","model","port"]){
  $(id).onchange=()=>{
   if(["chunk","captionDelay"].includes(id))$(id).value=Math.min(Number($(id).max),Math.max(Number($(id).min),Math.round(Number(val(id)))));
   if(["captureSource","speechEngine","compute","mediaModel"].includes(id))paintDevices();
   if(id==="mode"&&val("mode")==="stream"){$("language").value="";$("stt").value=""}
   if((id==="stt"||id==="language")&&(val("stt")||val("language")))$("mode").value="clips";
   if(["port","model"].includes(id))stopLive();
   if(id==="port"){$("key").value="";$("models").replaceChildren();modelTarget()}
   persist().catch(failure);render()
  }
 }
 $$("#formats button").forEach(b=>b.onclick=()=>{format=b.dataset.fmt;formatUI();persist().catch(failure);render()});
 $("share").onchange=async()=>{
  const enabled=$("share").checked, id=view;
  try{
   if(enabled&&!confirm(tr("Let connected MCP clients read this session, including new lines? Clients may use external models.",
      "Bağlı MCP istemcileri bu oturumu ve yeni satırları okuyabilsin mi? İstemciler harici model kullanabilir."))){
     $("share").checked=false;return
   }
   await api("share",{id,enabled});await readPage();render();await loadHistory()
  }catch(e){failure(e)}
 };
 action("forget",async()=>{
  if(confirm(tr("Remove this session from history and MCP? Files in your destination folder will stay.",
    "Bu oturum geçmişten ve MCP'den kaldırılsın mı? Hedef klasördeki dosyalar kalacak."))){
    await api("forget",{id:view});await newSession();await loadHistory()
  }
 });
 action("aiTab",()=>tab(true));action("settingsTab",()=>tab(false));
 $("provider").onchange=()=>{
  stopLive();
  if(val("provider")!=="0")$("port").value=val("provider");else $("port").focus();
  $("key").value="";$("model").value="";$("models").replaceChildren();modelTarget();persist().catch(failure)
 };
 $("task").onchange=()=>{set("run",["slides","report","web"].includes(val("task"))?tr("Open studio","Stüdyoda hazırla"):tr("Send to model","Modele gönder"));$("question").hidden=val("task")!=="ask";if(val("task")==="translate"&&val("output")==="auto")$("output").value=language};
 action("discover",async()=>{
   stopLive();
   const models=await api("models",{port:Number(val("port")),key:val("key")});
   $("models").replaceChildren(...models.map(m=>new Option(m,m)));
   if(models.length&&!models.includes(val("model")))$("model").value=models[0];
   await persist();notify(models.length+tr(" models found"," model bulundu"));$("model").focus()
 });
 action("run",async()=>{
  if(!view||sending)return;
  if(["slides","report","web"].includes(val("task")))return fromAction(val("task"),true);
  const prev=edit;
  sending=true;$("run").disabled=true;$("response").hidden=false;$("saveResult").hidden=true;
  set("result",tr("Waiting for model…","Model yanıtı bekleniyor…"));$("result").scrollIntoView({block:"nearest"});
  try{
   const v=await api("assist",{id:view,port:Number(val("port")),key:val("key"),model:val("model"),
    task:val("task"),language:val("output"),question:val("question"),scope:val("scope")});
   if(prev===edit){report=v.text;set("result",report);$("saveResult").hidden=false}
  }catch(e){if(prev===edit)set("result",e.message)}
  finally{sending=false;render()}
 })
}
function draw(){
 const canvas=$("wave"),c=canvas.getContext("2d");
 if(!canvas.offsetWidth||document.hidden)return;
 const w=canvas.offsetWidth,h=canvas.offsetHeight,dpr=devicePixelRatio||1;
 if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
   canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)
 }
 c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);
 const color=c.createLinearGradient(0,0,w,0);
 color.addColorStop(0,"#59d9b2");color.addColorStop(.38,"#89f6dc");color.addColorStop(1,"#86aafa");
 const n=Math.floor(w/5),live=ongoing();
 c.lineCap="round";c.lineWidth=2.7;c.strokeStyle=color;
 for(let i=0;i<n;i++){
   const x=(i+.5)*w/n,t=i/n;
   const amp=live?(peaks[peaks.length-n+i]||0)/100:
     (.16+.67*Math.sin(t*12-.35)**4+.12*Math.sin(t*30)**2)*(.21+.74*Math.abs(Math.sin(17*i+Math.sin(i*12))));
   const y=Math.max(.4,Math.min(.47,.44*amp)*h);
   c.globalAlpha=live?1:(session ? .55 : .82);
   c.beginPath();c.moveTo(x,h*.5-y);c.lineTo(x,h*.5+y);c.stroke()
 }
}
function paintDevices(){
 const media=val("speechEngine")==="media",models=setup.media?.models||[],preferred=$("mediaModel").options.length?val("mediaModel"):cfg.mediaModel||"";
 $("mcFields").hidden=!media;$("hexMode").hidden=$("hexStt").hidden=media;
 $("micLine").hidden=val("captureSource")==="system";$("monitorLine").hidden=$("systemNotice").hidden=val("captureSource")==="mic";
 $("mediaModel").replaceChildren(new Option(tr("Auto · installed models","Otomatik · kurulu modeller"),""));
 for(const m of models)$("mediaModel").add(new Option(m.name+" · "+([m.gpu&&tr("GPU candidate","GPU adayı"),m.cpu&&"CPU"].filter(Boolean).join(" / ")||tr("Runtime missing","Motor eksik")),m.id));
 if(preferred&&!models.some(m=>m.id===preferred))$("mediaModel").add(new Option(tr("Unavailable","Kullanılamıyor"),preferred));
 $("mediaModel").value=preferred;
 const count=models.length;
 set("gpuInfo",[setup.gpu?.description||tr("No GPU identified","GPU belirlenemedi"),(setup.media?.accelerators||[]).map(k=>k==="Auto"?"Whisper CLI":k).join(" / "),count?count+tr(" installed models"," kurulu model"):tr("No model found. Check ","Model bulunamadı. ")+(setup.media?.root||"Media Center")].join(" · "));
 $("testGPU").disabled=!models.some(m=>m.gpu&&(!preferred||m.id===preferred))
}
async function init(){
 if(!token)throw Error("Open Hex Helper from the app menu.");
 windowConnection();
 setup=await api("setup");audio=setup.audio;cfg=setup.settings;language=cfg.ui;format=cfg.fmt;
 captionStyle=HexAppearance.normalize(cfg.captionStyle);
 for(const id of ["folder","mode","language","stt","port","model"])$(id).value=cfg[id];
 $("liveLang").value=cfg.liveLanguage||"en";$("makeLang").value=cfg.documentLanguage||"en";
 $("timestamps").checked=cfg.timestamps;
 $("captureSource").value=cfg.input||"mic";$("speechEngine").value=cfg.speech||"hex";$("compute").value=cfg.compute||"auto";
 $("chunk").value=cfg.chunk||4;$("captionDelay").value=cfg.delay||0;
 $("provider").value=[1337,11434,1234].includes(cfg.port)?String(cfg.port):"0";
 $("speech").open=!!(cfg.language||cfg.stt);
 job=await api("status");connected=true;
 bind();translate();
 action("market",openMarket);action("marketPanel",openMarket);
 action("testGPU",async()=>{
   $("testGPU").disabled=true;
   set("gpuInfo",tr("Checking GPU backends with synthetic audio…","GPU motorları yapay sesle deneniyor…"));
   try{const r=await api("test-gpu",{settings:preferences()});set("gpuInfo",(r.gpu_verified||r.cuda_tested)?(r.accelerator||"CUDA")+tr(" · GPU test passed"," · GPU testi başarılı"):tr("Audio decoded. GPU use not verified.","Ses işlendi. GPU kullanımı doğrulanamadı."))}
   catch(e){set("gpuInfo",e.message)}finally{$("testGPU").disabled=false}
 });
 if(active())await openSession(job.id);
 await loadHistory();draw();setInterval(draw,200);poll()
}
init().catch(e=>{set("issue",e.message);$("issue").hidden=false});

// SPDX-License-Identifier: AGPL-3.0-only
// Window-scoped controllers. Credentials and live output never enter preferences.
let floating=null, assistantJob=null, indexing=false, captionStyle=HexAppearance.normalize(), faded=false;
const memorySettings={embedding:""};

function hasCaptions(){return !!floating&&!floating.win.closed}
function closeCaptions(){
 if(hasCaptions())floating.win.close();
 floating=null;
}
function studioReset(){
 stopLive(true);
 if(hasCaptions())floating.last="";
}
function buttonState(node,txt){
 if(node.textContent!==txt)node.textContent=txt;
}
function applyFloatingStyle(){
 if(!hasCaptions())return;
 const f=floating;
 for(const [box,ink] of [[f.box,f.ink],[f.translation,f.translated]]){
  HexAppearance.apply(f.sheet,box,ink,captionStyle,"clamp(16px,3.7vw,32px)")
 }
 f.sheet.scrollTop=f.sheet.scrollHeight;
 f.larger.disabled=!captionStyle.auto&&captionStyle.size>=44;
 f.smaller.disabled=!captionStyle.auto&&captionStyle.size<=10
}
function changeCaptionStyle(style,commit,from){
 captionStyle=HexAppearance.normalize(style);
 applyFloatingStyle();
 if(hasCaptions()&&from!==floating.panel)floating.editor?.set(captionStyle);
 if($("modal").open&&from!==$("content"))$("content").appearanceEditor?.set(captionStyle);
 if(!commit)return;
 const settings={captionStyle};
 saveQueue=saveQueue.catch(()=>{}).then(async()=>{cfg=await api("preferences",{settings})});
 saveQueue.catch(failure)
}
function styleEditor(root){
 return HexAppearance.editor(root,captionStyle,tr,(style,commit)=>changeCaptionStyle(style,commit,root),{position:false})
}
function captionStyleDialog(){
 const root=dialog(tr("Caption style","Altyazı görünümü"));
 root.appearanceEditor=styleEditor(root);
 $("modal").addEventListener("close",()=>{delete root.appearanceEditor},{once:true})
}
function resizeCaptions(step){
 const measured=captionStyle.auto&&floating.win.getComputedStyle?
  Math.round(parseFloat(floating.win.getComputedStyle(floating.sheet).fontSize)*.75):captionStyle.size;
 changeCaptionStyle({...captionStyle,auto:false,size:measured+step},true)
}
function captionDraw(){
 if(!hasCaptions())return;
 const f=floating,live=ongoing();
 f.win.document.documentElement.lang=language;
 f.win.document.body.className="captionWindow"+(faded?" faded":"");
 const lines=[];
 const delay=live?(job.delay||0)*1000:0;
 const until=delay?job.elapsed-delay:Infinity;
 for(let i=rows.length-1;i>=0&&lines.length<3;i--){
  if(rows[i].kind==="speech"&&(!delay||rows[i].end<=until))lines.unshift(rows[i]);
 }
 const original=lines.map(r=>r.text).join(" ").slice(-520);
 const pending=live&&!delay?job.draft||"":"";
 const output=assistantJob?.task==="translate"&&(!delay||assistantJob.end<=until)?assistantJob.latest:"";
 const latest=[language,original,pending,output].join("|");
 if(f.last!==latest){
  f.last=latest;
  f.source.textContent=original||pending||output?original:tr("Waiting for speech…","Konuşma bekleniyor…");
  f.draft.textContent=pending?" "+pending:"";
  f.translated.textContent=output;
  f.translated.hidden=f.translationLine.hidden=!output;
  f.sheet.scrollTop=f.sheet.scrollHeight;
 }
 const status=live?job.state:session?.state||"idle";
 f.state.textContent=connected?stateLabel(status)+"  "+clock(live?job.elapsed:session?.duration):tr("Offline","Bağlantı yok");
 f.state.classList.toggle("hot",status==="recording");
 f.pause.hidden=f.mark.hidden=!live||!["recording","paused"].includes(status);
 f.stop.hidden=!live||job.state==="importing"||job.state==="finishing";
 f.pause.textContent=status==="paused"?"▶":"Ⅱ";
 f.pause.title=status==="paused"?tr("Resume","Sürdür"):tr("Pause","Duraklat");
 f.pause.setAttribute("aria-label",f.pause.title);

 $("captions").classList.add("on")
}
async function toggleCaptions(){
 if(hasCaptions()){closeCaptions();$("captions").classList.remove("on");return}
 let win;
 if(window.documentPictureInPicture){
  try{win=await window.documentPictureInPicture.requestWindow({width:625,height:220})}catch{}
 }
 if(!win){
  win=window.open("","_blank","popup,width=625,height=220");
  if(!win)throw Error(tr("Allow pop-ups or use Focus.","Açılır pencereye izin ver veya Odak modunu kullan."));
  notify(tr("Opened a regular window. Pin it in your window manager if supported.",
     "Normal pencere açıldı. Destekleniyorsa pencere yöneticisinden üste sabitle."))
 }
 const doc=win.document;
 doc.title="Hex Helper · "+tr("Captions","Altyazı");
 const link=doc.createElement("link");link.rel="stylesheet";link.href=location.origin+"/style.css";doc.head.append(link);
 const css=doc.createElement("link");css.rel="stylesheet";css.href=location.origin+"/appearance.css";doc.head.append(css);
 const head=el("div",null,"captionHead"),state=el("div",null,"badge"),sheet=el("div",null,"captionSheet");
 head.append(state,el("div",null,"spacer"));
 const add=(symbol,title,fn)=>{
  const b=button(head,symbol,fn,"mini");
  b.title=title;b.setAttribute("aria-label",title);return b
 };
 const smaller=add("A−",tr("Smaller text","Yazıyı küçült"),()=>resizeCaptions(-2));
 const larger=add("A+",tr("Larger text","Yazıyı büyüt"),()=>resizeCaptions(2));
 const panel=el("div",null,"captionPanel");panel.hidden=true;
 const look=add("Aa",tr("Caption style","Altyazı görünümü"),()=>{
  panel.hidden=!panel.hidden;sheet.hidden=!panel.hidden;
  look.setAttribute("aria-expanded",String(!panel.hidden));
  look.textContent=panel.hidden?"Aa":"‹ Aa";
  if(!panel.hidden)floating.editor=styleEditor(panel);
  else{floating.editor=null;panel.replaceChildren();sheet.scrollTop=sheet.scrollHeight}
 });
 look.setAttribute("aria-expanded","false");
 win.addEventListener("keydown",ev=>{if(ev.key==="Escape"&&!panel.hidden){ev.preventDefault();look.click()}});
 add("◐",tr("Dim controls","Kontrolleri soluklaştır"),()=>{faded=!faded;captionDraw()});
 const mark=add("⚑",tr("Bookmark","İşaretle"),()=>$("bookmark").click());
 const pause=add("Ⅱ",tr("Pause / resume","Duraklat / sürdür"),()=>$("pause").click());
 const stop=add("■",tr("Stop and save","Bitir ve kaydet"),()=>{if(ongoing())$("record").click()});
 const source=el("span"),draft=el("span",null,"draftText"),translated=el("span");
 const box=el("span"),ink=el("span"),translation=el("span"),translationLine=el("div",null,"subtitle");
 ink.append(source,draft);box.append(ink);translation.append(translated);translationLine.append(translation);
 sheet.append(box,translationLine);doc.body.replaceChildren(head,sheet,panel);
 floating={win,state,sheet,source,draft,translated,pause,stop,mark,smaller,larger,box,ink,translation,translationLine,panel};
 applyFloatingStyle();
 win.addEventListener("pagehide",()=>{
  if(floating?.win===win){floating=null;$("captions").classList.remove("on")}
 },{once:true});
 win.addEventListener("keydown",studioKeys);
 link.onload=()=>{sheet.scrollTop=sheet.scrollHeight};
 captionDraw()
}

function momentDialog(){
 if(!session||session.source!=="mic")return;
 const box=dialog(tr("Last moments","Son bölüm")),id=view;
 const live=ongoing(),limit=live?job.buffer:0;
 const until=live?job.elapsed:session.duration;
 const second=field(box,tr("Look back","Geriye git"),"30",
     [[30,"30 s"],[60,"1 min"],[120,"2 min"],[300,"5 min"]]);
 box.append(el("p",tr("Text ends at ","Metin bitişi ")+clock(until)+tr(". Includes complete finalized speech segments.",". Kesinleşmiş konuşma satırlarını içerir.")));
 const text=el("pre",null,"excerpt");
 box.append(text);
 const selected=()=>({id,seconds:Number(second.value),until});
 let tick=0;
 const preview=async()=>{
  const n=++tick;
  save.disabled=copy.disabled=true;
  try{
   const data=await api("excerpt",selected());
   if(tick!==n)return;
   text.textContent=data.text;text.scrollTop=text.scrollHeight;
   save.disabled=copy.disabled=false
  }catch(e){if(tick===n){text.textContent=e.message;save.disabled=copy.disabled=true}}
 };
 const copy=button(box,tr("Copy","Kopyala"),()=>clipboard(text.textContent));
 const save=button(box,tr("Save text","Metni kaydet"),async()=>{
  const out=await api("excerpt",{...selected(),save:true});
  closeDialog();notify(out.path)
 });
 save.disabled=copy.disabled=true;
 if(limit){
  box.append(el("hr"),el("p",tr("WAV uses available audio ending when you click Save. Buffer limit ",
    "WAV, kaydettiğin anda bellekte olan son sesi içerir. Bellek sınırı ")+limit+" s."));
  const clip=button(box,tr("Save WAV","WAV kaydet"),async()=>{
   const out=await api("clip",{id,seconds:Number(second.value)});
   closeDialog();notify(out.path)
  },"primary");
  second.onchange=()=>{clip.disabled=Number(second.value)>limit;preview()}
 }else{
  second.onchange=preview;
  box.append(el("p",tr("No audio buffer is available.","Bu oturumda ses belleği yok.")))
 }
 preview()
}

function stopLive(clear=false){
 if(assistantJob){
  assistantJob.active=false;
  assistantJob.secret="";
  assistantJob.abort?.abort()
 }
 if(clear)assistantJob=null;
}
function startLive(){
 if(assistantJob?.active){stopLive();studioRender();return}
 if(!ongoing()||session?.source!=="mic")return;
 const model=val("model").trim(),port=Number(val("port"));
 if(!model||!Number.isInteger(port)||port<1||port>65535)throw Error(tr("Choose a model and port.","Model ve port seç."));
 const task=val("liveTask"),lang=val("liveLang");
 const prompt=tr("Send newly finalized text to ","Yeni kesinleşen metinler şuraya gönderilsin mi? ")+
    model+" · 127.0.0.1:"+port+"\n"+tr("Only this session, until you stop or switch notes. The server may forward data.",
    "Bu oturumda durdurana veya başka bir nota geçene kadar. Sunucu veriyi dışarı aktarabilir.");
 if(!confirm(prompt))return;
 stopLive(true);
 assistantJob={id:view,after:seq,model,port,task,lang,secret:val("key"),latest:"",text:"",
               active:true,busy:false,last:0,err:""};
 studioRender()
}
async function liveTick(){
 const a=assistantJob;
 if(!a?.active||a.busy)return;
 if(a.id!==view||job.id!==view||!connected){stopLive();return}
 const finished=!active();
 if(seq<=a.after){
  if(finished)stopLive();
  return
 }
 const wait=a.task==="summary"?18000:900;
 if(!finished&&Date.now()-a.last<wait)return;
 a.busy=true;a.last=Date.now();a.abort=new AbortController();
 try{
  const result=await api("live",{id:a.id,after:a.after,task:a.task,language:a.lang,previous:a.task==="summary"?a.latest:"",
          port:a.port,model:a.model,key:a.secret},a.abort.signal);
  if(!a.active||assistantJob!==a)return;
  a.after=result.after;
  if(result.text){
   a.latest=result.text;a.end=result.end;
   if(a.task==="summary")a.text=result.text;
   else a.text+=(a.text?"\n\n":"")+"["+clock(result.start)+"] "+result.text
  }
  if(result.more)a.last=0;
  if(finished&&!result.more&&seq<=a.after)stopLive()
 }catch(e){
  if(a.active){a.err=e.message;stopLive()}
 }finally{
  a.busy=false;
  if(assistantJob===a)studioRender()
 }
}
function liveView(){
 const a=assistantJob;
 $("continuous").hidden=!(ongoing()&&session?.source==="mic");
 $("liveTask").disabled=$("liveLang").disabled=!!a?.active;
 set("liveToggle",a?.active?tr("Stop live assistance","Canlı asistanı durdur"):tr("Start live assistance","Canlı asistanı başlat"));
 $("assistStrip").hidden=!a;
 if(!a)return;
 const title=a.task==="summary"?tr("Live summary","Canlı özet"):tr("Live translation","Canlı çeviri");
 set("stripLabel",title+" · "+a.lang.toUpperCase()+" · "+(a.active?(a.busy?tr("Updating","Güncelleniyor"):a.model):tr("Stopped","Durdu")));
 const out=a.err||a.latest||tr("Waiting for new lines…","Yeni satırlar bekleniyor…");
 set("liveText",out);
 $("stripSave").disabled=!a.text;
 const tip=a.active?tr("Stop live assistance","Canlı asistanı durdur"):tr("Dismiss","Kapat");
 $("stripStop").title=tip;$("stripStop").setAttribute("aria-label",tip)
}
function saveLive(){
 const a=assistantJob;
 if(!a?.text)return;
 const box=dialog(tr("Save model notes","Model notlarını kaydet"));
 const name=field(box,tr("File name","Dosya adı"),session.title+" "+a.task+" "+a.lang);
 const folder=field(box,tr("Destination","Hedef klasör"),folderOfSession());
 box.append(el("p",tr("Markdown snapshot. Your transcript will stay unchanged.",
      "Markdown kopyası kaydedilir. Transkriptin değişmez.")));
 button(box,tr("Save copy","Kopyayı kaydet"),async()=>{
   const saved=await api("export",{id:a.id,title:name.value,folder:folder.value,fmt:"md",
      report:"# "+name.value+"\n\n"+a.text});
   closeDialog();notify(saved.path)
 },"primary")
}

function modelDetails(){
 return {model:val("model").trim(),port:Number(val("port")),key:val("key"),embedding:val("embedding").trim()}
}
async function indexNote(){
 const id=view;
 const params=modelDetails();
 if(indexing||!id||ongoing())return;
 if(!params.embedding)throw Error(tr("Enter the embedding model ID.","Embedding modelinin kimliğini gir."));
 if(!confirm(tr("Send this transcript to the embedding model and store the resulting vectors locally? The server may forward text.",
   "Bu transkript embedding modeline gönderilip sonuçlar yerelde saklansın mı? Sunucu metni dışarı aktarabilir.")+
   "\n"+params.embedding+" · 127.0.0.1:"+params.port))return;
 indexing=true;studioRender();
 try{
  const r=await api("index",{id,embedding:params.embedding,port:params.port,key:params.key});
  if(view===id)await readPage();
  notify(r.parts+tr(" passages indexed"," bölüm dizine eklendi"))
 }finally{indexing=false;studioRender()}
}

function memoryDialog(){
 const box=dialog(tr("Ask history","Geçmişe sor"));
 const query=field(box,tr("Words or topic","Kelimeler veya konu"),val("query"));
 const kind=field(box,tr("Search method","Arama yöntemi"),"literal",
  [["literal",tr("Local keyword search","Yerel kelime araması")],["semantic",tr("Semantic · indexed sessions","Anlamsal · dizinli oturumlar")]]);
 const info=el("p");box.append(info);
 const emb=field(box,tr("Embedding model","Embedding modeli"),val("embedding")||session?.embedding||"");
 const refresh=()=>{
  const vector=kind.value==="semantic";
  emb.parentElement.hidden=!vector;
  info.textContent=vector?tr("Sends the query to your embedding server. Index notes under Assistant first. Port ",
    "Sorgu embedding sunucuna gider. Önce Asistan sekmesinden notları dizine ekle. Port ")+val("port"):
    tr("Search all saved text without a model.","Tüm kayıtları model kullanmadan ara.")
 };
 kind.onchange=refresh;refresh();
 const results=el("div",null,"matches");
 let ticket=0;
 const search=async()=>{
  const req=++ticket;
  results.replaceChildren(el("p",tr("Searching…","Aranıyor…")));
  const semantic=kind.value==="semantic",args={query:query.value,semantic};
  if(semantic)Object.assign(args,{port:Number(val("port")),embedding:emb.value,key:val("key")});
  try{
   const data=await api("search",args);
   if(req!==ticket)return;
   results.replaceChildren();
   if(!data.items.length){results.append(el("p",tr("No matches","Sonuç yok")));return}
   results.append(el("p",tr("Select up to six excerpts to ask the model. Open a timestamp to read the source.",
      "Modele sormak için en fazla altı alıntı seç. Kaynağı okumak için zamanına tıkla.")));
   const selected=[];
   data.items.forEach((item,i)=>{
     const card=el("div",null,"sourceCard");
     const pick=el("input");pick.type="checkbox";pick.setAttribute("aria-label","#"+(i+1));
     const top=el("div",null,"sourceHead");top.append(pick);
     const title=item.title+" · "+labelDate(item.created)+(item.source==="mic"?" · "+clock(item.start):"");
     button(top,title,async()=>{
       closeDialog();await openSession(item.id);following=false;$("follow").classList.remove("on");
       const line=$("rows").querySelector('[data-seq="'+item.seq+'"]');
       if(line){line.classList.add("targetLine");line.scrollIntoView({block:"center"})}
     },"");
     card.append(top,el("p",item.text));results.append(card);
     selected.push({pick,item})
   });
   const q=field(results,tr("Your question","Sorunu yaz"),query.value);
   const answer=el("div",null,"memoryAnswer");
   const ask=button(results,tr("Ask about selected text","Seçilen metinleri sor"),async()=>{
    const choices=selected.filter(s=>s.pick.checked).map(s=>s.item);
    const params=modelDetails();
    if(!choices.length||choices.length>6)throw Error(tr("Select 1–6 excerpts.","1–6 alıntı seç."));
    if(!params.model)throw Error(tr("Select a model under Assistant.","Asistan sekmesinden bir model seç."));
    if(!confirm(tr("Send the selected excerpts and question to ","Seçilen alıntılar ve soru gönderilsin mi? ")+params.model+" · 127.0.0.1:"+params.port))return;
    ask.disabled=true;
    answer.replaceChildren(el("p",tr("Waiting for model…","Yanıt bekleniyor…")));
    try{
      const data=await api("answer",{...params,question:q.value,refs:choices.map(r=>({id:r.id,seq:r.seq,offset:r.offset}))});
      answer.replaceChildren(el("pre",data.text));
      choices.forEach((r,i)=>answer.append(el("p","["+(i+1)+"] "+r.title+" · "+(r.source==="mic"?clock(r.start):labelDate(r.created)))));
      button(answer,tr("Copy answer","Yanıtı kopyala"),()=>clipboard(answer.innerText));
      answer.scrollIntoView({block:"nearest"})
    }catch(e){answer.textContent=e.message}
    finally{ask.disabled=false}
   },"outline full");
   results.append(answer)
  }catch(e){results.replaceChildren(el("p",e.message))}
 };
 button(box,tr("Search history","Geçmişte ara"),search,"primary");
 box.append(results);query.onkeydown=e=>{if(e.key==="Enter")search()};query.focus()
}

function shortcutList(){
 const box=dialog(tr("Shortcuts","Kısayollar"));
 box.append(el("p",tr("In the main window, outside text fields","Ana pencerede, metin alanlarının dışında")));
 for(const [key,name] of [
  ["Alt + C",tr("Captions","Altyazı")],["Alt + P",tr("Pause or resume","Duraklat veya sürdür")],
  ["Alt + M",tr("Bookmark","İşaretle")],["Alt + R",tr("Last moments","Son bölüm")],
  ["Alt + G",tr("Focus mode","Odak modu")],["Alt + S",tr("Stop and save","Bitir ve kaydet")]
 ]){
  const line=el("div",null,"shortcut");
  line.append(el("span",name),el("kbd",key));box.append(line)
 }
 box.append(el("hr"),el("p",tr("To use from other apps, assign these commands in COSMIC keyboard settings. Existing bindings stay intact.",
  "Başka uygulamalardan kullanmak için bu komutları COSMIC klavye ayarlarına ata. Mevcut kısayolların korunur.")));
 for(const op of ["toggle","mark","pause","resume","stop","excerpt 30 --save","clip 30"]){
    const command='"'+setup.home+'/.local/bin/hex-helper" '+op;
    button(box,op+"  ⧉",()=>clipboard(command),"outline")
 }
}
function studioKeys(ev){
 if(!ev.altKey||ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.repeat||$("modal").open||$("creator").open)return;
 if(ev.target?.isContentEditable||["INPUT","TEXTAREA","SELECT"].includes(ev.target?.tagName))return;
 const id={KeyC:"captions",KeyP:"pause",KeyM:"bookmark",KeyR:"backward",KeyG:"compact",KeyS:"record"}[ev.code];
 if(!id||$(id).hidden||$(id).disabled||id==="record"&&(!ongoing()||job.state==="importing"))return;
 ev.preventDefault();$(id).click()
}
function studioBind(){
 action("captionStyle",captionStyleDialog);
 action("captions",toggleCaptions);action("shortcuts",shortcutList);
 action("backward",momentDialog);action("tail",momentDialog);
 action("memory",memoryDialog);action("liveToggle",startLive);
 action("stripStop",()=>{stopLive(!assistantJob?.active);studioRender()});
 action("stripSave",saveLive);
 action("indexNote",indexNote);
 action("removeIndex",async()=>{
  if(!session||!confirm(tr("Remove the local search vectors? The transcript stays.","Yerel arama dizini silinsin mi? Transkript kalır.")))return;
  await api("unindex",{id:view});await readPage();studioRender()
 });
 $("key").addEventListener("input",()=>stopLive());
 $("embedding").onchange=()=>{memorySettings.embedding=val("embedding").trim()};
 document.addEventListener("keydown",studioKeys);
 window.addEventListener("pagehide",()=>{stopLive();closeCaptions()})
}
function studioRender(){
 const mic=session?.source==="mic";
 $("backward").hidden=!mic||!ongoing();
 $("tail").hidden=!mic;
 const buffered=ongoing()&&job.buffer>0;
 const quiet=ongoing()&&job.state==="recording"&&job.silence>=7000;
 $("quiet").hidden=!quiet&&!buffered;
 const notices=[];
 if(quiet)notices.push(tr("Low input for ","Düşük ses seviyesi ")+Math.floor(job.silence/1000)+" s");
 if(buffered)notices.push(tr("Audio in memory ","Ses belleği ")+Math.floor(job.available/1000)+" / "+job.buffer+" s");
 set("quiet",notices.join("   ·   "));
 $("indexNote").disabled=!!indexing||!rows.length||ongoing();
 $("removeIndex").hidden=!session?.embedding||indexing;
 set("indexInfo",indexing?tr("Indexing…","Dizinleniyor…"):session?.embedding?tr("Indexed with ","Dizin modeli ")+session.embedding:"");
 if(!val("embedding")&&session?.embedding&&!memorySettings.embedding&&document.activeElement!==$("embedding"))$("embedding").value=session.embedding;
 liveView();captionDraw()
}

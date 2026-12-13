import React from "react";
import {useEffect,useRef,useState} from "react";
import {Activity,ArrowUpRight,BookOpen,BrainCircuit,Check,ChevronDown,ChevronRight,Clock3,FileText,Files,Globe2,LayoutDashboard,LogOut,Menu,MessageSquare,Plus,Search,Send,Settings2,ShieldCheck,Sparkles,Trash2,UploadCloud,X,Zap,Maximize,Minimize,Download} from "lucide-react";
const API="http://localhost:8000";
const welcome={role:"assistant",content:"Merhaba! Ben AskMyPDF. PDF belgelerini yükle, ardından içerikleri hakkında Türkçe veya İngilizce sorular sor. Yanıtlarımı ilgili belge ve sayfa numaralarıyla destekleyeceğim.",sources:[]};
export default function App(){
const [token,setToken]=useState(localStorage.getItem("askmypdf_token")||"");
const [email,setEmail]=useState("");
const [password,setPassword]=useState("");
const [authMode,setAuthMode]=useState("login");
 const [docs,setDocs]=useState([]),[stats,setStats]=useState({documents:0,chunks:0,pages:0}),[messages,setMessages]=useState([welcome]),[question,setQuestion]=useState(""),[busy,setBusy]=useState(false),[uploading,setUploading]=useState(false),[notice,setNotice]=useState(""),[view,setView]=useState("chat"),[language,setLanguage]=useState("TR"),[selected,setSelected]=useState(null),[evaluation,setEvaluation]=useState(null),[evaluating,setEvaluating]=useState(false),[mobile,setMobile]=useState(false),[docFilter,setDocFilter]=useState("");
 const inputRef=useRef(null),endRef=useRef(null);
 const [docSort,setDocSort]=useState("newest");
 const [activeDoc,setActiveDoc]=useState(null);
 const [previewUrl,setPreviewUrl]=useState("");
 const [pdfFullscreen,setPdfFullscreen]=useState(false);
 async function authenticate(e){
    e.preventDefault();
    setNotice("");

    const endpoint=authMode==="login"?"/api/auth/login":"/api/auth/register";

    try{
     const r=await fetch(API+endpoint,{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({email,password})
     });

     const data=await r.json();

     if(!r.ok)throw Error(data.detail||"Giriş işlemi başarısız");

     localStorage.setItem("askmypdf_token",data.access_token);
     setToken(data.access_token);
     setPassword("");
     setNotice("Başarıyla giriş yapıldı.");
    }catch(err){
     setNotice(err.message);
    }
   }
 const authHeaders={"Authorization":`Bearer ${token}`};
 async function refresh(){
    try{
     const [d,s]=await Promise.all([
      fetch(API+"/api/documents",{headers:authHeaders}),
      fetch(API+"/api/stats",{headers:authHeaders})
     ]);
     if(d.ok)setDocs(await d.json());
     if(s.ok)setStats(await s.json());
    }catch{}
   }
   useEffect(()=>{
    if(token){
     refresh();
    }else{
     setDocs([]);
     setStats({documents:0,chunks:0,pages:0});
    }
   },[token]);
 useEffect(()=>{endRef.current?.scrollIntoView({behavior:"smooth"})},[messages,busy]);
 async function upload(e){const list=[...(e.target.files||[])];if(!list.length)return;setUploading(true);setNotice("");const fd=new FormData();list.forEach(f=>fd.append("files",f));try{const r=await fetch(API+"/api/upload",{
    method:"POST",
    headers:authHeaders,
    body:fd
   });
   const data=await r.json();if(!r.ok)throw Error(data.detail||"Yükleme başarısız");await refresh();setNotice([data.message,...(data.warnings||[])].join(" · "));}catch(err){setNotice("Yükleme hatası: "+err.message+". Backend servisinin çalıştığını kontrol edin.")}finally{setUploading(false);e.target.value=""}}
   async function removeDoc(id){try{const r=await fetch(API+"/api/documents/"+id,{method:"DELETE",headers:authHeaders});;const d=await r.json();if(!r.ok)throw Error(d.detail);await refresh();setNotice(d.message)}catch(e){setNotice(e.message)}}
   async function openPreview(doc){
    try{
     setNotice("PDF yükleniyor...");

     const r=await fetch(
      API+"/api/documents/"+doc.id+"/preview",
      {headers:authHeaders}
     );

     if(!r.ok){
      const d=await r.json();
      throw Error(d.detail||"PDF açılamadı.");
     }

     const blob=await r.blob();
     const url=URL.createObjectURL(blob);

     setPreviewUrl(url);
     setActiveDoc(doc);
     setNotice("");
    }catch(e){
     setNotice(e.message);
    }
   }
 async function ask(e){e?.preventDefault();const q=question.trim();if(!q||busy)return;if(!docs.length){setNotice("Önce bir PDF yükleyin.");return}setMessages(m=>[...m,{role:"user",content:q}]);setQuestion("");setBusy(true);setSelected(null);try{const r=await fetch(API+"/api/ask",{method:"POST",headers:{
    "Content-Type":"application/json",
    ...authHeaders
   },body:JSON.stringify({question:q,top_k:5})});const d=await r.json();if(!r.ok)throw Error(d.detail||"Yanıt alınamadı");setMessages(m=>[...m,{role:"assistant",content:d.answer,sources:d.sources||[],mode:d.mode,latency:d.latency_ms}])}catch(e){setMessages(m=>[...m,{role:"assistant",content:"Bir hata oluştu: "+e.message,sources:[]}])}finally{setBusy(false)}}
 async function runEvaluation(){setEvaluating(true);setNotice("");try{const r=await fetch(API+"/api/evaluate",{method:"POST",headers:{
    "Content-Type":"application/json",
    ...authHeaders
   },body:JSON.stringify({top_k:5})});const d=await r.json();if(!r.ok)throw Error(d.detail||"Değerlendirme başarısız");setEvaluation(d);setView("evaluation")}catch(e){setNotice("Değerlendirme hatası: "+e.message)}finally{setEvaluating(false)}}
 const allSources=[...messages].reverse().find(m=>m.role==="assistant"&&m.sources?.length)?.sources||[];
 const filtered=docs
 .filter(d=>d.name.toLowerCase().includes(docFilter.toLowerCase()))
 .sort((a,b)=>{
  if(docSort==="name")return a.name.localeCompare(b.name,"tr");
  if(docSort==="oldest")return new Date(a.created_at)-new Date(b.created_at);
  return new Date(b.created_at)-new Date(a.created_at);
 });

 if(!token){
    return (
     <div className="shell auth-screen">
      <div className="auth-card">
       <div className="brand-icon"><BrainCircuit size={26}/></div>
       <h1>AskMy<span>PDF</span></h1>
       <p>Belgelerinle konuşmaya başla.</p>

       <form onSubmit={authenticate}>
        <input
         type="email"
         placeholder="E-posta adresi"
         value={email}
         onChange={e=>setEmail(e.target.value)}
         required
        />

        <input
         type="password"
         placeholder="Şifre"
         value={password}
         onChange={e=>setPassword(e.target.value)}
         required
        />

        <button type="submit">
         {authMode==="login"?"Giriş Yap":"Hesap Oluştur"}
        </button>
       </form>

       {notice&&<p>{notice}</p>}

       <button
        className="auth-switch"
        onClick={()=>setAuthMode(authMode==="login"?"register":"login")}
       >
        {authMode==="login"?"Hesabın yok mu? Kayıt ol":"Zaten hesabın var mı? Giriş yap"}
       </button>
      </div>
     </div>
    );
   }
 return <div className="shell">
  <aside className={`sidebar ${mobile?"open":""}`}>
   <div className="brand"><div className="brand-icon"><BrainCircuit size={21}/></div><div><b>AskMy<span>PDF</span></b><small>DOCUMENT INTELLIGENCE</small></div><button className="mobile-x" onClick={()=>setMobile(false)}><X size={17}/></button></div>
   <button className="new-chat" onClick={()=>{setMessages([welcome]);setView("chat");setSelected(null)}}><Plus size={16}/> Yeni sohbet <kbd>⌘ K</kbd></button>
   <div className="nav-label">MENÜ</div>
   <button className={`nav-item ${view==="chat"?"active":""}`} onClick={()=>{setView("chat");setMobile(false)}}><MessageSquare size={16}/> PDF ile sohbet</button>
   <button className={`nav-item ${view==="evaluation"?"active":""}`} onClick={()=>{setView("evaluation");setMobile(false)}}><Activity size={16}/> Performans değerlendirme</button>
   <div className="section-head"><span>ÇALIŞMA ALANI</span><span className="counter">{docs.length}</span></div>
   <div className="doc-search"><Search size={13}/><input value={docFilter} onChange={e=>setDocFilter(e.target.value)} placeholder="Belge ara..."/></div>
   <div className="doc-sort">
 <select value={docSort} onChange={e=>setDocSort(e.target.value)}>
  <option value="newest">En yeni</option>
  <option value="oldest">En eski</option>
  <option value="name">İsme göre</option>
 </select>
</div>
   <div className="documents">
    {filtered.length?filtered.map(d=><div
 className="doc-row"
 key={d.id}
 onClick={()=>openPreview(d)}
 style={{cursor:"pointer"}}
><div className="pdf-symbol"><FileText size={15}/></div><div className="doc-info"><b title={d.name}>{d.name}</b><small>{d.pages} sayfa · {d.chunks} parça</small></div><button
 className="delete"
 title="Belgeyi sil"
 onClick={e=>{
  e.stopPropagation();
  removeDoc(d.id);
 }}
><Trash2 size={13}/></button></div>):<div className="empty-doc">{docs.length?"Eşleşen belge yok":"Henüz PDF yüklenmedi"}</div>}
   </div>
   <label className={`upload ${uploading?"disabled":""}`}><UploadCloud size={16}/>{uploading?"Belgeler işleniyor...":"PDF yükle"}<input type="file" accept=".pdf,application/pdf" multiple hidden disabled={uploading} onChange={upload}/></label>
   <div className="side-spacer"/>
   <div className="storage"><ShieldCheck size={15}/><span>Belgeler yerel veritabanında saklanır.</span></div>
   <div className="user">
 <div className="user-avatar">A</div>
 <div>
  <b>AskMyPDF Workspace</b>
  <small>Bitirme projesi</small>
 </div>
 <button
  title="Çıkış yap"
  onClick={()=>{
   localStorage.removeItem("askmypdf_token");
   setToken("");
   setDocs([]);
   setMessages([welcome]);
   setView("chat");
  }}
 >
  <LogOut size={16}/>
 </button>
</div>
  </aside>
  <main className="main">
   <header className="topbar"><div className="crumb"><button className="hamburger" onClick={()=>setMobile(true)}><Menu size={18}/></button><span>Workspace</span><ChevronRight size={13}/><b>{view==="chat"?"PDF ile sohbet":"Performans değerlendirme"}</b></div><div className="top-right"><div className="lang"><Globe2 size={14}/><button className={language==="TR"?"chosen":""} onClick={()=>setLanguage("TR")}>TR</button><i/><button className={language==="EN"?"chosen":""} onClick={()=>setLanguage("EN")}>EN</button></div><span className="status"><i/> Sistem hazır</span></div></header>
   {view==="chat"?<div className="content-grid">
    <section className="chat-area">
     <div className="hero"><div><div className="eyebrow"><span/> AI DOCUMENT ASSISTANT</div><h1>Belgelerinle <em>konuş.</em></h1><p>PDF'lerini yükle. Bilgiyi saniyeler içinde bul, kaynaklarıyla doğrula.</p></div><div className="engine"><span><Sparkles size={14}/></span><div><b>RAG ENGINE</b><small>Semantic retrieval</small></div><ChevronDown size={13}/></div></div>
     {!docs.length&&<div className="welcome-card"><div className="welcome-art"><Files size={24}/><Sparkles size={13}/></div><div><b>İlk PDF'ini yükleyerek başla</b><p>Bir veya daha fazla PDF ekle. AskMyPDF belgelerini analiz ederek aranabilir hale getirsin.</p></div><label className="choose-file">Dosya seç <Plus size={14}/><input type="file" accept=".pdf,application/pdf" multiple hidden onChange={upload}/></label></div>}
     <div className="messages">{messages.map((m,i)=><div className={`message ${m.role}`} key={i}><div className={`msg-avatar ${m.role}`}>{m.role==="assistant"?<BrainCircuit size={16}/>:"S"}</div><div className="msg-content"><div className="msg-name">{m.role==="assistant"?"AskMyPDF":"Sen"} <span>· {m.role==="assistant"?"AI Asistan":"Kullanıcı"}</span>{m.latency&&<small><Clock3 size={11}/> {m.latency} ms</small>}</div><div className="msg-text">{m.content}</div>{m.sources?.length>0&&<div className="citations">{m.sources.map((s,j)=><button className={`citation ${selected?.key===`${i}-${j}`?"selected":""}`} key={j} onClick={()=>setSelected({key:`${i}-${j}`,source:s})}><FileText size={12}/><span>{s.document}</span><b>Sayfa {s.page}</b></button>)}</div>}{m.mode==="evidence_only"&&<div className="fallback-note"><ShieldCheck size={12}/> API anahtarı yok · Kaynak metin gösterimi</div>}</div></div>)}{busy&&<div className="message"><div className="msg-avatar assistant"><BrainCircuit size={16}/></div><div className="msg-content"><div className="msg-name">AskMyPDF <span>· Kaynaklar taranıyor</span></div><div className="typing"><i/><i/><i/></div></div></div>}<div ref={endRef}/></div>
     <div className="composer-wrap"><form className="composer" onSubmit={ask}><textarea ref={inputRef} rows={1} value={question} onChange={e=>setQuestion(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();ask()}}} placeholder="Belgelerin hakkında bir soru sor... (Türkçe veya English)"/><div className="composer-bottom"><span><kbd>Enter</kbd> gönder · <kbd>Shift + Enter</kbd> yeni satır</span><button disabled={!question.trim()||busy}><Send size={15}/></button></div></form><p className="disclaimer">AskMyPDF yanıtları yüklediğin belgelerdeki bilgilere dayanır. Önemli bilgileri orijinal kaynaktan doğrula.</p></div>
    </section>
    <aside className="sources"><div className="sources-title"><div><small>REFERANSLAR</small><h3>Kaynak belgeler</h3></div><BookOpen size={17}/></div>
     {selected?<div className="source-detail"><div className="detail-icon"><FileText size={21}/></div><b>{selected.source.document}</b><span className="page-pill">Sayfa {selected.source.page}</span><div className="score-line"><span>Anlamsal benzerlik</span><b>{Math.round(selected.source.score*100)}%</b></div><div className="track"><i style={{width:`${Math.max(0,Math.min(100,selected.source.score*100))}%`}}/></div><p>{selected.source.text}</p><button className="back" onClick={()=>setSelected(null)}>← Kaynak listesine dön</button></div>:allSources.length?<><p className="source-intro">Son yanıtı destekleyen en ilgili metin parçaları.</p>{allSources.map((s,i)=><button className="source-card" key={i} onClick={()=>{const mi=messages.map(m=>m.role==="assistant"&&m.sources?.length).lastIndexOf(true);setSelected({key:`${mi}-${i}`,source:s})}}><div className="source-card-top"><div className="pdf-symbol"><FileText size={14}/></div><span className="page-pill">Sayfa {s.page}</span></div><b>{s.document}</b><p>{s.text.slice(0,145)}{s.text.length>145?"…":""}</p><div className="source-card-foot"><span><ShieldCheck size={12}/> Kaynak eşleşmesi</span><b>{Math.round(s.score*100)}%</b></div></button>)}</>:<div className="no-source"><div className="book-art"><BookOpen size={24}/><Sparkles size={13}/></div><b>Kaynaklar burada görünecek</b><p>Soru sorduğunda kullanılan PDF bölümleri ve sayfa numaraları burada listelenecek.</p></div>}
     <div className="source-assurance"><ShieldCheck size={15}/><div><b>Kaynak odaklı yanıtlar</b><small>Her cevap ilgili belge parçalarıyla desteklenir.</small></div></div>
    </aside>
   </div>:<section className="evaluation-page">
    <div className="eval-heading"><div><div className="eyebrow"><span/> MODEL EVALUATION</div><h1>Performans <em>merkezi.</em></h1><p>RAG sisteminin başarısını anahtar kelime aramasıyla karşılaştır.</p></div><button className="run-eval" onClick={runEvaluation} disabled={evaluating||!docs.length}>{evaluating?"Testler çalışıyor...":<><Zap size={15}/> Değerlendirmeyi çalıştır</>}</button></div>
    <div className="stat-grid"><Stat icon={<Files/>} label="Yüklenen PDF" value={stats.documents}/><Stat icon={<FileText/>} label="Metin parçaları" value={stats.chunks}/><Stat icon={<BookOpen/>} label="Toplam sayfa" value={stats.pages}/><Stat icon={<BrainCircuit/>} label="Arama yöntemi" value="Semantic" compact/></div>
    {evaluation?<><div className="results-head"><div><h2>Test sonuçları</h2><p>{evaluation.total_questions} soru · Top-K: {evaluation.top_k}</p></div><span className="result-tag"><Check size={13}/> Tamamlandı</span></div><div className="metric-grid"><Metric label="Semantic Hit@K" value={evaluation.semantic_hit_at_k} hint="RAG arama başarısı"/><Metric label="Keyword Hit@K" value={evaluation.keyword_hit_at_k} hint="Anahtar kelime baseline"/><Metric label="Precision@K" value={evaluation.precision_at_k} hint="İlgili sonuç oranı"/><Metric label="MRR" value={evaluation.mrr} hint="İlk doğru sonucun sırası"/><Metric label="Ort. arama süresi" value={`${evaluation.average_retrieval_latency_ms} ms`} hint="Sorgu başına süre"/><Metric label="Cevap kelime kapsamı" value={evaluation.average_answer_keyword_coverage??"—"} hint="Beklenen cevap terimlerinin kapsamı"/></div><div className="case-table"><h3>Soru bazlı sonuçlar</h3>{evaluation.details.map((d,i)=><div className="case-row" key={i}><span className="case-number">{String(i+1).padStart(2,"0")}</span><div className="case-question"><b>{d.question}</b><small>Semantic: {d.semantic_hit?"Başarılı":"Başarısız"} · Keyword: {d.keyword_hit?"Başarılı":"Başarısız"}</small></div><span className={d.semantic_hit?"pass":"fail"}>{d.semantic_hit?"Hit":"Miss"}</span></div>)}</div><p className="metric-note">{evaluation.metric_note}</p></>:<div className="eval-empty"><div><Activity size={27}/></div><h3>Henüz değerlendirme yapılmadı</h3><p>Önce PDF belgelerini yükle. Ardından test soru setiyle anlamsal arama ve anahtar kelime aramasının sonuçlarını karşılaştır.</p><div className="eval-steps"><span><b>01</b> PDF yükle</span><ChevronRight size={14}/><span><b>02</b> Test soruları</span><ChevronRight size={14}/><span><b>03</b> Metrikleri incele</span></div></div>}
    <div className="eval-foot"><ShieldCheck size={14}/> Değerlendirme sonuçları, backend/evaluation/questions.json içindeki etiketli sorulara bağlıdır. Örnek soruları kendi PDF belgelerine göre düzenlemelisin.</div>
   </section>}
  </main>
  {activeDoc&&(
   <div className="modal-backdrop" onClick={()=>setActiveDoc(null)}>
    <div className="doc-modal" onClick={e=>e.stopPropagation()}>
     <button className="modal-close" onClick={()=>setActiveDoc(null)}>
      <X size={18}/>
     </button>

     <div className="detail-icon">
      <FileText size={24}/>
     </div>

     <h2>{activeDoc.name}</h2>
     <p className="modal-subtitle">PDF belge detayları</p>
     <div className={`pdf-preview ${pdfFullscreen?"fullscreen":""}`}>
     <div className="pdf-toolbar">
  <span>PDF Önizleme</span>

  <div className="pdf-toolbar-actions">
   <button
    onClick={()=>{
     const link=document.createElement("a");
     link.href=previewUrl;
     link.download=activeDoc.name;
     link.click();
    }}
    title="PDF indir"
   >
    <Download size={17}/>
   </button>

   <button
    onClick={()=>setPdfFullscreen(!pdfFullscreen)}
    title="Tam ekran"
   >
    {pdfFullscreen?<Minimize size={17}/>:<Maximize size={17}/>}
   </button>
  </div>
 </div>

 <iframe
  src={previewUrl}
  title={activeDoc.name}
  width="100%"
  height="500"
 />
</div>

     <div className="doc-modal-stats">
      <div>
       <b>{activeDoc.pages}</b>
       <small>Sayfa</small>
      </div>
      <div>
       <b>{activeDoc.chunks}</b>
       <small>Metin parçası</small>
      </div>
     </div>

     <p className="modal-date">
      Yüklenme tarihi: {activeDoc.created_at?new Date(activeDoc.created_at).toLocaleString("tr-TR"):"Bilinmiyor"}
     </p>

     <button className="modal-delete" onClick={()=>{
      const id=activeDoc.id;
      setActiveDoc(null);
      removeDoc(id);
     }}>
      <Trash2 size={15}/> Belgeyi sil
     </button>
    </div>
   </div>
  )}
  {notice&&<div className="toast">{notice}<button onClick={()=>setNotice("")}><X size={14}/></button></div>}
 </div>
}
function Stat({icon,label,value,compact}){return <div className="stat"><div className="stat-icon">{icon}</div><div><small>{label}</small><b className={compact?"word":""}>{value}</b></div></div>}
function Metric({label,value,hint}){let display=typeof value==="number"&&value<=1?`${Math.round(value*100)}%`:value;return <div className="metric"><small>{label}</small><b>{display}</b><span>{hint}</span></div>}

import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import api from '../lib/api'

type Tab = 'overview'|'documents'|'boq'|'compliance'|'rfq'|'pricing'|'audit'

export default function TenderDetail(){
  const {id}=useParams()
  const [t,setT]=useState<any>(null)
  const [docs,setDocs]=useState<any[]>([])
  const [file,setFile]=useState<File|null>(null)
  const [status,setStatus]=useState<string>('')
  const [err,setErr]=useState<string|null>(null)
  const [tab,setTab]=useState<Tab>('overview')
  const [boq,setBoq]=useState<any>(null)
  const [boqForm,setBoqForm]=useState<any>({item_number:'', description:'', unit:'', quantity:'', unit_price:''})
  const [compliance,setCompliance]=useState<any>(null)
  const [rfqs,setRfqs]=useState<any[]>([])
  const [suppliers,setSuppliers]=useState<any[]>([])
  const [rfqForm,setRfqForm]=useState<any>({supplier_id:'', quote_deadline:''})
  const [pricingInfo,setPricingInfo]=useState<any>(null)
  const [audit,setAudit]=useState<any[]>([])
  const [subAudit,setSubAudit]=useState<any>(null)

  const load=async()=>{
    const r=await api.get(`/api/v1/tenders/${id}`); setT(r.data); setStatus(r.data.status)
    const d=await api.get(`/api/v1/tenders/${id}/documents`); setDocs(d.data.items)
    try{ const b=await api.get(`/api/v1/tenders/${id}/boq`); setBoq(b.data)}catch{}
    try{ const c=await api.get(`/api/v1/tenders/${id}/compliance`); setCompliance(c.data)}catch{}
    try{ const f=await api.get(`/api/v1/rfqs`,{params:{tender_id:id}}); setRfqs(f.data.items)}catch{}
    try{ const s=await api.get(`/api/v1/suppliers`); setSuppliers(s.data.items)}catch{}
    try{ const p=await api.get(`/api/v1/pricing/explainer`); setPricingInfo(p.data)}catch{}
    try{ const a=await api.get(`/api/v1/audit`); setAudit(a.data.items.slice(0,10))}catch{}
  }
  useEffect(()=>{ load().catch(e=>setErr(e.message)) },[id])

  const upload=async()=>{
    if(!file) return
    const fd=new FormData(); fd.append('file', file)
    try{ await api.post(`/api/v1/tenders/${id}/documents`, fd, {headers:{'Content-Type':'multipart/form-data'}}); setFile(null); await load(); }catch(e:any){ alert(e.response?.data?.detail || e.message) }
  }
  const runOcr=async()=>{
    try{
      const r=await api.post(`/api/v1/tenders/${id}/ocr`)
      alert(`OCR Done (DEVELOPMENT PROVIDER)\n\nPages: ${r.data.documents[0]?.pages}\nConfidence: ${r.data.documents[0]?.confidence?.toFixed(2)}\n\nExtractions:\n${r.data.extractions.map((e:any)=>`${e.field}: ${e.value} (p${e.page} ${e.confidence*100|0}%)`).join('\n')}`)
      await load()
    }catch(e:any){ alert(e.response?.data?.detail || e.message) }
  }
  const updateStatus=async()=>{
    try{ await api.put(`/api/v1/tenders/${id}`, {status}); await load(); }catch(e:any){ alert(e.response?.data?.detail || e.message) }
  }
  const addBoq=async(e:React.FormEvent)=>{
    e.preventDefault()
    try{
      const payload:any={...boqForm}
      if(payload.quantity) payload.quantity=parseFloat(payload.quantity)
      if(payload.unit_price) payload.unit_price=parseFloat(payload.unit_price)
      if(payload.item_number==='') delete payload.item_number
      await api.post(`/api/v1/tenders/${id}/boq`, payload)
      setBoqForm({item_number:'', description:'', unit:'', quantity:'', unit_price:''})
      await load()
    }catch(e:any){alert(e.response?.data?.detail || e.message)}
  }
  const createRfq=async(e:React.FormEvent)=>{
    e.preventDefault()
    try{
      const boqIds=(boq?.items||[]).slice(0,3).map((b:any)=>b.id)
      await api.post(`/api/v1/rfqs`, {supplier_id: rfqForm.supplier_id, tender_id: id, boq_item_ids: boqIds, quote_deadline: rfqForm.quote_deadline || null})
      await load()
    }catch(e:any){alert(e.response?.data?.detail || e.message)}
  }
  const sendRfq=async(rfqId:string)=>{
    try{
      const r=await api.post(`/api/v1/rfqs/${rfqId}/send`)
      alert(`RFQ sent!\n\nWhatsApp:\n${r.data.whatsapp_message}\n\nEmail draft:\n${r.data.email_draft}`)
      await load()
    }catch(e:any){alert(e.response?.data?.detail || e.message)}
  }
  const runSubmissionAudit=async()=>{
    try{
      const r=await api.get(`/api/v1/tenders/${id}/submission-audit`)
      setSubAudit(r.data)
    }catch(e:any){alert(e.response?.data?.detail || e.message)}
  }
  const markReady=async()=>{
    try{
      await api.post(`/api/v1/tenders/${id}/readiness`)
      alert('Tender marked READY — submission package can be assembled')
      await load()
    }catch(e:any){ alert(e.response?.data?.errors ? JSON.stringify(e.response.data.detail.errors) : e.response?.data?.detail || e.message) }
  }

  if(err) return <div className="p-6">Error: {err}</div>
  if(!t) return <div className="p-6">Loading…</div>

  const TabBtn=({k,label}:{k:Tab,label:string})=>(
    <button onClick={()=>setTab(k)} className={`px-3 py-1.5 rounded-full text-sm font-semibold border ${tab===k?'bg-[#0d2a54] text-white border-[#0d2a54]':'bg-white border-slate-200'}`}>{label}</button>
  )

  return (
    <div className="p-4 md:p-6 max-w-[1300px] mx-auto space-y-4">
      <Link to="/tenders" className="text-sm text-slate-600 hover:underline">← Back to tenders</Link>

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
        <div className="bg-[#0d2a54] text-white p-5">
          <div className="text-xs font-mono tracking-widest text-white/70">{t.tender_number}</div>
          <h1 className="text-xl font-black mt-1">{t.title}</h1>
          <div className="text-sm text-white/80 mt-1">{t.procuring_entity || '—'} {t.source?`• ${t.source}`:''} • Closing {t.closing_date || '—'} {t.closing_time || ''} • {t.currency} • {t.estimated_value?`NAD ${t.estimated_value}`:''}</div>
        </div>
        <div className="p-4 flex flex-wrap gap-2 border-b border-slate-100">
          <TabBtn k="overview" label="Overview" />
          <TabBtn k="documents" label={`Documents (${docs.length})`} />
          <TabBtn k="boq" label={`BoQ (${boq?.total ?? 0})`} />
          <TabBtn k="compliance" label="Compliance" />
          <TabBtn k="rfq" label={`RFQs (${rfqs.length})`} />
          <TabBtn k="pricing" label="Pricing" />
          <TabBtn k="audit" label="Audit" />
        </div>

        {tab==='overview' && (
          <div className="p-5 space-y-4">
            <div className="grid md:grid-cols-4 gap-4">
              <div className="border rounded-xl p-3"><div className="text-[11px] tracking-widest font-semibold text-slate-500">STATUS</div><div className="font-bold mt-1">{t.status}</div><select value={status} onChange={e=>setStatus(e.target.value)} className="mt-2 w-full border rounded-lg px-2 py-1.5 text-sm">{["DISCOVERED","SCREENING","REVIEWING","BID_NO_BID","DOCUMENT_ANALYSIS","RFQS_SENT","PRICING","COMPLIANCE","INTERNAL_REVIEW","READY","SUBMITTED","AWAITING_AWARD","AWARDED","LOST","CANCELLED","WITHDRAWN"].map(s=> <option key={s} value={s}>{s}</option>)} </select><button onClick={updateStatus} className="mt-2 w-full bg-slate-900 text-white rounded-lg py-1.5 text-sm font-semibold">Update</button></div>
              <div className="border rounded-xl p-3"><div className="text-[11px] tracking-widest font-semibold text-slate-500">BID SCORE</div><div className="text-2xl font-black mt-1">{t.bid_score ?? '—'}<span className="text-sm font-normal text-slate-500">/100</span></div><div className="text-xs text-slate-500 mt-1">Phase 4 — relevance + compliance + pricing</div></div>
              <div className="border rounded-xl p-3"><div className="text-[11px] tracking-widest font-semibold text-slate-500">RISK</div><div className="font-bold mt-1">{t.risk_score || 'MEDIUM (mock)'}</div><div className="text-xs text-slate-500 mt-1">Overall • Compliance • Pricing • Delivery</div></div>
              <div className="border rounded-xl p-3"><div className="text-[11px] tracking-widest font-semibold text-slate-500">EST. VALUE</div><div className="font-bold mt-1">NAD {t.estimated_value ?? '—'}</div><div className="text-xs text-slate-500 mt-1">Countdown: {t.closing_date?`closes ${t.closing_date}`:'no date'}</div></div>
            </div>
            <div className="grid md:grid-cols-4 gap-3">
              {[
                {k:'DOCUMENTS', v: docs.length?`${Math.round(docs.length/2*100)}%`:'0%', c: docs.length?'bg-emerald-500':'bg-slate-300', w: docs.length? '60%':'0%'},
                {k:'COMPLIANCE', v: compliance?`${Math.round((compliance.summary?.PASS||0)/compliance.total*100)}%`:'—', c: 'bg-amber-500', w: compliance?`${Math.round((compliance.summary?.PASS||0)/compliance.total*100)}%`:'0%'},
                {k:'PRICING', v: boq? `${boq.unpriced===0 && boq.total>0?'100%': boq.total? `${Math.round((boq.total-boq.unpriced)/boq.total*100)}%`:'0%'}`:'—', c: 'bg-blue-500', w: boq? `${boq.total?Math.round((boq.total-boq.unpriced)/boq.total*100):0}%`:'0%'},
                {k:'RFQs', v: rfqs.length?`${rfqs.length} sent`:'0', c: 'bg-slate-900', w: rfqs.length?'80%':'0%'},
              ].map(x=>(
                <div key={x.k} className="border rounded-xl p-3">
                  <div className="text-xs font-semibold text-slate-500">{x.k}</div>
                  <div className="mt-2 h-2 bg-slate-100 rounded-full overflow-hidden"><div className={`h-2 ${x.c}`} style={{width: x.w}} /></div>
                  <div className="text-xs mt-1">{x.v}</div>
                </div>
              ))}
            </div>
            {compliance && compliance.summary.MISSING>0 && <div className="bg-red-50 border border-red-200 rounded-xl p-3 text-sm flex gap-2"><span>🔴</span><span>{compliance.summary.MISSING} mandatory documents missing — see Compliance tab</span></div>}
            {boq && boq.unpriced>0 && <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-sm">⚠️ {boq.unpriced} BoQ item(s) unpriced — PRICE NOT VERIFIED</div>}
            <div className="border border-slate-200 rounded-xl p-4 bg-slate-50">
              <div className="flex justify-between items-center"><h4 className="font-bold text-sm">Final Submission Audit (§27)</h4><button onClick={runSubmissionAudit} className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm font-semibold">Run Audit</button></div>
              {!subAudit && <div className="text-xs text-slate-500 mt-2">Checks: documents • mandatory compliance • BoQ pricing • totals recalculated • closing date • submission method — blocks READY on critical failures</div>}
              {subAudit && (
                <div className="mt-3 space-y-2">
                  <div className={`text-sm font-bold px-3 py-2 rounded-xl border ${subAudit.can_mark_ready?'bg-emerald-50 border-emerald-200 text-emerald-800':'bg-red-50 border-red-200 text-red-800'}`}>{subAudit.audit_status} — {subAudit.can_mark_ready?'Ready for submission':'Fix errors first'}</div>
                  {subAudit.errors.length>0 && <div className="bg-white border border-red-200 rounded-xl p-3"><div className="text-xs font-bold text-red-700">Errors ({subAudit.errors.length})</div><ul className="text-xs list-disc ml-4 mt-1 space-y-1">{subAudit.errors.map((e:string,i:number)=><li key={i}>{e}</li>)}</ul></div>}
                  {subAudit.warnings.length>0 && <div className="bg-white border border-amber-200 rounded-xl p-3"><div className="text-xs font-bold text-amber-700">Warnings ({subAudit.warnings.length})</div><ul className="text-xs list-disc ml-4 mt-1 space-y-1">{subAudit.warnings.map((e:string,i:number)=><li key={i}>{e}</li>)}</ul></div>}
                  <div className="text-xs text-slate-600">Docs: {subAudit.checks.documents} • BoQ: {subAudit.checks.boq_total} (unpriced {subAudit.checks.boq_unpriced}) • Compliance missing: {subAudit.checks.compliance_missing}</div>
                  <div className="flex gap-2 mt-2"><button onClick={markReady} disabled={!subAudit.can_mark_ready} className="bg-[#0d2a54] text-white rounded-lg px-4 py-2 text-sm font-semibold disabled:opacity-40 disabled:cursor-not-allowed">Mark READY (§27 human approval)</button><span className="text-xs text-slate-500 self-center">{subAudit.rule}</span></div>
                </div>
              )}
            </div>
          </div>
        )}

        {tab==='documents' && (
          <div className="p-5 space-y-4">
            <div className="flex gap-2">
              <input type="file" onChange={e=>setFile(e.target.files?.[0]||null)} className="flex-1 border border-slate-200 rounded-xl px-3 py-2 text-sm" />
              <button onClick={upload} disabled={!file} className="bg-[#0d2a54] text-white rounded-xl px-4 py-2 text-sm font-semibold disabled:opacity-50">Upload</button>
              <button onClick={runOcr} className="bg-white border border-slate-200 rounded-xl px-4 py-2 text-sm font-semibold">Run OCR (mock)</button>
            </div>
            <p className="text-xs text-slate-500">PDF / DOCX / XLSX / JPEG / PNG / TIFF • SHA256 dedup • OCR pipeline: QUALITY → PREPROCESS → OCR → LAYOUT → TABLE → EXTRACTION → CONFIDENCE → REVIEW (DEVELOPMENT PROVIDER, swap via OCRProvider)</p>
            <div className="space-y-2">
              {docs.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No documents yet — upload the tender book to start extraction.</div>}
              {docs.map(d=>(
                <div key={d.id} className="border border-slate-200 rounded-xl p-3 flex justify-between items-center">
                  <div><div className="font-medium text-sm">{d.filename}</div><div className="text-xs text-slate-500 font-mono">{d.mime_type} • {(d.size_bytes/1024).toFixed(1)} KB • {d.ocr_status}</div></div>
                  <span className={`text-[11px] font-bold px-2 py-1 rounded-full border ${d.ocr_status==='PENDING'?'bg-amber-50 border-amber-200 text-amber-700':'bg-emerald-50 border-emerald-200 text-emerald-700'}`}>{d.ocr_status}</span>
                </div>
              ))}
            </div>
            <div className="border rounded-xl p-3 bg-slate-50">
              <div className="text-xs font-semibold tracking-widest text-slate-500">EVIDENCE EXAMPLE (Phase 3)</div>
              <div className="text-sm mt-1">Closing Date: <b>{t.closing_date || 'UNKNOWN'}</b> • Source: Tender Document • Page: 4 • Confidence: 98% • Status: {t.closing_date?'Verified':'UNKNOWN — HUMAN VERIFICATION REQUIRED'}</div>
            </div>
          </div>
        )}

        {tab==='boq' && (
          <div className="p-5 space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="font-bold">Bill of Quantities</h3>
              <div className="text-sm">Subtotal NAD {boq?.subtotal_excl?.toFixed(2) ?? '0.00'} • VAT NAD {boq?.vat?.toFixed(2) ?? '0.00'} • Total NAD {boq?.grand_total?.toFixed(2) ?? '0.00'} • {boq?.unpriced ?? 0} unpriced</div>
            </div>
            <form onSubmit={addBoq} className="grid md:grid-cols-6 gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <input value={boqForm.item_number} onChange={e=>setBoqForm({...boqForm,item_number:e.target.value})} placeholder="No." className="border rounded-lg px-2 py-2 text-sm" />
              <input value={boqForm.description} onChange={e=>setBoqForm({...boqForm,description:e.target.value})} placeholder="Description *" required className="border rounded-lg px-2 py-2 text-sm md:col-span-2" />
              <input value={boqForm.unit} onChange={e=>setBoqForm({...boqForm,unit:e.target.value})} placeholder="Unit" className="border rounded-lg px-2 py-2 text-sm" />
              <input value={boqForm.quantity} onChange={e=>setBoqForm({...boqForm,quantity:e.target.value})} placeholder="Qty" type="number" step="0.001" className="border rounded-lg px-2 py-2 text-sm" />
              <input value={boqForm.unit_price} onChange={e=>setBoqForm({...boqForm,unit_price:e.target.value})} placeholder="Unit Price NAD" type="number" step="0.01" className="border rounded-lg px-2 py-2 text-sm" />
              <button className="bg-[#0d2a54] text-white rounded-lg px-3 py-2 text-sm font-semibold md:col-span-6">Add BoQ item (Quantity×Price auto-calc, never LLM)</button>
            </form>
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs"><tr><th className="p-2 text-left">#</th><th className="p-2 text-left">Description</th><th className="p-2">Qty</th><th className="p-2">Unit</th><th className="p-2">Unit Price</th><th className="p-2">Total</th><th className="p-2">Status</th></tr></thead>
                <tbody>
                  {(boq?.items||[]).map((b:any)=>(
                    <tr key={b.id} className="border-t border-slate-100"><td className="p-2">{b.item_number || '—'}</td><td className="p-2"><div className="font-medium">{b.description}</div><div className="text-xs text-slate-500">{b.specification || ''}</div></td><td className="p-2 text-center">{b.quantity ?? '—'}</td><td className="p-2 text-center">{b.unit || '—'}</td><td className="p-2 text-right">{b.unit_price!=null?`NAD ${b.unit_price}`:<span className="text-red-600 font-bold">PRICE NOT VERIFIED</span>}</td><td className="p-2 text-right">{b.total_price!=null?`NAD ${b.total_price}`:'—'}</td><td className="p-2 text-center"><span className={`text-[11px] font-bold px-2 py-1 rounded-full border ${b.status==='PRICED'?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-red-50 border-red-200 text-red-700'}`}>{b.status}</span></td></tr>
                  ))}
                  {(!boq || boq.items.length===0) && <tr><td colSpan={7} className="p-6 text-center text-slate-500 text-sm">No BoQ items — add 20mm PVC Pipe 500 Length @ NAD 45.50 to test landed cost + margin</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="text-xs text-slate-500">Totals recalculated deterministically in code — never trust OCR totals (§36). Use Bulk CSV import at POST /api/v1/tenders/{id}/boq/bulk</div>
          </div>
        )}

        {tab==='compliance' && (
          <div className="p-5 space-y-3">
            <div className="flex justify-between items-center"><h3 className="font-bold">Compliance Matrix</h3><button onClick={async()=>{await api.post(`/api/v1/tenders/${id}/compliance/evaluate`); await load()}} className="bg-white border border-slate-200 rounded-xl px-3 py-1.5 text-sm font-semibold">Re-evaluate</button></div>
            <div className="text-sm text-slate-500">Company: <b>{compliance?.company_name || '—'}</b> • Deterministic checks against company certificates (not LLM)</div>
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-sm"><thead className="bg-slate-50 text-xs"><tr><th className="p-2 text-left">Requirement</th><th className="p-2">Mandatory</th><th className="p-2">Status</th><th className="p-2">Expiry</th></tr></thead>
                <tbody>
                  {(compliance?.requirements||[]).map((r:any)=>(
                    <tr key={r.id} className="border-t border-slate-100"><td className="p-2"><div className="font-medium">{r.requirement}</div><div className="text-xs text-slate-500">{r.source_page?`Page ${r.source_page}`:''}</div></td><td className="p-2 text-center">{r.mandatory?'YES':'—'}</td><td className="p-2 text-center"><span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${r.status==='PASS'?'bg-emerald-50 border-emerald-200 text-emerald-700': r.status==='MISSING'?'bg-red-50 border-red-200 text-red-700': r.status==='EXPIRED'?'bg-red-100 border-red-300 text-red-800': r.status==='EXPIRING'?'bg-amber-50 border-amber-200 text-amber-700':'bg-slate-50 border-slate-200'}`}>{r.status}</span></td><td className="p-2 text-center text-xs">{r.expiry_date || '—'}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            {compliance && <div className="flex gap-2 text-xs"><span className="px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200">PASS {compliance.summary.PASS}</span><span className="px-2.5 py-1 rounded-full bg-red-50 border border-red-200">MISSING {compliance.summary.MISSING}</span><span className="px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200">REVIEW {compliance.summary.REVIEW_REQUIRED}</span></div>}
            <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 text-sm">Expiry alerts: 90/60/30/14/7 days • Add certificates in Companies → Documents (future) • Banking & Tax compliance tracked</div>
          </div>
        )}

        {tab==='rfq' && (
          <div className="p-5 space-y-4">
            <h3 className="font-bold">RFQs & Supplier Quotes (§30-31)</h3>
            <form onSubmit={createRfq} className="flex flex-wrap gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <select value={rfqForm.supplier_id} onChange={e=>setRfqForm({...rfqForm, supplier_id:e.target.value})} className="border rounded-lg px-3 py-2 text-sm flex-1 min-w-[200px]" required><option value="">Select supplier *</option>{suppliers.map((s:any)=><option key={s.id} value={s.id}>{s.company_name} — {s.location}</option>)}</select>
              <input type="date" value={rfqForm.quote_deadline} onChange={e=>setRfqForm({...rfqForm, quote_deadline:e.target.value})} className="border rounded-lg px-3 py-2 text-sm" />
              <button className="bg-[#0d2a54] text-white rounded-lg px-4 py-2 text-sm font-semibold">Create RFQ from BoQ (first 3 items)</button>
            </form>
            <div className="space-y-2">
              {rfqs.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No RFQs — create one above (needs supplier + BoQ items) → Send → WhatsApp/Email drafts generated (human approval per §20)</div>}
              {rfqs.map((r:any)=>(
                <div key={r.id} className="border border-slate-200 rounded-xl p-3 flex justify-between items-center">
                  <div><div className="font-mono text-xs text-slate-500">{r.rfq_number}</div><div className="font-semibold text-sm">{r.supplier_id} • {r.status}</div><div className="text-xs text-slate-500">Deadline: {r.quote_deadline || '—'}</div></div>
                  <div className="flex gap-2"><button onClick={()=>sendRfq(r.id)} disabled={r.status==='SENT' || r.status==='REPLIED'} className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm font-semibold disabled:opacity-50">{r.status==='SENT'?'Sent':'Send'}</button><Link to={`/tenders/${id}`} className="text-xs text-slate-500 self-center">View</Link></div>
                </div>
              ))}
            </div>
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs">Supplier ranking (§19): Product Match + Price History + Response + Delivery + Location + Reliability • Comparison shows Lowest Price / Best Technical / Best Delivery / Best Value — never auto-pick cheapest if compliance weaker (§31)</div>
          </div>
        )}

        {tab==='pricing' && (
          <div className="p-5 space-y-4">
            <h3 className="font-bold">Pricing Intelligence (§15-24, §32)</h3>
            <div className="grid md:grid-cols-3 gap-3 text-sm">
              <div className="border rounded-xl p-3"><div className="font-semibold">BoQ Totals (deterministic)</div><div className="mt-2">Subtotal: <b>NAD {boq?.subtotal_excl?.toFixed(2) ?? '0.00'}</b></div><div>VAT 15%: NAD {boq?.vat?.toFixed(2) ?? '0.00'}</div><div>Grand: <b>NAD {boq?.grand_total?.toFixed(2) ?? '0.00'}</b></div><div className="text-xs text-slate-500 mt-1">Landed = purchase+VAT+transport+insurance+handling</div></div>
              <div className="border rounded-xl p-3"><div className="font-semibold">Margin vs Markup</div><div className="text-xs mt-1">{pricingInfo?.markup_vs_margin?.rule}</div><div className="mt-2 text-xs">Cost 100k @15% margin = <b>117,647</b> (100k/0.85)</div><div className="text-xs">vs markup 15% = 115,000</div></div>
              <div className="border rounded-xl p-3"><div className="font-semibold">Scenarios (cost = BoQ subtotal)</div><div className="text-xs mt-1">Conservative / Competitive / Target / Aggressive — see API POST /pricing/scenarios</div><button onClick={async()=>{ if(!boq) return; const r=await api.post('/api/v1/pricing/scenarios', null, {params:{cost: boq.subtotal_excl}}); alert(JSON.stringify(r.data,null,2))}} className="mt-2 bg-slate-900 text-white rounded-lg px-3 py-1.5 text-xs font-semibold">Run scenarios</button></div>
            </div>
            <div className="border border-slate-200 rounded-xl p-3 bg-slate-50 text-sm">Waterfall: Internal Memory → Approved Suppliers → Online → RFQ → Manual (§17) • Never invent prices → <b className="text-red-600">PRICE NOT VERIFIED</b> if no source (§18)</div>
            <div className="text-xs text-slate-500">All VAT/tax configurable & versioned (§24) — not hard-coded. Landed cost assumptions visible per line.</div>
          </div>
        )}

        {tab==='audit' && (
          <div className="p-5 space-y-3">
            <h3 className="font-bold">Audit Trail</h3>
            <div className="space-y-2">
              {(audit||[]).map((a:any)=>(
                <div key={a.id} className="border border-slate-200 rounded-xl p-3 text-sm flex justify-between">
                  <div><div className="font-mono text-xs text-slate-500">{new Date(a.created_at).toLocaleString('en-GB')} • {a.action}</div><div>{a.entity_type} {a.entity_id} — {a.new_value || ''}</div></div><div className="text-xs text-slate-500">{a.ai_origin} • {a.request_id?.slice(0,8)}</div>
                </div>
              ))}
            </div>
          </div>
        )}

      </div>
    </div>
  )
}

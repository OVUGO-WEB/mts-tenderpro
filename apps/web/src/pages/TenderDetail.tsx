import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import api from '../lib/api'
import { tokens } from '../lib/tokens'
import { ArrowLeft, Clock, ShieldAlert, TrendingUp, FileText, Users, ClipboardCheck, BarChart3, Bell, Check, AlertTriangle, Bot, User, Search, Filter, CheckCircle2, XCircle, AlertCircle, Info, ShieldCheck, CalendarDays, Package, Timer, Sparkles } from 'lucide-react'

type Tab = 'overview'|'documents'|'ai'|'requirements'|'boq'|'pricing'|'logistics'|'suppliers'|'compliance'|'tasks'|'submission'|'activity'

function ComplianceBadge({status}:{status:string}){
  const map:any = {
    PASS: {bg:'bg-emerald-50', border:'border-emerald-200', text:'text-emerald-700', icon: <CheckCircle2 size={12} />, label:'PASS'},
    MANUALLY_CONFIRMED: {bg:'bg-emerald-50', border:'border-emerald-200', text:'text-emerald-700', icon: <CheckCircle2 size={12} />, label:'✓ Manual'},
    MISSING: {bg:'bg-red-50', border:'border-red-200', text:'text-red-700', icon: <XCircle size={12} />, label:'MISSING'},
    EXPIRED: {bg:'bg-orange-50', border:'border-orange-200', text:'text-orange-700', icon: <AlertCircle size={12} />, label:'EXPIRED'},
    EXPIRING: {bg:'bg-amber-50', border:'border-amber-200', text:'text-amber-700', icon: <AlertTriangle size={12} />, label:'EXPIRING'},
    REVIEW_REQUIRED: {bg:'bg-blue-50', border:'border-blue-200', text:'text-blue-700', icon: <Info size={12} />, label:'REVIEW'},
    FAIL: {bg:'bg-red-50', border:'border-red-200', text:'text-red-700', icon: <XCircle size={12} />, label:'FAIL'},
  }
  const s = map[status] || map.REVIEW_REQUIRED
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-bold px-2 py-0.5 rounded-full border ${s.bg} ${s.border} ${s.text}`}>
      {s.icon} {s.label}
    </span>
  )
}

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
  const [countdown,setCountdown]=useState<string>('—')
  const [logistics,setLogistics]=useState<any>(null)
  const [bidDecision,setBidDecision]=useState<any>(null)
  const [bidLoading,setBidLoading]=useState(false)
  const [companyMatch,setCompanyMatch]=useState<any>(null)
  const [companyMatchLoading,setCompanyMatchLoading]=useState(false)
  const [riskAssessment,setRiskAssessment]=useState<any>(null)
  const [riskLoading,setRiskLoading]=useState(false)
  const [docVersions,setDocVersions]=useState<any[]>([])
  const [addenda,setAddenda]=useState<any[]>([])
  const [activityFilter,setActivityFilter]=useState<string>('all')
  const [activitySearch,setActivitySearch]=useState<string>('')
  const [complianceToast,setComplianceToast]=useState<string|null>(null)

  const load = async (signal?: AbortSignal) => {
    const r=await api.get(`/api/v1/tenders/${id}`); setT(r.data); setStatus(r.data.status)
    const d=await api.get(`/api/v1/tenders/${id}/documents`); setDocs(d.data.items)
    try{ const b=await api.get(`/api/v1/tenders/${id}/boq`); setBoq(b.data)}catch{}
    try{ const c=await api.get(`/api/v1/tenders/${id}/compliance`); setCompliance(c.data)}catch{}
    try{ const f=await api.get(`/api/v1/rfqs`,{params:{tender_id:id}}); setRfqs(f.data.items)}catch{}
    try{ const s=await api.get(`/api/v1/suppliers`); setSuppliers(s.data.items)}catch{}
    try{ const p=await api.get(`/api/v1/pricing/explainer`); setPricingInfo(p.data)}catch{}
    try{ const a=await api.get(`/api/v1/audit`); setAudit(a.data.items.slice(0,10))}catch{}
    try{ const l=await api.get(`/api/v1/logistics/tender/${id}/summary`); setLogistics(l.data)}catch{ setLogistics(null)}
     try{ const bd=await api.get(`/api/v1/tenders/${id}/bid-decision`); setBidDecision(bd.data)}catch{ setBidDecision(null)}
     try{ const cm=await api.get(`/api/v1/tenders/${id}/company-match`); setCompanyMatch(cm.data)}catch{ setCompanyMatch(null)}
     try{ const rk=await api.get(`/api/v1/tenders/${id}/risk`); setRiskAssessment(rk.data)}catch{ setRiskAssessment(null)}
     try{ const v=await api.get(`/api/v1/tenders/${id}/versions`); setDocVersions(v.data.versions||[])}catch{}
     try{ const a=await api.get(`/api/v1/tenders/${id}/addenda`); setAddenda(a.data.addenda||[])}catch{}
  }
  useEffect(() => {
    const ctrl = new AbortController()
    load(ctrl.signal).catch((e) => { if (!ctrl.signal.aborted) setErr(e.message) })
    return () => ctrl.abort()
  }, [id])
  useEffect(()=>{
    if(!t?.closing_date) return
    const calc=()=>{
      const closing=new Date(t.closing_date + 'T' + (t.closing_time || '12:00'))
      const now=new Date()
      const diff=closing.getTime()-now.getTime()
      if(diff<=0) setCountdown('Closed')
      else{
        const d=Math.floor(diff/86400000)
        const h=Math.floor((diff%86400000)/3600000)
        const m=Math.floor((diff%3600000)/60000)
        setCountdown(`${d}d ${h}h ${m}m`)
      }
    }
    calc(); const iv=setInterval(calc,60000); return()=>clearInterval(iv)
  },[t])

  const upload=async()=>{
    if(!file) return
    const fd=new FormData(); fd.append('file', file)
    try{ await api.post(`/api/v1/tenders/${id}/documents`, fd, {headers:{'Content-Type':'multipart/form-data'}}); setFile(null); await load(); }catch(e:any){ alert(e.response?.data?.detail || e.message) }
  }
  const runOcr=async()=>{
    try{
      const r=await api.post(`/api/v1/tenders/${id}/ocr`)
      alert(`OCR Done (DEVELOPMENT PROVIDER)\nPages: ${r.data.documents[0]?.pages}\nConfidence: ${r.data.documents[0]?.confidence?.toFixed(2)}\n\nExtractions:\n${r.data.extractions.map((e:any)=>`${e.field}: ${e.value} (p${e.page} ${e.confidence*100|0}%)`).join('\n')}`)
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
    try{ const r=await api.get(`/api/v1/tenders/${id}/submission-audit`); setSubAudit(r.data)}catch(e:any){alert(e.response?.data?.detail || e.message)}
  }
  const markReady=async()=>{
    try{ await api.post(`/api/v1/tenders/${id}/readiness`); alert('Tender marked READY'); await load()}catch(e:any){ alert(e.response?.data?.errors ? JSON.stringify(e.response.data.detail.errors) : e.response?.data?.detail || e.message) }
  }
  const confirmReq=async(reqId:string)=>{
    try{
      const r=await api.post(`/api/v1/tenders/${id}/compliance/${reqId}/confirm`)
      setComplianceToast(`✓ ${r.data.requirement} confirmed`)
      setTimeout(()=>setComplianceToast(null), 3000)
      await load()
    }catch(e:any){ alert(e.response?.data?.detail || e.message) }
  }

  if(err) return <div className="p-6">Error: {err}</div>
  if(!t) return <div className="p-6">Loading…</div>

  const TabBtn=({k,label}:{k:Tab,label:string})=>(
    <button onClick={()=>setTab(k)} className={`px-3 py-2 text-[13px] font-semibold border-b-2 whitespace-nowrap ${tab===k?'border-navy-700 text-navy-700':'border-transparent text-slate-500 hover:text-slate-900'}`}>{label}</button>
  )

  const estProfit = boq ? (boq.grand_total||0)/0.85 - (boq.grand_total||0) : null

  const filteredAudit = audit.filter((a:any) => {
    if (activityFilter === 'ai' && a.ai_origin !== 'AI') return false
    if (activityFilter === 'human' && a.ai_origin === 'AI') return false
    if (activityFilter !== 'all' && activityFilter !== 'ai' && activityFilter !== 'human') {
      if (a.entity_type?.toLowerCase() !== activityFilter) return false
    }
    if (activitySearch) {
      const q = activitySearch.toLowerCase()
      return (a.action?.toLowerCase().includes(q) ||
              a.entity_type?.toLowerCase().includes(q) ||
              a.new_value?.toLowerCase().includes(q) ||
              a.source?.toLowerCase().includes(q))
    }
    return true
  })

  return (
    <div className="max-w-[1440px] mx-auto">
      {/* Header */}
      <div className="px-4 md:px-6 pt-4">
        <Link to="/tenders" className="inline-flex items-center gap-1 text-xs font-bold tracking-wide text-slate-500 hover:text-slate-900"><ArrowLeft size={14} /> Tenders</Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="font-mono text-xs tracking-widest text-slate-500">{t.tender_number} • {t.source || '—'}</div>
            <h1 className="h2 mt-1">{t.title}</h1>
            <div className="text-sm text-slate-600 mt-1">{t.procuring_entity || '—'} • {t.location || 'Windhoek'}</div>
          </div>
          <div className="flex items-center gap-2">
            <Link to={`/tenders/${id}/draft-report`} className="inline-flex items-center gap-1.5 border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-sm font-semibold hover:bg-slate-50"><Sparkles size={14} /> Draft Report</Link>
            <button className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-sm font-semibold">Review</button>
            <button className="bg-navy-700 text-white rounded-xl px-4 py-1.5 text-sm font-bold">Bid</button>
            <button className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-sm font-semibold">Export</button>
          </div>
        </div>
        {/* Closing countdown */}
        <div className="mt-3 inline-flex items-center gap-2 bg-white border border-slate-200 rounded-xl px-3 py-2">
          <Clock size={16} className="text-slate-500" />
          <span className="text-xs font-bold tracking-widest text-slate-500">CLOSING IN</span>
          <span className="font-mono font-bold">{countdown}</span>
          <span className="text-xs text-slate-500">• {t.closing_date || '—'} {t.closing_time || ''}</span>
        </div>
      </div>

      {/* Intelligence Header */}
      <div className="px-4 md:px-6 mt-4 grid grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="bg-white border border-slate-200 rounded-xl p-3">
          <div className="small">BID SCORE</div>
          <div className="metric mt-1">{t.bid_score ?? '—'} <span className="text-sm font-normal text-slate-500">/ 100</span></div>
          <div className="text-xs text-slate-500 mt-1">AI relevance + compliance</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-3">
          <div className="flex justify-between items-center">
            <div className="small">RISK</div>
            <button onClick={async()=>{ setRiskLoading(true); try{ const r=await api.post(`/api/v1/tenders/${id}/risk`); setRiskAssessment(r.data); await load() }catch{} finally{ setRiskLoading(false) }}} disabled={riskLoading} className="text-[10px] font-bold text-navy-700 disabled:opacity-50">{riskLoading?'...':'↻'}</button>
          </div>
          <div className={`text-lg font-black mt-1 ${riskAssessment?.overall_level==='CRITICAL'?'text-red-700':riskAssessment?.overall_level==='HIGH'?'text-orange-600':riskAssessment?.overall_level==='LOW'?'text-emerald-700':'text-amber-600'}`}>{riskAssessment?.overall_level || t.risk_score || 'MEDIUM'}</div>
          <div className="text-xs text-slate-500 mt-1">{riskAssessment ? `Score ${riskAssessment.overall_score}/100 • C:${riskAssessment.dimensions[0]?.level[0]} P:${riskAssessment.dimensions[1]?.level[0]} D:${riskAssessment.dimensions[2]?.level[0]}` : 'Compliance • Pricing • Delivery'}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-3">
          <div className="small">EST. VALUE</div>
          <div className="metric mt-1 text-base">NAD {(t.estimated_value||0).toLocaleString()}</div>
          <div className="text-xs text-slate-500 mt-1">Procuring estimate</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-3">
          <div className="small">EST. PROFIT</div>
          <div className="metric mt-1 text-base">NAD {estProfit!=null ? estProfit.toFixed(0) : '—'}</div>
          <div className="text-xs text-slate-500 mt-1">At 15% margin (mock)</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-3">
          <div className="small">MARGIN</div>
          <div className="metric mt-1">15.1%</div>
          <div className="text-xs text-slate-500 mt-1">Target • vs markup</div>
        </div>
      </div>

      {/* Workspace Tabs */}
      <div className="mt-4 border-b border-slate-200 bg-white sticky top-[56px] z-20">
        <div className="px-4 md:px-6 flex gap-1 overflow-auto">
          <TabBtn k="overview" label="Overview" />
          <TabBtn k="documents" label={`Documents ${docs.length?`(${docs.length})`:''}`} />
          <TabBtn k="ai" label="AI Analysis" />
          <TabBtn k="requirements" label="Requirements" />
          <TabBtn k="boq" label={`BOQ ${boq?.total?`(${boq.total})`:''}`} />
          <TabBtn k="pricing" label="Pricing" />
          <TabBtn k="logistics" label="Logistics" />
          <TabBtn k="suppliers" label="Suppliers" />
          <TabBtn k="compliance" label="Compliance" />
          <TabBtn k="tasks" label="Tasks" />
          <TabBtn k="submission" label="Submission" />
          <TabBtn k="activity" label="Activity" />
        </div>
      </div>

      <div className="px-4 md:px-6 py-4">
        {tab==='overview' && (
          <div className="grid lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 space-y-4">
              {/* Progress */}
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="grid grid-cols-4 gap-3">
                  {[
                    {k:'DOCUMENTS', v: docs.length? 60:0, c:'bg-navy-700'},
                    {k:'COMPLIANCE', v: compliance? Math.round((compliance.summary.PASS||0)/compliance.total*100):0, c:'bg-emerald-500'},
                    {k:'PRICING', v: boq? (boq.total? Math.round((boq.total-boq.unpriced)/boq.total*100):0):0, c:'bg-amber-500'},
                    {k:'RFQs', v: rfqs.length? 80:0, c:'bg-slate-900'},
                  ].map(x=>(
                    <div key={x.k} className="text-center">
                      <div className="small">{x.k}</div>
                      <div className="mt-2 h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className={`h-full ${x.c}`} style={{width: `${x.v}%`}} /></div>
                      <div className="text-xs font-bold mt-1">{x.v}%</div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 grid grid-cols-2 gap-3">
                  <div className="border rounded-xl p-3">
                    <div className="small">Status</div>
                    <div className="font-bold mt-1">{t.status}</div>
                    <select value={status} onChange={e=>setStatus(e.target.value)} className="mt-2 w-full border rounded-lg px-2 py-1.5 text-sm">
                      {["DISCOVERED","SCREENING","REVIEWING","BID_NO_BID","DOCUMENT_ANALYSIS","RFQS_SENT","PRICING","COMPLIANCE","INTERNAL_REVIEW","READY","SUBMITTED","AWAITING_AWARD","AWARDED","LOST","CANCELLED","WITHDRAWN"].map(s=> <option key={s} value={s}>{s}</option>)}
                    </select>
                    <button onClick={updateStatus} className="mt-2 w-full bg-slate-900 text-white rounded-lg py-1.5 text-sm font-bold">Update</button>
                  </div>
                  <div className="border rounded-xl p-3">
                    <div className="small">Key Dates</div>
                    <div className="text-xs mt-1 space-y-1">
                      <div className="flex justify-between"><span>Publication</span><span className="font-semibold">{t.publication_date || '—'}</span></div>
                      <div className="flex justify-between"><span>Closing</span><span className="font-semibold">{t.closing_date || '—'} {t.closing_time || ''}</span></div>
                      <div className="flex justify-between"><span>Site visit</span><span className="font-semibold">{t.site_visit_date || '—'}</span></div>
                      <div className="flex justify-between"><span>Submission</span><span className="font-semibold">{t.submission_method || '—'}</span></div>
                    </div>
                  </div>
                </div>
              </div>

              {/* AI Bid/No-Bid Recommendation (§6) */}
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="flex justify-between items-center">
                  <div className="small">AI BID / NO-BID RECOMMENDATION</div>
                  <button onClick={async()=>{ setBidLoading(true); try{ const r=await api.post(`/api/v1/tenders/${id}/bid-decision`); setBidDecision(r.data); await load() }catch{} finally{ setBidLoading(false) }}} disabled={bidLoading} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold disabled:opacity-50">{bidLoading?'Evaluating...':'Re-evaluate'}</button>
                </div>
                {!bidDecision && <div className="text-xs text-slate-500 mt-2">Click Re-evaluate to run the scoring engine</div>}
                {bidDecision && (
                  <>
                    <div className={`mt-1 inline-flex px-2.5 py-1 rounded-full text-xs font-bold tracking-wide border ${bidDecision.verdict==='BID'?'bg-emerald-50 border-emerald-200 text-emerald-700':bidDecision.verdict==='BID_WITH_CONDITIONS'?'bg-amber-50 border-amber-200 text-amber-800':bidDecision.verdict==='NO_BID'?'bg-red-50 border-red-200 text-red-700':'bg-slate-50 border-slate-200 text-slate-700'}`}>{bidDecision.verdict?.replace(/_/g,' ')}</div>
                    <div className="mt-2 flex gap-3 text-xs">
                      <div><span className="text-slate-500">Score</span> <span className="font-bold">{bidDecision.score}</span><span className="text-slate-400">/100</span></div>
                      <div><span className="text-slate-500">Risk</span> <span className={`font-bold ${bidDecision.risk_level==='LOW'?'text-emerald-700':bidDecision.risk_level==='HIGH'?'text-red-700':'text-amber-700'}`}>{bidDecision.risk_level}</span></div>
                    </div>
                    {bidDecision.factors && (
                      <div className="mt-3 space-y-2">
                        {bidDecision.factors.map((f:any,i:number)=>(
                          <div key={i}>
                            <div className="flex justify-between text-xs"><span className="font-semibold">{f.name}</span><span className="text-slate-500">{f.score}/100 &times; {f.weight}%</span></div>
                            <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden mt-0.5"><div className={`h-full ${f.score>=70?'bg-emerald-500':f.score>=40?'bg-amber-500':'bg-red-500'}`} style={{width:`${f.score}%`}}/></div>
                            {f.reasons.length>0 && <div className="mt-0.5 text-[10px] text-slate-500">{f.reasons.slice(0,2).join(' • ')}</div>}
                          </div>
                        ))}
                      </div>
                    )}
                    {bidDecision.blockers && bidDecision.blockers.length>0 && <div className="mt-2 bg-red-50 border border-red-200 rounded-lg p-2"><div className="text-[10px] font-bold text-red-700">BLOCKERS</div><ul className="text-[10px] text-red-600 list-disc ml-4 mt-0.5">{bidDecision.blockers.map((b:string,i:number)=><li key={i}>{b}</li>)}</ul></div>}
                    {bidDecision.conditions && bidDecision.conditions.length>0 && <div className="mt-2 bg-amber-50 border border-amber-200 rounded-lg p-2"><div className="text-[10px] font-bold text-amber-700">CONDITIONS</div><ul className="text-[10px] text-amber-600 list-disc ml-4 mt-0.5">{bidDecision.conditions.map((c:string,i:number)=><li key={i}>{c}</li>)}</ul></div>}
                    {bidDecision.unknowns && bidDecision.unknowns.length>0 && <div className="mt-2 bg-slate-50 border border-slate-200 rounded-lg p-2"><div className="text-[10px] font-bold text-slate-600">UNKNOWN — HUMAN VERIFICATION REQUIRED</div><ul className="text-[10px] text-slate-500 list-disc ml-4 mt-0.5">{bidDecision.unknowns.map((u:string,i:number)=><li key={i}>{u}</li>)}</ul></div>}
                    <div className="mt-2 text-[10px] text-slate-400">{bidDecision.rule}</div>
                  </>
                )}
              </div>

              {/* Company-to-Tender Matching (§27) */}
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="flex justify-between items-center">
                  <div className="small">COMPANY MATCHING</div>
                  <button onClick={async()=>{ setCompanyMatchLoading(true); try{ const r=await api.get(`/api/v1/tenders/${id}/company-match`); setCompanyMatch(r.data)}catch{} finally{ setCompanyMatchLoading(false) }}} disabled={companyMatchLoading} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold disabled:opacity-50">{companyMatchLoading?'Evaluating...':'Re-evaluate'}</button>
                </div>
                {!companyMatch && <div className="text-xs text-slate-500 mt-2">Click Re-evaluate to rank all companies by fit</div>}
                {companyMatch && (
                  <>
                    <div className="mt-2 space-y-3">
                      {companyMatch.companies?.map((c:any,i:number)=>(
                        <div key={c.company_id} className={`border rounded-xl p-3 ${c.is_recommended?'border-navy-300 bg-navy-50/30':'border-slate-200'}`}>
                          <div className="flex justify-between items-center">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-bold text-slate-400">#{i+1}</span>
                              <span className="font-semibold text-sm">{c.company_name}</span>
                              {c.is_recommended && <span className="text-[10px] font-bold bg-navy-700 text-white px-2 py-0.5 rounded-full">RECOMMENDED</span>}
                              {companyMatch.assigned_company_id===c.company_id && <span className="text-[10px] font-bold bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded-full">ASSIGNED</span>}
                            </div>
                            <div className={`text-lg font-black ${c.match_percentage>=70?'text-emerald-700':c.match_percentage>=40?'text-amber-700':'text-red-700'}`}>{c.match_percentage}%</div>
                          </div>
                          {c.factors && (
                            <div className="mt-2 space-y-1">
                              {c.factors.map((f:any,j:number)=>(
                                <div key={j}>
                                  <div className="flex justify-between text-[10px]"><span className="text-slate-600">{f.name}</span><span className="text-slate-400">{f.score}/100 &times; {f.weight}%</span></div>
                                  <div className="h-1 bg-slate-200 rounded-full overflow-hidden"><div className={`h-full ${f.score>=70?'bg-emerald-500':f.score>=40?'bg-amber-500':'bg-red-500'}`} style={{width:`${f.score}%`}}/></div>
                                </div>
                              ))}
                            </div>
                          )}
                          {c.strengths?.length>0 && <div className="mt-1.5 text-[10px] text-emerald-700">{c.strengths.slice(0,2).join(' • ')}</div>}
                          {c.gaps?.length>0 && <div className="mt-0.5 text-[10px] text-red-600">{c.gaps.slice(0,2).join(' • ')}</div>}
                        </div>
                      ))}
                    </div>
                    <div className="text-[10px] text-slate-400 mt-2">{companyMatch.rule}</div>
                  </>
                )}
              </div>

              {/* Full Risk Assessment (§33) */}
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="flex justify-between items-center">
                  <div className="small">RISK ASSESSMENT</div>
                  <button onClick={async()=>{ setRiskLoading(true); try{ const r=await api.post(`/api/v1/tenders/${id}/risk`); setRiskAssessment(r.data); await load() }catch{} finally{ setRiskLoading(false) }}} disabled={riskLoading} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold disabled:opacity-50">{riskLoading?'Assessing...':'Assess'}</button>
                </div>
                {!riskAssessment && <div className="text-xs text-slate-500 mt-2">Click Assess to run the full risk engine (Compliance • Pricing • Delivery • Commercial)</div>}
                {riskAssessment && (
                  <>
                    <div className="mt-2 flex items-center gap-3">
                      <div className={`text-2xl font-black ${riskAssessment.overall_level==='CRITICAL'?'text-red-700':riskAssessment.overall_level==='HIGH'?'text-orange-600':riskAssessment.overall_level==='LOW'?'text-emerald-700':'text-amber-600'}`}>{riskAssessment.overall_level}</div>
                      <div className="text-xs text-slate-500">Score <span className="font-bold">{riskAssessment.overall_score}</span>/100</div>
                    </div>
                    <div className="mt-3 space-y-2">
                      {riskAssessment.dimensions?.map((dim:any,i:number)=>(
                        <div key={i}>
                          <div className="flex justify-between text-xs"><span className="font-semibold">{dim.name}</span><span className={`font-bold ${dim.level==='CRITICAL'?'text-red-700':dim.level==='HIGH'?'text-orange-600':dim.level==='LOW'?'text-emerald-700':'text-amber-600'}`}>{dim.level} ({dim.score})</span></div>
                          <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden mt-0.5"><div className={`h-full ${dim.score>=75?'bg-red-500':dim.score>=50?'bg-orange-500':dim.score>=25?'bg-amber-500':'bg-emerald-500'}`} style={{width:`${dim.score}%`}}/></div>
                          {dim.reasons.length>0 && <div className="mt-0.5 text-[10px] text-slate-500">{dim.reasons.slice(0,2).join(' • ')}</div>}
                        </div>
                      ))}
                    </div>
                    {riskAssessment.top_risks?.length>0 && (
                      <div className="mt-2 bg-red-50 border border-red-200 rounded-lg p-2">
                        <div className="text-[10px] font-bold text-red-700">TOP RISKS</div>
                        <ul className="text-[10px] text-red-600 list-disc ml-4 mt-0.5">{riskAssessment.top_risks.map((r:string,i:number)=><li key={i}>{r}</li>)}</ul>
                      </div>
                    )}
                    <div className="mt-2 text-[10px] text-slate-400">{riskAssessment.rule}</div>
                  </>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="flex justify-between items-center"><h4 className="font-bold text-sm">Final Submission Audit (§27)</h4><button onClick={async()=>{ const r=await api.get(`/api/v1/tenders/${id}/submission-audit`); setSubAudit(r.data)}} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold">Run Audit</button></div>
                {!subAudit && <div className="text-xs text-slate-500 mt-2">Checks: docs • compliance • pricing totals • closing date — blocks READY on critical</div>}
                {subAudit && (
                  <div className="mt-3 space-y-2">
                    <div className={`text-sm font-bold px-3 py-2 rounded-xl border ${subAudit.can_mark_ready?'bg-emerald-50 border-emerald-200 text-emerald-800':'bg-red-50 border-red-200 text-red-800'}`}>{subAudit.audit_status}</div>
                    {subAudit.errors.length>0 && <div className="bg-white border border-red-200 rounded-xl p-3"><div className="text-xs font-bold text-red-700">Errors</div><ul className="text-xs list-disc ml-4 mt-1">{subAudit.errors.map((e:string,i:number)=><li key={i}>{e}</li>)}</ul></div>}
                    <button onClick={async()=>{ try{await api.post(`/api/v1/tenders/${id}/readiness`); alert('READY'); load()}catch(e:any){alert(e.response?.data?.detail?.errors || e.message)}}} disabled={!subAudit?.can_mark_ready} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-40">Mark READY</button>
                  </div>
                )}
              </div>
            </div>

            <div className="space-y-4">
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <h4 className="font-bold text-sm">Tender Summary</h4>
                <p className="text-sm text-slate-600 mt-1">AI-generated summary with evidence — {t.title} for {t.procuring_entity || '—'}. Requires bank confirmation and pricing of remaining BoQ. <button onClick={()=>setTab('ai')} className="text-navy-700 font-bold hover:underline">View source</button></p>
                <div className="mt-3 text-xs space-y-1">
                  <div className="flex justify-between"><span>Procuring Entity</span><span className="font-semibold">{t.procuring_entity || '—'}</span></div>
                  <div className="flex justify-between"><span>Value</span><span className="font-semibold">NAD {(t.estimated_value||0).toLocaleString()}</span></div>
                  <div className="flex justify-between"><span>Location</span><span className="font-semibold">{t.location || 'Windhoek'}</span></div>
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <h4 className="font-bold text-sm">Compliance Score</h4>
                 <div className="metric mt-1">{compliance && compliance.total > 0 ? Math.round((compliance.summary.PASS/compliance.total)*100) : 0} <span className="text-sm font-normal text-slate-500">/ 100</span></div>
                <div className="text-xs mt-1 flex gap-2"><span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 font-bold">✓ {compliance?.summary.PASS||0} Complete</span><span className="px-2 py-0.5 rounded-full bg-red-50 border border-red-200 text-red-700 font-bold">• {compliance?.summary.MISSING||0} Missing</span></div>
              </div>
            </div>
          </div>
        )}

        {tab==='documents' && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
            <div className="flex gap-2">
              <input type="file" onChange={e=>setFile(e.target.files?.[0]||null)} className="flex-1 border border-slate-200 rounded-xl px-3 py-2 text-sm" />
              <button onClick={upload} disabled={!file} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">Upload</button>
              <button onClick={runOcr} className="border border-slate-200 bg-white rounded-xl px-4 py-2 text-sm font-bold">Run OCR</button>
            </div>
            <div className="text-xs text-slate-500">PDF / DOCX / XLSX / JPEG / PNG / TIFF • SHA256 dedup • Pipeline: QUALITY → PREPROCESS → OCR → LAYOUT → TABLE → EXTRACTION → CONFIDENCE → REVIEW</div>
            <div className="grid md:grid-cols-2 gap-3">
              <div className="border border-slate-200 rounded-xl p-3">
                <div className="small">Document Viewer — Page 12</div>
                <div className="mt-2 h-[320px] bg-slate-50 border border-dashed border-slate-300 rounded-xl grid place-items-center text-slate-500 text-sm">PDF Preview<br/>Click extracted data → highlight source</div>
                <div className="mt-2 flex gap-1 text-xs"><span className="px-2 py-1 rounded-full bg-emerald-50 border border-emerald-200">44 High Confidence</span><span className="px-2 py-1 rounded-full bg-amber-50 border border-amber-200">3 Review</span><span className="px-2 py-1 rounded-full bg-red-50 border border-red-200">1 Failed</span></div>
              </div>
              <div className="space-y-2">
                {docs.map(d=>(
                  <div key={d.id} className="border border-slate-200 rounded-xl p-3 flex justify-between">
                    <div><div className="font-semibold text-sm">{d.filename}</div><div className="text-xs font-mono text-slate-500">{d.mime_type} • {(d.size_bytes/1024).toFixed(1)}KB • {d.ocr_status}</div></div>
                    <span className={`text-xs font-bold px-2 py-1 rounded-full border h-fit ${d.ocr_status==='DONE'?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-amber-50 border-amber-200 text-amber-700'}`}>{d.ocr_status}</span>
                  </div>
                ))}
                {docs.length===0 && <div className="border border-dashed rounded-xl p-6 text-center text-sm text-slate-500">No documents — upload tender book</div>}
                <div className="bg-slate-50 border border-slate-200 rounded-xl p-3">
                  <div className="small">Extracted Data</div>
                  <div className="mt-2 space-y-2 text-sm">
                    <div className="flex justify-between"><span>Closing Date</span><span className="font-bold">28 Aug 2026 <span className="text-xs bg-emerald-50 border border-emerald-200 rounded-full px-1.5 py-0.5">98% ✓</span></span></div>
                    <div className="flex justify-between"><span>Requirement</span><span className="font-semibold">Tax Clearance</span></div>
                  </div>
                </div>

                {/* Version Timeline (§13) */}
                <div className="bg-white border border-slate-200 rounded-xl p-3">
                  <div className="flex justify-between items-center">
                    <div className="small">VERSION TIMELINE</div>
                    <button onClick={async()=>{ try{ await api.post(`/api/v1/tenders/${id}/addenda/detect`); await load() }catch{}}} className="text-[10px] font-bold text-navy-700">Detect Addenda</button>
                  </div>
                  {docVersions.length===0 && addenda.length===0 && <div className="text-xs text-slate-500 mt-1">No version history — upload documents to track changes</div>}
                  {docVersions.length>0 && (
                    <div className="mt-2 space-y-1">
                      {docVersions.map((v:any,i:number)=>(
                        <div key={v.id} className="flex items-center gap-2 text-xs">
                          <span className="w-5 h-5 rounded-full bg-navy-100 text-navy-700 grid place-items-center text-[10px] font-bold">{v.version}</span>
                          <span className="flex-1 truncate">{v.filename}</span>
                          <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${v.change_type==='INITIAL'?'bg-slate-100 text-slate-600':v.change_type==='ADDENDUM'?'bg-amber-100 text-amber-700':'bg-blue-100 text-blue-700'}`}>{v.change_type}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  {addenda.length>0 && (
                    <div className="mt-2 space-y-1">
                      <div className="text-[10px] font-bold text-slate-500">ADDENDA</div>
                      {addenda.map((a:any)=>(
                        <div key={a.id} className="flex items-center gap-2 text-xs">
                          <span className={`w-2 h-2 rounded-full ${a.is_conflict?'bg-red-500':'bg-amber-500'}`} />
                          <span className="flex-1 truncate">{a.title}</span>
                          <span className="text-[10px] text-slate-500">{a.change_type}</span>
                          {a.is_conflict && <span className="text-[10px] text-red-600 font-bold">CONFLICT</span>}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {tab==='boq' && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
            <div className="flex justify-between"><h3 className="font-bold">BOQ Workspace — Spreadsheet</h3><span className="text-sm">Subtotal NAD {boq?.subtotal_excl?.toFixed(2) ?? '0.00'} • VAT {boq?.vat?.toFixed(2) ?? '0.00'} • Total {boq?.grand_total?.toFixed(2) ?? '0.00'}</span></div>
            <form onSubmit={addBoq} className="grid md:grid-cols-6 gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <input value={boqForm.item_number} onChange={e=>setBoqForm({...boqForm,item_number:e.target.value})} placeholder="#" className="border rounded-lg px-2 py-2 text-sm" />
              <input value={boqForm.description} onChange={e=>setBoqForm({...boqForm,description:e.target.value})} placeholder="Description *" required className="border rounded-lg px-2 py-2 text-sm md:col-span-2" />
              <input value={boqForm.unit} onChange={e=>setBoqForm({...boqForm,unit:e.target.value})} placeholder="Unit" className="border rounded-lg px-2 py-2 text-sm" />
              <input value={boqForm.quantity} onChange={e=>setBoqForm({...boqForm,quantity:e.target.value})} placeholder="Qty" type="number" step="0.001" className="border rounded-lg px-2 py-2 text-sm" />
              <input value={boqForm.unit_price} onChange={e=>setBoqForm({...boqForm,unit_price:e.target.value})} placeholder="Cost NAD" type="number" step="0.01" className="border rounded-lg px-2 py-2 text-sm" />
              <button className="bg-navy-700 text-white rounded-lg px-3 py-2 text-sm font-bold md:col-span-6">Add — inline edit • sort • filter • bulk</button>
            </form>
            <div className="border border-slate-200 rounded-xl overflow-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-[11px] tracking-widest font-bold text-slate-500 sticky top-0">
                  <tr><th className="p-2 text-left">#</th><th className="p-2 text-left">Description</th><th className="p-2">Qty</th><th className="p-2">Unit</th><th className="p-2">Cost</th><th className="p-2">Total</th><th className="p-2">Landed</th><th className="p-2">Status</th></tr>
                </thead>
                <tbody>
                  {(boq?.items||[]).map((b:any)=>(
                    <tr key={b.id} className="border-t border-slate-100 hover:bg-slate-50">
                      <td className="p-2">{b.item_number || '—'}</td>
                      <td className="p-2 font-medium">
                        <div>{b.description}</div>
                        <button onClick={async()=>{
                          const base=prompt('Base supplier cost NAD (e.g. 50000)?', String(b.unit_price? b.unit_price*b.quantity : 50000))
                          if(!base) return
                          const transport=prompt('Transport NAD?', '18000') || '0'
                          const fuel=prompt('Fuel NAD?', '7500') || '0'
                          const border=prompt('Border NAD?', '4500') || '0'
                          const imp=prompt('Import NAD?', '6000') || '0'
                          try{ await api.post('/api/v1/logistics/boq/landed', {boq_item_id:b.id, base_supplier_cost:parseFloat(base), base_currency:'NAD', transport:parseFloat(transport), fuel:parseFloat(fuel), border:parseFloat(border), import_cost:parseFloat(imp), handling:2500, accommodation:3000, insurance:1500, risk_reserve:5000}); alert('Landed cost saved — check Logistics tab'); load(); }catch(e:any){alert(e.response?.data?.detail || e.message)}
                        }} className="text-xs text-navy-700 font-bold hover:underline">+ Logistics</button>
                      </td>
                      <td className="p-2 text-center">{b.quantity ?? '—'}</td>
                      <td className="p-2 text-center">{b.unit || '—'}</td>
                      <td className="p-2 text-right">{b.unit_price!=null?`NAD ${b.unit_price}`:<span className="text-red-600 font-bold">NOT VERIFIED</span>}</td>
                      <td className="p-2 text-right">{b.total_price!=null?`NAD ${b.total_price}`:'—'}</td>
                      <td className="p-2 text-center">
                        <button onClick={async()=>{
                          try{ const r=await api.get(`/api/v1/logistics/boq/${b.id}/landed`); alert(`Landed: NAD ${r.data.true_landed_cost}\nBase ${r.data.base} ${r.data.base_currency} → NAD ${r.data.converted}\nTransport ${r.data.transport} Fuel ${r.data.fuel} Border ${r.data.border} Import ${r.data.import}`)}catch(e:any){ alert('No landed cost yet — click + Logistics'); }
                        }} className="text-xs border border-slate-200 bg-white rounded-lg px-2 py-1 hover:bg-slate-50">View</button>
                      </td>
                      <td className="p-2 text-center"><span className={`text-xs font-bold px-2 py-1 rounded-full border ${b.status==='PRICED'?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-red-50 border-red-200 text-red-700'}`}>{b.status}</span></td>
                    </tr>
                  ))}
                  {(!boq || boq.items.length===0) && <tr><td colSpan={8} className="p-6 text-center text-slate-500 text-sm">No BoQ — add PVC Pipe 500 @ 42.50 to see Price Intelligence and Logistics</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="text-xs text-slate-500">Every BoQ item: Base + Transport + Fuel + Border + Import + Handling + Accommodation + Insurance + Risk = Landed → Overhead → Margin → VAT → Tender Price (§2). Never confuse supplier price with cost to deliver.</div>
          </div>
        )}

        {tab==='pricing' && (
          <div className="grid lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-4 space-y-3">
              <h3 className="font-bold">Pricing Intelligence</h3>
              <div className="grid md:grid-cols-3 gap-3 text-sm">
                <div className="border rounded-xl p-3"><div className="small">Current</div><div className="font-bold">NAD {boq?.items?.[0]?.unit_price ?? '—'}</div></div>
                <div className="border rounded-xl p-3"><div className="small">Historical Avg</div><div className="font-bold">NAD 48.75</div></div>
                <div className="border rounded-xl p-3"><div className="small">Recommended</div><div className="font-bold">NAD 50.80 • 94% conf</div></div>
              </div>
              <div className="text-xs text-slate-500">Source: ABC Supplies • Verified 06 Aug 2026 • Chart: price trend (mock)</div>
              <div className="h-20 bg-slate-50 border border-dashed rounded-xl grid place-items-center text-xs text-slate-500">Historical price chart</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <h4 className="font-bold text-sm">Supplier Comparison</h4>
              <table className="w-full text-xs mt-2">
                <thead className="text-[11px] text-slate-500"><tr><th className="text-left">Supplier</th><th>Price</th><th>Delivery</th><th>Match</th></tr></thead>
                <tbody>
                  <tr className="border-t"><td>Supplier A</td><td className="text-center">42.50</td><td className="text-center">3d</td><td className="text-center">98%</td></tr>
                  <tr className="border-t"><td>Supplier B</td><td className="text-center">45.20</td><td className="text-center">2d</td><td className="text-center">96%</td></tr>
                  <tr className="border-t"><td>Supplier C</td><td className="text-center">41.80</td><td className="text-center">8d</td><td className="text-center">84%</td></tr>
                </tbody>
              </table>
              <div className="mt-2 text-xs bg-emerald-50 border border-emerald-200 rounded-xl p-2">Supplier A best overall value — reasoning: price + delivery + reliability</div>
            </div>
          </div>
        )}

        {tab==='logistics' && (
          <div className="space-y-4">
            {!logistics || logistics.items_count===0 ? (
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-6 text-center">
                <div className="font-bold">No BoQ items yet — add BoQ to enable logistics</div>
                <div className="text-sm text-slate-600 mt-1">Logistics needs BoQ items to calculate true landed cost. Add items in BoQ tab first.</div>
                <button onClick={()=>setTab('boq')} className="mt-3 bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold">Go to BoQ</button>
              </div>
            ) : logistics.landed_count===0 ? (
              <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
                <div className="bg-navy-700 text-white p-4">
                  <div className="text-xs tracking-widest font-bold opacity-80">LOGISTICS INTELLIGENCE • {t.tender_number}</div>
                  <div className="grid grid-cols-3 gap-4 mt-3">
                    <div><div className="text-xs opacity-80">BASE COST</div><div className="text-xl font-black">NAD {logistics.breakdown.base.toLocaleString()}</div></div>
                    <div><div className="text-xs opacity-80">LOGISTICS RISK</div><div className="text-xl font-black">{logistics.risk.level}</div></div>
                    <div><div className="text-xs opacity-80">CROSS-BORDER</div><div className="text-xl font-black">{logistics.dependency.sa_percent.toFixed(0)}%</div></div>
                  </div>
                </div>
                <div className="p-4">
                  <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 text-center">
                    <div className="font-bold">No landed costs calculated yet</div>
                    <div className="text-sm text-slate-600 mt-1">This tender has {logistics.items_count} BoQ items but no landed costs. Calculate true landed cost per item to see profit-protection analysis.</div>
                    <div className="text-xs text-slate-500 mt-2">Go to BoQ → click item → Add Logistics (transport/fuel/border/import/accommodation/insurance)</div>
                  </div>
                  <div className="mt-3 grid md:grid-cols-2 gap-3 text-xs">
                    <div className="border rounded-xl p-3">
                      <div className="small">Next Steps</div>
                      <div className="text-xs mt-1">1. Open BoQ tab<br/>2. For each item, add Logistics (ZAR→NAD conversion, transport, border)<br/>3. Return here to see true landed cost vs supplier price</div>
                    </div>
                    <div className="border rounded-xl p-3 bg-slate-50">
                      <div className="small">Example</div>
                      <div className="text-xs mt-1">Base 50k ZAR (1:1) + 18k transport + 7.5k fuel + 4.5k border + 6k import + 2.5k handling + 3k accommodation + 1.5k insurance + 5k risk = <b>NAD 98,000 true landed</b></div>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
                <div className="bg-navy-700 text-white p-4">
                  <div className="text-xs tracking-widest font-bold opacity-80">LOGISTICS INTELLIGENCE • {t.tender_number}</div>
                  <div className="grid grid-cols-3 gap-4 mt-3">
                    <div><div className="text-xs opacity-80">LANDED COST</div><div className="text-xl font-black">NAD {logistics.landed_cost.toLocaleString()}</div></div>
                    <div><div className="text-xs opacity-80">LOGISTICS RISK</div><div className={`text-xl font-black ${logistics.risk.level==='HIGH' || logistics.risk.level==='CRITICAL' ? 'text-amber-300' : ''}`}>{logistics.risk.level}</div></div>
                    <div><div className="text-xs opacity-80">CROSS-BORDER</div><div className="text-xl font-black">{logistics.dependency.sa_percent.toFixed(0)}%</div></div>
                  </div>
                </div>
                <div className="p-4">
                  <div className="small">Cost Breakdown — Supplier Cost → Landed Cost → Risk-Adjusted → Overheads → Margin → VAT → Tender Price (§15)</div>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Supplier Cost</span><span className="font-bold">NAD {logistics.breakdown.base.toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Transport</span><span className="font-bold">NAD {logistics.breakdown.transport.toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Fuel</span><span className="font-bold">NAD {logistics.breakdown.fuel.toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Import / Border</span><span className="font-bold">NAD {(logistics.breakdown.border+logistics.breakdown.import).toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Accommodation</span><span className="font-bold">NAD {logistics.breakdown.accommodation.toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Handling</span><span className="font-bold">NAD {logistics.breakdown.handling.toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Insurance</span><span className="font-bold">NAD {logistics.breakdown.insurance.toLocaleString()}</span></div>
                    <div className="flex justify-between border border-slate-100 rounded-lg px-3 py-2"><span>Risk Reserve</span><span className="font-bold">NAD {logistics.breakdown.risk_reserve.toLocaleString()}</span></div>
                    <div className="col-span-2 flex justify-between bg-navy-700 text-white rounded-lg px-3 py-2 font-black"><span>TRUE LANDED COST</span><span>NAD {logistics.landed_cost.toLocaleString()}</span></div>
                    {logistics.breakdown.extra_reserves>0 && <div className="col-span-2 flex justify-between bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 font-bold"><span>Risk-Adjusted Cost (with {logistics.breakdown.extra_reserves} reserves)</span><span>NAD {logistics.risk_adjusted_cost.toLocaleString()}</span></div>}
                  </div>
                  {logistics.warning && (
                    <div className="mt-3 bg-amber-50 border border-amber-200 rounded-xl p-3 flex gap-2">
                      <span className="text-amber-600">⚠</span>
                      <div className="flex-1">
                        <div className="text-sm font-bold">LOGISTICS WARNING</div>
                        <div className="text-xs text-slate-600">{logistics.warning} Reasons: {logistics.risk.reasons.join(', ')}</div>
                        <button onClick={()=>setTab('suppliers')} className="mt-2 text-xs font-bold text-navy-700 border border-slate-200 bg-white rounded-lg px-3 py-1">Find Alternative Suppliers</button>
                      </div>
                    </div>
                  )}
                  <div className="mt-3 grid md:grid-cols-2 gap-3 text-xs">
                    <div className="border rounded-xl p-3">
                      <div className="small">Supplier Dependency</div>
                      <div className="mt-2 space-y-1">
                        <div className="flex justify-between"><span>LOCAL SOURCING</span><b>{logistics.dependency.local_percent.toFixed(0)}%</b></div>
                        <div className="h-2 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-emerald-500" style={{width:`${logistics.dependency.local_percent}%`}}/></div>
                        <div className="flex justify-between"><span>SOUTH AFRICA</span><b>{logistics.dependency.sa_percent.toFixed(0)}%</b></div>
                        <div className="h-2 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-amber-500" style={{width:`${logistics.dependency.sa_percent}%`}}/></div>
                        <div className="flex justify-between"><span>Risk Score</span><b>{logistics.risk.score}/100 {logistics.risk.level}</b></div>
                        <div className="h-2 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-red-500" style={{width:`${logistics.risk.score}%`}}/></div>
                      </div>
                    </div>
                    <div className="border rounded-xl p-3">
                      <div className="small">Scenario Comparison — True Landed Cost (§12)</div>
                      <div className="mt-2 space-y-2">
                        <div className="border rounded-lg p-2 flex justify-between"><div><div className="font-bold text-xs">Current — Real</div><div className="text-xs text-slate-500">Landed NAD {logistics.landed_cost.toLocaleString()} • Risk {logistics.risk.level}</div></div><span className="font-bold">NAD {logistics.landed_cost.toLocaleString()}</span></div>
                        <div className="border-2 border-slate-200 rounded-lg p-2 flex justify-between opacity-60"><div><div className="font-bold text-xs">Alternative — Namibia (Windhoek) </div><div className="text-xs text-slate-500">If SA costs high, try local • Risk Low</div></div><span className="font-bold">Compare</span></div>
                      </div>
                      <div className="text-xs mt-2 font-bold text-emerald-700">Optimise for true landed cost, not cheapest catalogue (§12)</div>
                      <a href="/logistics" className="text-xs text-navy-700 font-bold hover:underline">Open Logistics Center →</a>
                    </div>
                  </div>
                </div>
              </div>
            )}
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <h3 className="font-bold text-sm">Cross-Border Logistics Mode (§3)</h3>
              <div className="mt-2 grid md:grid-cols-2 gap-2 text-xs">
                <div className="border rounded-lg p-2"><b>Route:</b> Johannesburg → Windhoek • 1500km • Noordoewer • Road • 3 days (configurable, not hard-coded)</div>
                <div className="border rounded-lg p-2"><b>Transport:</b> Own vehicle • 8 km/L • NAD 22.50/L • Driver + Meals • Return trip</div>
                <div className="border rounded-lg p-2"><b>Fuel:</b> Round-trip 3000km ÷ 8 × 22.50 = NAD 8,437 + detour 5% + border idle</div>
                <div className="border rounded-lg p-2"><b>Currency:</b> ZAR→NAD 1.00 (Bank of Namibia) + 3% risk allowance</div>
              </div>
              <div className="mt-2 text-xs text-slate-500">Route engine configurable — add routes at /logistics. Stores Amount/Currency/Source/Method/Date/Confidence — never invent duty rate (§7).</div>
            </div>
          </div>
        )}

        {tab==='compliance' && (
          <div className="space-y-4">
            {/* Quick Stats Row */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="bg-white border border-slate-200 rounded-xl p-4" style={{boxShadow: tokens.shadow.card}}>
                <div className="flex items-center gap-2 text-slate-500">
                  <ShieldCheck size={16} className="text-emerald-600" />
                  <span className="text-xs font-bold tracking-widest">COMPLIANT</span>
                </div>
                <div className="mt-2 text-2xl font-black text-slate-900">{compliance?.summary.PASS||0}<span className="text-sm font-normal text-slate-400">/{compliance?.total||0}</span></div>
                <div className="mt-1 text-xs text-slate-500">{compliance? Math.round(((compliance.summary.PASS||0)/compliance.total)*100):0}% complete</div>
              </div>
              <div className="bg-white border border-slate-200 rounded-xl p-4" style={{boxShadow: tokens.shadow.card}}>
                <div className="flex items-center gap-2 text-slate-500">
                  <FileText size={16} className="text-navy-700" />
                  <span className="text-xs font-bold tracking-widest">DOCUMENTS</span>
                </div>
                <div className="mt-2 text-2xl font-black text-slate-900">{docs.length}</div>
                <div className="mt-1 text-xs text-slate-500">{docs.filter((d:any)=>d.ocr_status==='DONE').length} analyzed</div>
              </div>
              <div className="bg-white border border-slate-200 rounded-xl p-4" style={{boxShadow: tokens.shadow.card}}>
                <div className="flex items-center gap-2 text-slate-500">
                  <Users size={16} className="text-amber-600" />
                  <span className="text-xs font-bold tracking-widest">SUPPLIERS</span>
                </div>
                <div className="mt-2 text-2xl font-black text-slate-900">{suppliers.length}</div>
                <div className="mt-1 text-xs text-slate-500">{rfqs.length} RFQs sent</div>
              </div>
              <div className="bg-white border border-slate-200 rounded-xl p-4" style={{boxShadow: tokens.shadow.card}}>
                <div className="flex items-center gap-2 text-slate-500">
                  <Timer size={16} className="text-red-600" />
                  <span className="text-xs font-bold tracking-widest">CLOSING</span>
                </div>
                <div className="mt-2 text-2xl font-black text-slate-900">{countdown}</div>
                <div className="mt-1 text-xs text-slate-500">{t.closing_date || '—'}</div>
              </div>
            </div>

            {/* Analysis Report */}
            <div className="bg-white border border-slate-200 rounded-xl p-5" style={{boxShadow: tokens.shadow.card}}>
              <div className="flex justify-between items-center">
                <div className="flex items-center gap-2">
                  <BarChart3 size={18} className="text-navy-700" />
                  <h3 className="font-bold text-base">Analysis Report</h3>
                </div>
                <button onClick={async()=>{await api.post(`/api/v1/tenders/${id}/compliance/evaluate`); load()}} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold hover:bg-slate-50 transition-colors">Re-evaluate</button>
              </div>

              {/* Overall Compliance Progress */}
              <div className="mt-4 bg-slate-50 rounded-xl p-4">
                <div className="flex justify-between items-center mb-2">
                  <span className="text-sm font-semibold text-slate-700">Overall Compliance</span>
                  <span className="text-sm font-black text-slate-900">{compliance? Math.round(((compliance.summary.PASS||0)/compliance.total)*100):0}%</span>
                </div>
                <div className="h-3 bg-slate-200 rounded-full overflow-hidden">
                  <div className="h-full bg-gradient-to-r from-emerald-500 to-emerald-400 rounded-full transition-all duration-700 ease-out" style={{width: `${compliance? Math.round(((compliance.summary.PASS||0)/compliance.total)*100):0}%`}} />
                </div>
                <div className="mt-3 flex gap-3 text-xs">
                  <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Pass ({compliance?.summary.PASS||0})</span>
                  <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Expiring ({compliance?.summary.EXPIRING||0})</span>
                  <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500" /> Missing ({compliance?.summary.MISSING||0})</span>
                  <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-blue-500" /> Review ({compliance?.summary.REVIEW_REQUIRED||0})</span>
                </div>
              </div>

              {/* Action Items & Key Info Grid */}
              <div className="mt-4 grid lg:grid-cols-3 gap-4">
                {/* Action Items */}
                <div className="lg:col-span-2">
                  <div className="text-xs font-bold tracking-widest text-slate-500 mb-2">ACTION ITEMS</div>
                  {(() => {
                    const items = (compliance?.requirements||[]).filter((r:any)=>r.status==='MISSING'||r.status==='REVIEW_REQUIRED'||r.status==='EXPIRED'||r.status==='EXPIRING')
                    if(items.length===0) return <div className="text-sm text-emerald-600 font-semibold flex items-center gap-2"><CheckCircle2 size={16} /> All requirements met</div>
                    return (
                      <div className="space-y-2">
                        {items.sort((a:any,b:any)=>{
                          const prio = (s:string) => s==='EXPIRED'?0:s==='MISSING'?1:s==='EXPIRING'?2:s==='REVIEW_REQUIRED'?3:4
                          return prio(a.status)-prio(b.status)
                        }).map((r:any)=>(
                          <div key={r.id} className="flex items-center justify-between border border-slate-100 rounded-lg px-3 py-2 hover:bg-slate-50 transition-colors">
                            <div className="flex items-center gap-2">
                              {r.status==='EXPIRED' && <AlertCircle size={14} className="text-orange-500" />}
                              {r.status==='MISSING' && <XCircle size={14} className="text-red-500" />}
                              {r.status==='EXPIRING' && <AlertTriangle size={14} className="text-amber-500" />}
                              {r.status==='REVIEW_REQUIRED' && <Info size={14} className="text-blue-500" />}
                              <span className="text-sm font-medium">{r.requirement}</span>
                            </div>
                            <ComplianceBadge status={r.status} />
                          </div>
                        ))}
                      </div>
                    )
                  })()}
                </div>

                {/* Key Info */}
                <div className="space-y-3">
                  <div className="text-xs font-bold tracking-widest text-slate-500 mb-2">KEY INSIGHTS</div>
                  <div className="border border-slate-100 rounded-lg p-3 space-y-2">
                    <div className="flex items-center gap-2 text-xs">
                      <CalendarDays size={13} className="text-slate-400" />
                      <span className="text-slate-600">Key Deadline</span>
                      <span className="ml-auto font-bold">{t.closing_date || '—'}</span>
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <Users size={13} className="text-slate-400" />
                      <span className="text-slate-600">Suppliers</span>
                      <span className="ml-auto font-bold">{suppliers.length} identified</span>
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <Package size={13} className="text-slate-400" />
                      <span className="text-slate-600">BoQ Status</span>
                      <span className="ml-auto font-bold">{boq?.total ? `${boq.total-boq.unpriced}/${boq.total} priced` : '—'}</span>
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <ShieldAlert size={13} className="text-slate-400" />
                      <span className="text-slate-600">Key Risk</span>
                      <span className="ml-auto font-bold text-amber-600">{riskAssessment?.overall_level || 'MEDIUM'}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Requirements Table */}
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden" style={{boxShadow: tokens.shadow.card}}>
              <div className="px-5 py-4 border-b border-slate-100">
                <h4 className="font-bold text-sm">All Requirements</h4>
              </div>
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs">
                  <tr>
                    <th className="p-3 text-left font-bold text-slate-500">Requirement</th>
                    <th className="p-3 text-center font-bold text-slate-500">Mandatory</th>
                    <th className="p-3 text-center font-bold text-slate-500">Status</th>
                    <th className="p-3 text-center font-bold text-slate-500">Expiry</th>
                    <th className="p-3 text-center font-bold text-slate-500">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {(compliance?.requirements||[]).map((r:any)=>(
                    <tr key={r.id} className="border-t border-slate-100 hover:bg-slate-50/50 transition-colors">
                      <td className="p-3 font-medium">{r.requirement}</td>
                      <td className="p-3 text-center">{r.mandatory ? <span className="text-xs font-bold text-slate-700">YES</span> : <span className="text-xs text-slate-400">—</span>}</td>
                      <td className="p-3 text-center"><ComplianceBadge status={r.status} /></td>
                      <td className="p-3 text-center text-xs text-slate-600">{r.expiry_date || '—'}</td>
                      <td className="p-3 text-center">
                        {(r.status==='MISSING'||r.status==='REVIEW_REQUIRED') && (
                          <button onClick={()=>confirmReq(r.id)} className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-2.5 py-1 hover:bg-emerald-100 transition-colors">
                            <Check size={12} /> Confirm
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                  {(!compliance || compliance.requirements.length===0) && <tr><td colSpan={5} className="p-6 text-center text-slate-500 text-sm">No requirements — click Re-evaluate</td></tr>}
                </tbody>
              </table>
            </div>

            {/* Toast notification */}
            {complianceToast && (
              <div className="fixed bottom-6 right-6 z-50 bg-emerald-600 text-white px-4 py-3 rounded-xl shadow-lg flex items-center gap-2 animate-[fadeIn_0.2s_ease-out]">
                <CheckCircle2 size={16} />
                <span className="text-sm font-semibold">{complianceToast}</span>
              </div>
            )}
          </div>
        )}

        {tab==='suppliers' && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
            <h3 className="font-bold">Suppliers & RFQs</h3>
            <form onSubmit={createRfq} className="flex flex-wrap gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <select value={rfqForm.supplier_id} onChange={e=>setRfqForm({...rfqForm, supplier_id:e.target.value})} className="border rounded-lg px-3 py-2 text-sm flex-1" required><option value="">Select supplier *</option>{suppliers.map((s:any)=><option key={s.id} value={s.id}>{s.company_name}</option>)}</select>
              <input type="date" value={rfqForm.quote_deadline} onChange={e=>setRfqForm({...rfqForm, quote_deadline:e.target.value})} className="border rounded-lg px-3 py-2 text-sm" />
              <button className="bg-navy-700 text-white rounded-lg px-4 py-2 text-sm font-bold">Create RFQ</button>
            </form>
            <div className="space-y-2">{rfqs.map((r:any)=>(
              <div key={r.id} className="border border-slate-200 rounded-xl p-3 flex justify-between">
                <div><div className="font-mono text-xs text-slate-500">{r.rfq_number}</div><div className="font-bold text-sm">{r.status}</div></div>
                <button onClick={()=>sendRfq(r.id)} className="border border-slate-200 bg-white rounded-lg px-3 py-1.5 text-sm font-bold">Send</button>
              </div>
            ))}{rfqs.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No RFQs — create one</div>}</div>
          </div>
        )}

        {(tab==='requirements' || tab==='ai') && (
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold">AI Analysis — Tender Intelligence</h3>
            <div className="mt-3 grid md:grid-cols-2 gap-4 text-sm">
              <div className="space-y-3">
                <div><div className="small">Executive Summary</div><p className="text-slate-600 mt-1">Supply of PVC pipes for NamWater — requires PN12, 500 lengths, delivery Windhoek. <button className="text-navy-700 font-bold">View source p.4</button></p></div>
                <div><div className="small">Mandatory Requirements</div><ul className="text-slate-600 list-disc ml-4 mt-1"><li>Tax Clearance <span className="text-xs bg-emerald-50 border border-emerald-200 rounded-full px-1.5 py-0.5">98% ✓</span></li><li>Bank Confirmation</li></ul></div>
              </div>
              <div className="space-y-3">
                <div><div className="small">Commercial Risks</div><p className="text-slate-600 mt-1">Short lead time, supplier dependency. <span className="text-xs bg-amber-50 border border-amber-200 rounded-full px-1.5 py-0.5">62% ⚠ Review</span></p></div>
                <div><div className="small">Recommended Actions</div><ul className="text-slate-600 list-disc ml-4 mt-1"><li>Request bank letter</li><li>Price remaining BoQ</li></ul></div>
              </div>
            </div>
          </div>
        )}

        {tab==='submission' && (
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold">Submission Builder</h3>
            <div className="mt-3 space-y-1 text-sm">
              {['01 Cover Letter','02 Mandatory Forms','03 Company Docs','04 Technical Bid','05 Experience','06 References','07 Pricing','08 Declarations','09 Annexures'].map((s,i)=>(
                <div key={s} className="flex justify-between border border-slate-100 rounded-xl p-2"><span>{s}</span><span className={i===7?'text-amber-600':'text-emerald-600'}>{i===7?'⚠':'✓'}</span></div>
              ))}
            </div>
            <div className="mt-3 flex items-center gap-3">
              <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-navy-700" style={{width:'87%'}} /></div>
              <span className="font-bold">87% READY</span>
            </div>
            <div className="mt-3 bg-amber-50 border border-amber-200 rounded-xl p-3 text-sm">⚠ Declarations missing — Resolve Issues before Submit is enabled</div>
          </div>
        )}

        {tab==='activity' && (
          <div className="space-y-4">
            {/* Activity Filters */}
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 className="font-bold">Activity Timeline</h3>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
                    <input value={activitySearch} onChange={e=>setActivitySearch(e.target.value)} placeholder="Search activity..." className="border border-slate-200 rounded-lg pl-8 pr-3 py-1.5 text-sm w-48" />
                  </div>
                  <select value={activityFilter} onChange={e=>setActivityFilter(e.target.value)} className="border border-slate-200 rounded-lg px-2 py-1.5 text-sm">
                    <option value="all">All Activity</option>
                    <option value="ai">AI Actions</option>
                    <option value="human">Human Actions</option>
                    <option value="tenders">Tenders</option>
                    <option value="compliance">Compliance</option>
                    <option value="backups">Backups</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Timeline */}
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              {filteredAudit.length===0 && (
                <div className="text-center py-8 text-slate-500 text-sm">
                  {audit.length===0 ? 'No activity recorded yet' : 'No matching activity found'}
                </div>
              )}
              <div className="relative">
                {/* Timeline line */}
                {filteredAudit.length>0 && <div className="absolute left-[19px] top-0 bottom-0 w-0.5 bg-slate-200" />}
                <div className="space-y-1">
                  {filteredAudit.map((a:any,i:number)=>{
                    const isAI = a.ai_origin === 'AI'
                    const iconBg = isAI ? 'bg-navy-100 text-navy-700' : 'bg-emerald-100 text-emerald-700'
                    return (
                      <div key={a.id} className="relative flex gap-3 p-3 rounded-xl hover:bg-slate-50 transition-colors">
                        {/* Timeline dot */}
                        <div className={`relative z-10 w-10 h-10 rounded-full grid place-items-center shrink-0 ${iconBg}`}>
                          {isAI ? <Bot size={18} /> : <User size={18} />}
                        </div>
                        {/* Content */}
                        <div className="flex-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold">{a.action?.replace(/_/g,' ')}</span>
                            <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full ${iconBg}`}>{isAI ? 'AI' : 'HUMAN'}</span>
                            {a.entity_type && <span className="text-[10px] text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded-full">{a.entity_type}</span>}
                          </div>
                          <div className="mt-0.5 text-xs text-slate-600 truncate">
                            {a.new_value || a.previous_value || a.source || '—'}
                          </div>
                          <div className="mt-1 flex items-center gap-2 text-[10px] text-slate-400">
                            <Clock size={10} />
                            <span>{new Date(a.created_at).toLocaleString('en-GB')}</span>
                            {a.request_id && <span>• {a.request_id.slice(0,8)}</span>}
                          </div>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          </div>
        )}

      </div>
    </div>
  )
}

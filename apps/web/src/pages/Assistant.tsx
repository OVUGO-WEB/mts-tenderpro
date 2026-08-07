import { useState } from 'react'
import api from '../lib/api'

const EXAMPLES=[
  "What tenders are closing this week?",
  "Which company should bid for this?",
  "What's missing from this tender?",
  "Which BOQ items are still unpriced?",
  "Show me all certificates expiring in the next 30 days",
  "Which supplier has historically given me the best price?",
  "What is my expected profit?",
  "Compare this tender to similar tenders",
]

export default function Assistant(){
  const [q,setQ]=useState(EXAMPLES[0])
  const [tenderId,setTenderId]=useState('')
  const [answer,setAnswer]=useState<any>(null)
  const [loading,setLoading]=useState(false)

  const ask=async()=>{
    setLoading(true)
    try{
      const r=await api.post('/api/v1/ai/ask', {question: q, tender_id: tenderId || undefined})
      setAnswer(r.data)
    }catch(e:any){ setAnswer({error: e.response?.data?.detail || e.message}) }
    finally{ setLoading(false) }
  }

  return (
    <div className="p-4 md:p-6 max-w-[900px] mx-auto space-y-6">
      <div><h1 className="text-2xl font-black">AI Procurement Assistant (§42)</h1><p className="text-sm text-slate-500">Evidence-driven • Source-traceable • Never invent (§43) — VERIFIED / INFERRED / ESTIMATED / UNKNOWN / REQUIRES_REVIEW</p></div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
        <div className="text-xs font-bold tracking-widest text-slate-500">ASK IN NATURAL LANGUAGE</div>
        <textarea value={q} onChange={e=>setQ(e.target.value)} rows={2} className="w-full border border-slate-200 rounded-xl p-3 text-sm" placeholder="What tenders are closing this week?" />
        <input value={tenderId} onChange={e=>setTenderId(e.target.value)} placeholder="Tender ID (optional, for specific queries) — copy from Tenders list" className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm font-mono" />
        <div className="flex gap-2 flex-wrap">
          <button onClick={ask} disabled={loading} className="bg-[#0d2a54] text-white rounded-xl px-4 py-2 text-sm font-semibold disabled:opacity-50">{loading?'Thinking…':'Ask'}</button>
          <span className="text-xs text-slate-500 self-center">Provider: DEVELOPMENT PROVIDER — deterministic DB queries (swap to LLM/RAG when vector store added)</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map(ex=> <button key={ex} onClick={()=>setQ(ex)} className="text-xs border border-slate-200 bg-slate-50 rounded-full px-2.5 py-1 hover:bg-white">{ex}</button>)}
        </div>
      </div>

      {answer && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5">
          <div className="flex gap-2 items-center"><span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${answer.status?.includes('VERIFIED')?'bg-emerald-50 border-emerald-200 text-emerald-700': answer.status?.includes('UNKNOWN')?'bg-red-50 border-red-200 text-red-700':'bg-amber-50 border-amber-200 text-amber-700'}`}>{answer.status || '—'}</span><span className="text-xs text-slate-500">{answer.source || answer.rule || ''}</span></div>
          <div className="mt-3 font-semibold">{answer.answer || JSON.stringify(answer)}</div>
          {answer.evidence && (
            <div className="mt-3 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <div className="text-xs font-bold tracking-widest text-slate-500">EVIDENCE</div>
              <pre className="text-xs font-mono whitespace-pre-wrap mt-1 overflow-auto max-h-[300px]">{JSON.stringify(answer.evidence, null, 2)}</pre>
            </div>
          )}
          {answer.examples && <div className="mt-3 text-xs text-slate-500">Try: {answer.examples.join(' • ')}</div>}
        </div>
      )}

      <div className="bg-slate-900 text-white rounded-2xl p-5">
        <div className="font-bold text-sm">Safety (§43) — Hallucination Control</div>
        <div className="text-xs text-white/80 mt-1">Never invent: tender dates, prices, quantities, requirements, suppliers, company info, contract terms, signatures. If not verifiable → <b>UNKNOWN — HUMAN VERIFICATION REQUIRED</b>. Every answer traceable to structured DB evidence (field/value/confidence/document/page).</div>
      </div>
    </div>
  )
}

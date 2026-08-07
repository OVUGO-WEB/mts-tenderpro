import { useEffect, useState } from 'react'
import api from '../lib/api'
import { Sparkles, MessageSquare, FileText, ShieldCheck, TrendingUp, Users, Clock } from 'lucide-react'

const SUGGESTED=[
  {q:"What's missing?", icon: ShieldCheck, desc:"Compliance + pricing gaps"},
  {q:"Should we bid?", icon: TrendingUp, desc:"Bid recommendation + why"},
  {q:"Which items aren't priced?", icon: FileText, desc:"Unpriced BoQ • PRICE NOT VERIFIED"},
  {q:"Who should I contact?", icon: Users, desc:"Supplier ranking"},
  {q:"What tenders are closing this week?", icon: Clock, desc:"Countdowns"},
]

export default function Assistant(){
  const [q,setQ]=useState("What's missing?")
  const [tenderId,setTenderId]=useState('')
  const [tenders,setTenders]=useState<any[]>([])
  const [answer,setAnswer]=useState<any>(null)
  const [loading,setLoading]=useState(false)

  useEffect(()=>{ api.get('/api/v1/tenders').then(r=>setTenders(r.data.items)).catch(()=>{}) },[])

  const ask=async(suggested?:string)=>{
    const question=suggested||q
    if(suggested) setQ(suggested)
    setLoading(true)
    try{
      const r=await api.post('/api/v1/ai/ask', {question, tender_id: tenderId || undefined})
      setAnswer(r.data)
    }catch(e:any){ setAnswer({error: e.response?.data?.detail || e.message}) }
    finally{ setLoading(false) }
  }

  return (
    <div className="max-w-[1100px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">AI Tender Assistant</h1>
        <p className="text-sm text-slate-500 mt-1">Contextual procurement intelligence — evidence-driven, not a ChatGPT clone (§31)</p>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        {/* Context */}
        <div className="lg:col-span-1 space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Context</h3>
            <div className="mt-3">
              <div className="small">Active Tender</div>
              <select value={tenderId} onChange={e=>setTenderId(e.target.value)} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm">
                <option value="">All tenders (general)</option>
                {tenders.map(t=> <option key={t.id} value={t.id}>{t.tender_number} — {t.title.slice(0,30)}</option>)}
              </select>
              <div className="text-xs text-slate-500 mt-1">Answers use structured DB evidence for this tender when selected</div>
            </div>
          </div>

          <div className="bg-navy-700 text-white rounded-xl p-4">
            <div className="flex items-center gap-2"><Sparkles size={16} /><span className="font-black">TenderPro AI</span></div>
            <p className="text-sm text-white/80 mt-2">Ask about this tender…</p>
            <div className="mt-3 space-y-1.5">
              <div className="text-xs tracking-widest font-bold opacity-70">SUGGESTED QUESTIONS</div>
              {SUGGESTED.map(s=>(
                <button key={s.q} onClick={()=>ask(s.q)} className="w-full text-left flex items-center gap-2 bg-white/10 hover:bg-white/15 border border-white/20 rounded-xl px-3 py-2">
                  <s.icon size={14} className="shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-semibold leading-tight">{s.q}</div>
                    <div className="text-xs opacity-70">{s.desc}</div>
                  </div>
                </button>
              ))}
            </div>
            <button onClick={()=>ask()} disabled={loading} className="mt-3 w-full bg-white text-navy-700 rounded-xl py-2 text-sm font-bold disabled:opacity-50">{loading?'Thinking…':'Ask TenderPro AI'}</button>
            <div className="text-[11px] opacity-60 mt-2">Every answer traceable to structured evidence • Never invent per §43</div>
          </div>
        </div>

        {/* Ask + Answer */}
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="flex gap-2">
              <input value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>e.key==='Enter'&&ask()} placeholder="Ask about this tender…" className="flex-1 border border-slate-200 rounded-xl px-3 py-2.5 text-sm" />
              <button onClick={()=>ask()} disabled={loading} className="bg-navy-700 text-white rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50">Ask</button>
            </div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {SUGGESTED.map(s=> <button key={s.q} onClick={()=>ask(s.q)} className="text-xs border border-slate-200 bg-slate-50 hover:bg-white rounded-full px-2.5 py-1">{s.q}</button>)}
            </div>
          </div>

          {answer ? (
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="flex items-center gap-2">
                <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${answer.status?.includes('VERIFIED')?'bg-emerald-50 border-emerald-200 text-emerald-700': answer.status?.includes('UNKNOWN')?'bg-red-50 border-red-200 text-red-700':'bg-amber-50 border-amber-200 text-amber-700'}`}>{answer.status || '—'}</span>
                <span className="text-xs text-slate-500">{answer.source || answer.rule || ''}</span>
                <span className="ml-auto text-xs font-mono text-slate-400">{answer.status?.includes('VERIFIED')?'✓ Verified':'⚠ Review'}</span>
              </div>
              <div className="mt-3">
                <div className="flex gap-2">
                  <div className="w-7 h-7 rounded-full bg-navy-700 text-white grid place-items-center shrink-0"><Sparkles size={14} /></div>
                  <div className="flex-1 bg-slate-50 border border-slate-200 rounded-xl p-3">
                    <div className="font-semibold text-sm leading-relaxed">{answer.answer || answer.error || '—'}</div>
                    {answer.evidence && (
                      <div className="mt-3">
                        <div className="text-xs font-bold tracking-widest text-slate-500">EVIDENCE</div>
                        <div className="mt-1 bg-white border border-slate-200 rounded-xl p-2 max-h-[240px] overflow-auto">
                          <pre className="text-xs font-mono whitespace-pre-wrap">{JSON.stringify(answer.evidence, null, 2)}</pre>
                        </div>
                        <button className="mt-2 text-xs font-bold text-navy-700 hover:underline">View source → opens document/page</button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
              <div className="mt-3 text-xs text-slate-500 flex items-center gap-1"><MessageSquare size={12} /> Answers display evidence per §32 — structured DB, not LLM guess</div>
            </div>
          ) : (
            <div className="bg-white border border-dashed border-slate-300 rounded-xl p-8 text-center">
              <div className="w-10 h-10 rounded-full bg-slate-100 grid place-items-center mx-auto"><Sparkles size={18} className="text-slate-500" /></div>
              <div className="font-bold mt-3">Ask TenderPro AI</div>
              <div className="text-sm text-slate-500 mt-1 max-w-[400px] mx-auto">Select a tender and try a suggested question. The assistant queries structured tender data and shows evidence (field/value/confidence/document/page) — never invents per §43.</div>
              <div className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-navy-700 border border-slate-200 rounded-full px-3 py-1">Try: "What's missing?" → compliance + pricing gaps</div>
            </div>
          )}
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

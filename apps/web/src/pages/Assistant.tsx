import { useEffect, useState } from 'react'
import api from '../lib/api'
import { Sparkles, MessageSquare, FileText, ShieldCheck, TrendingUp, Users, Clock, Phone, Cpu } from 'lucide-react'

type Suggestion = { question: string; reason: string }
type Citation = {
  field: string
  value: string
  source: string
  confidence: number
  document: string | null
  page: number | null
  section: string | null
}

const DEFAULT_SUGGESTIONS: Suggestion[] = [
  { question: "What's missing?", reason: 'Compliance + pricing gaps' },
  { question: 'Should we bid?', reason: 'Bid recommendation + why' },
  { question: "Which items aren't priced?", reason: 'Unpriced BoQ • PRICE NOT VERIFIED' },
  { question: 'Who should I contact?', reason: 'Supplier ranking' },
  { question: "What's the risk?", reason: 'Risk assessment summary' },
]

const ICONS = [ShieldCheck, TrendingUp, FileText, Users, Clock, Cpu]

export default function Assistant() {
  const [q, setQ] = useState("What's missing?")
  const [tenderId, setTenderId] = useState('')
  const [tenders, setTenders] = useState<any[]>([])
  const [answer, setAnswer] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [suggestions, setSuggestions] = useState<Suggestion[]>(DEFAULT_SUGGESTIONS)
  const [context, setContext] = useState<any>(null)
  const [provider, setProvider] = useState<any>(null)

  useEffect(() => {
    api.get('/api/v1/tenders').then(r => setTenders(r.data.items)).catch(() => {})
    api.get('/api/v1/assistant/provider').then(r => setProvider(r.data)).catch(() => {})
  }, [])

  useEffect(() => {
    const key = tenderId || 'portfolio'
    api.get(`/api/v1/assistant/suggestions/${key}`)
      .then(r => setSuggestions(r.data.suggestions?.length ? r.data.suggestions : DEFAULT_SUGGESTIONS))
      .catch(() => setSuggestions(DEFAULT_SUGGESTIONS))
    api.get(`/api/v1/assistant/context/${key}`)
      .then(r => setContext(r.data))
      .catch(() => setContext(null))
  }, [tenderId])

  const ask = async (suggested?: string) => {
    const question = suggested || q
    if (suggested) setQ(suggested)
    setLoading(true)
    try {
      const r = await api.post('/api/v1/assistant/ask', { question, tender_id: tenderId || undefined })
      setAnswer(r.data)
    } catch (e: any) {
      setAnswer({ error: e.response?.data?.detail || e.message })
    } finally {
      setLoading(false)
    }
  }

  const citations: Citation[] = answer?.citations || []
  const status: string = answer?.status || ''

  return (
    <div className="max-w-[1100px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">AI Tender Assistant</h1>
        <p className="text-sm text-slate-500 mt-1">Contextual procurement intelligence — evidence-driven, not a ChatGPT clone (§42)</p>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        {/* Context */}
        <div className="lg:col-span-1 space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Context</h3>
            <div className="mt-3">
              <div className="small">Active Tender</div>
              <select value={tenderId} onChange={e => setTenderId(e.target.value)} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm">
                <option value="">All tenders (portfolio)</option>
                {tenders.map(t => <option key={t.id} value={t.id}>{t.tender_number} — {t.title.slice(0, 30)}</option>)}
              </select>
              <div className="text-xs text-slate-500 mt-1">Answers use structured DB evidence for this tender when selected</div>
            </div>

            {context?.tender && (
              <div className="mt-3 space-y-1 text-xs">
                <Row label="Status" value={context.tender.status} />
                <Row label="Closes" value={`${context.tender.closing_date ?? 'UNKNOWN'}${context.tender.days_until_closing != null ? ` (${context.tender.days_until_closing}d)` : ''}`} />
                <Row label="Compliance gaps" value={String(context.compliance?.gap_count ?? 0)} warn={(context.compliance?.gap_count ?? 0) > 0} />
                <Row label="Unpriced BoQ" value={`${context.boq?.unpriced_items ?? 0} / ${context.boq?.total_items ?? 0}`} warn={(context.boq?.unpriced_items ?? 0) > 0} />
                <Row label="Documents" value={String(context.documents?.total ?? 0)} />
                <Row label="RFQs awaiting" value={String(context.suppliers?.rfqs_awaiting_reply ?? 0)} />
              </div>
            )}
            {context?.portfolio && (
              <div className="mt-3 space-y-1 text-xs">
                <Row label="Active tenders" value={String(context.portfolio.active_tenders)} />
                <Row label="Closing ≤7 days" value={String(context.portfolio.closing_within_7_days?.length ?? 0)} warn={(context.portfolio.closing_within_7_days?.length ?? 0) > 0} />
                <Row label="Unpriced BoQ items" value={String(context.portfolio.unpriced_boq_items)} />
                <Row label="Suppliers" value={String(context.portfolio.suppliers)} />
              </div>
            )}
          </div>

          <div className="bg-navy-700 text-white rounded-xl p-4">
            <div className="flex items-center gap-2"><Sparkles size={16} /><span className="font-black">TenderPro AI</span></div>
            <p className="text-sm text-white/80 mt-2">Ask about this tender…</p>
            <div className="mt-3 space-y-1.5">
              <div className="text-xs tracking-widest font-bold opacity-70">SUGGESTED QUESTIONS</div>
              {suggestions.map((s, i) => {
                const Icon = ICONS[i % ICONS.length]
                return (
                  <button key={s.question} onClick={() => ask(s.question)} className="w-full text-left flex items-center gap-2 bg-white/10 hover:bg-white/15 border border-white/20 rounded-xl px-3 py-2">
                    <Icon size={14} className="shrink-0" />
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-semibold leading-tight">{s.question}</div>
                      <div className="text-xs opacity-70">{s.reason}</div>
                    </div>
                  </button>
                )
              })}
            </div>
            <button onClick={() => ask()} disabled={loading} className="mt-3 w-full bg-white text-navy-700 rounded-xl py-2 text-sm font-bold disabled:opacity-50">{loading ? 'Thinking…' : 'Ask TenderPro AI'}</button>
            <div className="text-[11px] opacity-60 mt-2">
              Every answer traceable to structured evidence • Never invent per §43
              {provider && <> • Provider: {provider.available ? provider.name : 'deterministic (no LLM)'}</>}
            </div>
          </div>
        </div>

        {/* Ask + Answer */}
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="flex gap-2">
              <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && ask()} placeholder="Ask about this tender…" className="flex-1 border border-slate-200 rounded-xl px-3 py-2.5 text-sm" />
              <button onClick={() => ask()} disabled={loading} className="bg-navy-700 text-white rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50">Ask</button>
            </div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {suggestions.map(s => <button key={s.question} onClick={() => ask(s.question)} className="text-xs border border-slate-200 bg-slate-50 hover:bg-white rounded-full px-2.5 py-1">{s.question}</button>)}
            </div>
          </div>

          {answer ? (
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="flex items-center gap-2">
                <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${status.includes('VERIFIED') ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : status.includes('UNKNOWN') ? 'bg-red-50 border-red-200 text-red-700' : 'bg-amber-50 border-amber-200 text-amber-700'}`}>{status || '—'}</span>
                {answer.confidence != null && (
                  <span className="text-xs font-mono text-slate-500">confidence {(answer.confidence * 100).toFixed(0)}%</span>
                )}
                {answer.intent && <span className="text-xs text-slate-400">intent: {answer.intent}</span>}
                <span className="ml-auto text-xs font-mono text-slate-400">{status.includes('VERIFIED') ? '✓ Verified' : '⚠ Review'}</span>
              </div>

              <div className="mt-3">
                <div className="flex gap-2">
                  <div className="w-7 h-7 rounded-full bg-navy-700 text-white grid place-items-center shrink-0"><Sparkles size={14} /></div>
                  <div className="flex-1 bg-slate-50 border border-slate-200 rounded-xl p-3">
                    <div className="text-sm leading-relaxed whitespace-pre-wrap">{answer.answer || answer.error || '—'}</div>

                    {answer.fallback && answer.support_phone && (
                      <a href={`tel:${answer.support_phone.replace(/\s/g, '')}`} className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold bg-red-50 border border-red-200 text-red-700 rounded-full px-3 py-1.5">
                        <Phone size={12} /> Call {answer.support_phone}
                      </a>
                    )}

                    {citations.length > 0 && (
                      <div className="mt-3">
                        <div className="text-xs font-bold tracking-widest text-slate-500">EVIDENCE ({citations.length})</div>
                        <div className="mt-1 bg-white border border-slate-200 rounded-xl divide-y divide-slate-100 max-h-[280px] overflow-auto">
                          {citations.map((c, i) => (
                            <div key={i} className="px-3 py-2">
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-mono font-bold text-navy-700">{c.field}</span>
                                <span className="ml-auto text-[11px] font-mono text-slate-400">{(c.confidence * 100).toFixed(0)}%</span>
                              </div>
                              <div className="text-sm mt-0.5">{c.value}</div>
                              <div className="text-[11px] text-slate-500 mt-0.5">
                                {c.source}
                                {c.document && <> • {c.document}</>}
                                {c.page != null && <> • p.{c.page}</>}
                                {c.section && <> • {c.section}</>}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {answer.follow_ups?.length > 0 && (
                      <div className="mt-3">
                        <div className="text-xs font-bold tracking-widest text-slate-500">FOLLOW UP</div>
                        <div className="flex flex-wrap gap-1.5 mt-1">
                          {answer.follow_ups.map((f: string) => (
                            <button key={f} onClick={() => ask(f)} className="text-xs border border-slate-200 bg-white hover:bg-slate-50 rounded-full px-2.5 py-1">{f}</button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
              <div className="mt-3 text-xs text-slate-500 flex items-center gap-1"><MessageSquare size={12} /> {answer.rule || 'Answers display evidence per §11 — structured DB, not LLM guess'}</div>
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

function Row({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-slate-500">{label}</span>
      <span className={`font-mono font-semibold ${warn ? 'text-amber-600' : 'text-slate-700'}`}>{value}</span>
    </div>
  )
}

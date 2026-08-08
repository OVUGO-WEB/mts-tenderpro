import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft, Clock, ListChecks, RefreshCw, Send, Phone, UserCheck, Check, AlertTriangle,
  FileText, ShieldCheck, Truck, Sparkles, ChevronRight, Upload, Loader2, Printer,
} from 'lucide-react'
import api from '../lib/api'
import { currency } from '../lib/utils'
import PipelineProgress from '../components/PipelineProgress'
import TaskDrawer from '../components/TaskDrawer'
import BoqLineDetail from '../components/BoqLineDetail'
import RfqGenerator from '../components/RfqGenerator'
import {
  loadDraftReport, bandStyle, priorityStyle, telLink,
  type DraftReport as Report, type BoqLine, type OpenItem, type ComplianceRow,
} from '../lib/autopilot'

function Section({ title, subtitle, icon: Icon, right, children }: {
  title: string; subtitle?: string; icon: any; right?: React.ReactNode; children: React.ReactNode
}) {
  return (
    <section className="bg-white border border-slate-200 rounded-2xl shadow-card">
      <header className="px-5 py-4 border-b border-slate-100 flex items-start justify-between gap-4">
        <div className="flex items-start gap-3 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-navy-50 text-navy-700 grid place-items-center shrink-0"><Icon size={17} /></div>
          <div className="min-w-0">
            <h2 className="h3">{title}</h2>
            {subtitle && <p className="text-xs text-slate-500 mt-0.5 leading-snug">{subtitle}</p>}
          </div>
        </div>
        {right && <div className="shrink-0">{right}</div>}
      </header>
      <div className="p-5">{children}</div>
    </section>
  )
}

function Bar({ pct, className }: { pct: number; className?: string }) {
  return (
    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
      <div className={`h-full rounded-full transition-all duration-700 ease-out ${className || 'bg-navy-700'}`} style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} />
    </div>
  )
}

const COMPLIANCE_STYLE: Record<ComplianceRow['band'], { chip: string; label: string }> = {
  ok: { chip: 'bg-emerald-50 border-emerald-200 text-emerald-700', label: 'OK' },
  expiring: { chip: 'bg-amber-50 border-amber-200 text-amber-800', label: 'EXPIRING' },
  expired: { chip: 'bg-orange-50 border-orange-200 text-orange-700', label: 'EXPIRED' },
  missing: { chip: 'bg-red-50 border-red-200 text-red-700', label: 'MISSING' },
  review: { chip: 'bg-slate-50 border-slate-200 text-slate-600', label: 'REVIEW' },
}

export default function DraftReport() {
  const { id } = useParams<{ id: string }>()
  const tenderId = id || ''
  const [report, setReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tasksOpen, setTasksOpen] = useState(false)
  const [rfqOpen, setRfqOpen] = useState(false)
  const [rfqSeed, setRfqSeed] = useState<{ itemIds: string[]; supplierId: string | null }>({ itemIds: [], supplierId: null })
  const [activeLine, setActiveLine] = useState<BoqLine | null>(null)
  const [assigned, setAssigned] = useState<Record<string, boolean>>({})
  const [countdown, setCountdown] = useState('—')
  const [confirming, setConfirming] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!tenderId) return
    try {
      const r = await loadDraftReport(tenderId)
      setReport(r)
      setError(null)
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || 'Could not build the draft report')
    } finally {
      setLoading(false)
    }
  }, [tenderId])

  useEffect(() => { void load() }, [load])

  useEffect(() => {
    const t = report?.tender
    if (!t?.closing_date) return
    const calc = () => {
      const closing = new Date(`${t.closing_date}T${t.closing_time || '12:00'}`)
      const diff = closing.getTime() - Date.now()
      if (diff <= 0) { setCountdown('Closed'); return }
      const d = Math.floor(diff / 86400000)
      const h = Math.floor((diff % 86400000) / 3600000)
      const m = Math.floor((diff % 3600000) / 60000)
      setCountdown(`${d}d ${h}h ${m}m`)
    }
    calc()
    const iv = setInterval(calc, 60000)
    return () => clearInterval(iv)
  }, [report?.tender])

  const blockers = useMemo(() => (report?.openItems || []).filter(i => i.priority === 'HIGH').length, [report])

  const openRfqFor = (item: OpenItem | BoqLine) => {
    const itemId = 'boqItemId' in item ? item.boqItemId : item.id
    const supplierId = 'suggestedSupplier' in item ? item.suggestedSupplier?.id ?? null : null
    setRfqSeed({ itemIds: itemId ? [itemId] : [], supplierId })
    setRfqOpen(true)
  }

  const confirmRequirement = async (reqId: string) => {
    setConfirming(reqId)
    try { await api.post(`/api/v1/tenders/${tenderId}/compliance/${reqId}/confirm`); await load() }
    catch { /* status stays as-is */ }
    finally { setConfirming(null) }
  }

  if (loading) {
    return (
      <div className="max-w-[1200px] mx-auto px-4 md:px-6 py-8 space-y-4">
        <div className="h-8 w-64 bg-slate-100 rounded-lg animate-pulse" />
        {[0, 1, 2].map(i => <div key={i} className="h-40 bg-white border border-slate-200 rounded-2xl animate-pulse" />)}
      </div>
    )
  }

  if (error || !report) {
    return (
      <div className="max-w-[720px] mx-auto px-6 py-16 text-center">
        <div className="w-12 h-12 rounded-full bg-red-50 border border-red-200 text-red-600 grid place-items-center mx-auto"><AlertTriangle size={22} /></div>
        <h1 className="h2 mt-4">Draft report unavailable</h1>
        <p className="text-sm text-slate-500 mt-1">{error}</p>
        <button onClick={() => { setLoading(true); void load() }} className="mt-4 bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold">Try again</button>
      </div>
    )
  }

  const { tender, coverage, pricing, supplierPlan, compliance, openItems, evidence, overallConfidence } = report
  const confBand = overallConfidence >= 80 ? bandStyle('VERIFIED') : overallConfidence >= 50 ? bandStyle('PROVISIONAL') : bandStyle('UNKNOWN')

  return (
    <div className="max-w-[1200px] mx-auto pb-16">
      {/* Header */}
      <div className="px-4 md:px-6 pt-5">
        <Link to={`/tenders/${tenderId}`} className="inline-flex items-center gap-1 text-xs font-bold tracking-wide text-slate-500 hover:text-slate-900">
          <ArrowLeft size={14} /> Back to tender
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="inline-flex items-center gap-1.5 text-[11px] font-bold tracking-widest text-navy-700 bg-navy-50 border border-blue-100 rounded-full px-2.5 py-1">
              <Sparkles size={12} /> AUTO-PILOT DRAFT REPORT
            </div>
            <h1 className="h1 mt-2 truncate">{tender?.title || 'Untitled tender'}</h1>
            <p className="text-sm text-slate-500 mt-1">
              {tender?.procuring_entity || '—'} · {tender?.location || 'Windhoek'} · generated {new Date(report.generatedAt).toLocaleString('en-GB')}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => setTasksOpen(true)} className="relative inline-flex items-center gap-1.5 border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm font-semibold hover:bg-slate-50">
              <ListChecks size={15} /> Tasks
              {openItems.length > 0 && <span className="ml-0.5 text-[10px] font-bold bg-navy-700 text-white rounded-full px-1.5 py-0.5">{openItems.length}</span>}
            </button>
            <button onClick={() => { setLoading(true); void load() }} className="inline-flex items-center gap-1.5 border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm font-semibold hover:bg-slate-50">
              <RefreshCw size={15} /> Refresh
            </button>
            <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm font-semibold hover:bg-slate-50">
              <Printer size={15} /> Export
            </button>
          </div>
        </div>
      </div>

      <div className="px-4 md:px-6 mt-5 space-y-5">
        <PipelineProgress stage={report.stage} state={report.stageState} onRefresh={() => { void load() }} />

        {/* Summary Card */}
        <section className="bg-white border border-slate-200 rounded-2xl shadow-card overflow-hidden">
          <div className="bg-navy-700 text-white px-5 py-4 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-[11px] font-bold tracking-widest opacity-70">TENDER</div>
              <div className="font-mono text-lg font-bold mt-0.5">{tender?.tender_number || '—'}</div>
            </div>
            <div className="flex items-center gap-2">
              <Clock size={16} className="opacity-70" />
              <div>
                <div className="text-[11px] font-bold tracking-widest opacity-70">CLOSING IN</div>
                <div className="font-mono font-bold">{countdown}</div>
              </div>
            </div>
            <div>
              <div className="text-[11px] font-bold tracking-widest opacity-70">CLOSING</div>
              <div className="font-semibold mt-0.5">{tender?.closing_date || '—'} {tender?.closing_time || ''}</div>
            </div>
            <span className="text-[11px] font-bold tracking-wide bg-white/15 border border-white/25 rounded-full px-3 py-1">
              {(tender?.status || 'UNKNOWN').replace(/_/g, ' ')}
            </span>
          </div>
          <div className="p-5 grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <div className="small">OVERALL CONFIDENCE</div>
              <div className="flex items-baseline gap-2 mt-1">
                <span className="metric">{overallConfidence}%</span>
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${confBand.chip}`}>
                  {overallConfidence >= 80 ? 'HIGH' : overallConfidence >= 50 ? 'MODERATE' : 'LOW'}
                </span>
              </div>
              <div className="mt-2"><Bar pct={overallConfidence} className={confBand.bar} /></div>
            </div>
            <div>
              <div className="small">BLOCKERS</div>
              <div className="metric mt-1">{blockers}</div>
              <div className="text-xs text-slate-500 mt-1">{blockers === 0 ? 'Nothing blocking submission' : 'Must be cleared before READY'}</div>
            </div>
            <div>
              <div className="small">DOCUMENTS</div>
              <div className="metric mt-1">{report.documents.length}</div>
              <div className="text-xs text-slate-500 mt-1">{report.documents.filter(d => d.ocr_status === 'DONE').length} scanned</div>
            </div>
            <div>
              <div className="small">EST. VALUE</div>
              <div className="metric text-lg mt-1">{tender?.estimated_value ? currency(tender.estimated_value) : '—'}</div>
              <div className="text-xs text-slate-500 mt-1">Procuring entity estimate</div>
            </div>
          </div>
        </section>

        {/* BOQ Coverage */}
        <Section
          title="BOQ Coverage"
          subtitle="How much of the bill of quantities has a defensible price behind it."
          icon={FileText}
          right={<Link to={`/tenders/${tenderId}`} className="inline-flex items-center gap-1 text-xs font-bold text-navy-700 hover:underline">Open BOQ <ChevronRight size={13} /></Link>}
        >
          <div className="flex items-baseline justify-between">
            <div className="metric">{coverage.matchedPct}%</div>
            <div className="text-sm text-slate-500">{coverage.verified + coverage.provisional} of {coverage.total} lines matched</div>
          </div>
          <div className="mt-3 h-3 bg-slate-100 rounded-full overflow-hidden flex">
            <div className="h-full bg-emerald-500 transition-all duration-700 ease-out" style={{ width: `${coverage.total ? (coverage.verified / coverage.total) * 100 : 0}%` }} />
            <div className="h-full bg-amber-500 transition-all duration-700 ease-out" style={{ width: `${coverage.total ? (coverage.provisional / coverage.total) * 100 : 0}%` }} />
            <div className="h-full bg-red-500 transition-all duration-700 ease-out" style={{ width: `${coverage.total ? (coverage.unknown / coverage.total) * 100 : 0}%` }} />
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {([['VERIFIED', coverage.verified], ['PROVISIONAL', coverage.provisional], ['UNKNOWN', coverage.unknown]] as const).map(([b, n]) => (
              <span key={b} className={`inline-flex items-center gap-1.5 text-[11px] font-bold px-2.5 py-1 rounded-full border ${bandStyle(b).chip}`}>
                <span className={`w-1.5 h-1.5 rounded-full ${bandStyle(b).dot}`} /> {b} {n}
              </span>
            ))}
          </div>

          {report.boq.length > 0 && (
            <div className="mt-4 border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-[11px] tracking-wide text-slate-500">
                  <tr>
                    <th className="text-left font-bold px-3 py-2">ITEM</th>
                    <th className="text-left font-bold px-3 py-2">DESCRIPTION</th>
                    <th className="text-right font-bold px-3 py-2">QTY</th>
                    <th className="text-right font-bold px-3 py-2">UNIT PRICE</th>
                    <th className="text-right font-bold px-3 py-2">TOTAL</th>
                    <th className="text-right font-bold px-3 py-2">STATUS</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {report.boq.map(b => (
                    <tr key={b.id} onClick={() => setActiveLine(b)} className="hover:bg-slate-50 cursor-pointer">
                      <td className="px-3 py-2 font-mono text-xs text-slate-500">{b.item_number || '—'}</td>
                      <td className="px-3 py-2 max-w-[320px] truncate">{b.description}</td>
                      <td className="px-3 py-2 text-right tabular-nums text-slate-600">{b.quantity ?? '—'} {b.unit || ''}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{b.unit_price != null ? currency(b.unit_price) : <span className="text-red-600 font-semibold">—</span>}</td>
                      <td className="px-3 py-2 text-right tabular-nums font-semibold">{b.total_price != null ? currency(b.total_price) : '—'}</td>
                      <td className="px-3 py-2 text-right">
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${bandStyle(b.band).chip}`}>{b.band}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {report.boq.length === 0 && (
            <div className="mt-4 border border-dashed border-slate-200 rounded-xl p-6 text-center text-sm text-slate-500">
              No BOQ lines captured. Upload the tender pack or add lines manually.
            </div>
          )}
        </Section>

        {/* Pricing Summary */}
        <Section title="Pricing Summary" subtitle="All totals are calculated server-side in code — never estimated by the assistant." icon={Truck}>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              { k: 'SUBTOTAL (EXCL. VAT)', v: currency(pricing.subtotal) },
              { k: `VAT (${Math.round(pricing.vatRate * 100)}%)`, v: currency(pricing.vat) },
              { k: 'FINAL TOTAL (INCL. VAT)', v: currency(pricing.total), strong: true },
              { k: 'AVERAGE MARGIN', v: `${pricing.avgMargin.toFixed(1)}%` },
            ].map(x => (
              <div key={x.k} className={`rounded-xl p-3 border ${x.strong ? 'bg-navy-700 border-navy-700 text-white' : 'border-slate-200'}`}>
                <div className={`text-[10px] font-bold tracking-widest ${x.strong ? 'opacity-70' : 'text-slate-500'}`}>{x.k}</div>
                <div className="text-lg font-black tabular-nums mt-1">{x.v}</div>
              </div>
            ))}
          </div>
          {coverage.unknown > 0 && (
            <div className="mt-3 text-xs text-slate-500">
              This total excludes {coverage.unknown} unpriced line{coverage.unknown === 1 ? '' : 's'} — it is not the final bid price.
            </div>
          )}
          {pricing.flags.length > 0 && (
            <div className="mt-4 space-y-2">
              <div className="small">RISK FLAGS</div>
              {pricing.flags.map((f, i) => (
                <div key={i} className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-xs ${priorityStyle(f.level)}`}>
                  <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                  <span className="font-medium leading-snug">{f.message}</span>
                </div>
              ))}
            </div>
          )}
        </Section>

        {/* Supplier Plan */}
        <Section title="Supplier Plan" subtitle="Suggested supplier per category, with the reasoning behind each pick." icon={UserCheck}
          right={<button onClick={() => { setRfqSeed({ itemIds: [], supplierId: null }); setRfqOpen(true) }} className="inline-flex items-center gap-1.5 bg-navy-700 text-white rounded-xl px-3 py-1.5 text-xs font-bold"><Send size={13} /> New RFQ</button>}>
          {supplierPlan.length === 0 ? (
            <div className="border border-dashed border-slate-200 rounded-xl p-6 text-center text-sm text-slate-500">
              No BOQ categories to plan yet.
            </div>
          ) : (
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-[11px] tracking-wide text-slate-500">
                  <tr>
                    <th className="text-left font-bold px-3 py-2">CATEGORY</th>
                    <th className="text-left font-bold px-3 py-2">SUGGESTED SUPPLIER</th>
                    <th className="text-left font-bold px-3 py-2">RATIONALE</th>
                    <th className="text-right font-bold px-3 py-2">LINES</th>
                    <th className="text-right font-bold px-3 py-2">ACTION</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {supplierPlan.map(row => {
                    const tel = telLink(row.supplier?.phone)
                    return (
                      <tr key={row.category} className="align-top hover:bg-slate-50">
                        <td className="px-3 py-2.5 font-semibold whitespace-nowrap">
                          {row.category}
                          <span className={`ml-2 text-[10px] font-bold px-1.5 py-0.5 rounded-full border ${bandStyle(row.coverage).chip}`}>{row.coverage}</span>
                        </td>
                        <td className="px-3 py-2.5">
                          {row.supplier ? (
                            <>
                              <div className="font-medium">{row.supplier.company_name}</div>
                              <div className="text-[11px] text-slate-400">{row.supplier.contact_person || '—'} · {row.supplier.phone || 'no phone'}</div>
                            </>
                          ) : <span className="text-red-600 font-semibold text-xs">None on record</span>}
                        </td>
                        <td className="px-3 py-2.5 text-xs text-slate-500 max-w-[340px] leading-snug">{row.rationale}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{row.itemCount}</td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap">
                          <button onClick={() => { setRfqSeed({ itemIds: [], supplierId: row.supplier?.id ?? null }); setRfqOpen(true) }}
                            className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-bold hover:bg-white">
                            <Send size={11} /> RFQ
                          </button>
                          {tel && (
                            <a href={tel} className="ml-1.5 inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-bold hover:bg-white">
                              <Phone size={11} /> Call
                            </a>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Section>

        {/* Compliance Checklist */}
        <Section title="Compliance Checklist" subtitle="Namibian mandatory requirements evaluated against the company document vault." icon={ShieldCheck}>
          <div className="space-y-2">
            {compliance.length === 0 && <div className="text-sm text-slate-500">No requirements evaluated yet.</div>}
            {compliance.map(c => {
              const s = COMPLIANCE_STYLE[c.band]
              return (
                <div key={c.id} className="flex flex-wrap items-center gap-3 border border-slate-200 rounded-xl px-3 py-2.5 hover:shadow-card transition-shadow">
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border shrink-0 ${s.chip}`}>{s.label}</span>
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-sm">
                      {c.requirement}
                      {c.mandatory && <span className="ml-1.5 text-[10px] font-bold text-red-600">MANDATORY</span>}
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {c.expiry_date ? `Expires ${c.expiry_date}` : 'No expiry recorded'}{c.source_page ? ` · page ${c.source_page}` : ''}
                    </div>
                  </div>
                  <div className="flex gap-1.5 shrink-0">
                    {c.band !== 'ok' && (
                      <button onClick={() => void confirmRequirement(c.id)} disabled={confirming === c.id}
                        className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold hover:bg-slate-50 disabled:opacity-40">
                        {confirming === c.id ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} />} Confirm
                      </button>
                    )}
                    <Link to="/vault" className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold hover:bg-slate-50">
                      <Upload size={12} /> Vault
                    </Link>
                  </div>
                </div>
              )
            })}
          </div>
        </Section>

        {/* Conflicts & Unknowns */}
        <Section
          title="Conflicts & Unknowns"
          subtitle="Everything the pipeline could not resolve on its own. Nothing here is guessed."
          icon={AlertTriangle}
          right={<button onClick={() => setTasksOpen(true)} className="inline-flex items-center gap-1 text-xs font-bold text-navy-700 hover:underline">Open task drawer <ChevronRight size={13} /></button>}
        >
          {openItems.length === 0 ? (
            <div className="border border-dashed border-emerald-200 bg-emerald-50/40 rounded-xl p-6 text-center">
              <div className="w-11 h-11 rounded-full bg-white border border-emerald-200 text-emerald-600 grid place-items-center mx-auto"><Check size={20} strokeWidth={3} /></div>
              <div className="font-bold text-sm mt-3">No unresolved items</div>
              <p className="text-xs text-slate-500 mt-1">Every line has a price and every mandatory document is in place.</p>
            </div>
          ) : (
            <div className="space-y-2">
              {openItems.map(item => {
                const tel = telLink(item.suggestedSupplier?.phone)
                const isAssigned = assigned[item.id]
                return (
                  <div key={item.id} className={`border rounded-xl px-3 py-3 transition-shadow hover:shadow-card ${isAssigned ? 'border-emerald-200 bg-emerald-50/40' : 'border-slate-200'}`}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full border ${priorityStyle(item.priority)}`}>{item.priority}</span>
                          {isAssigned && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full border bg-emerald-50 border-emerald-200 text-emerald-700">ASSIGNED</span>}
                        </div>
                        <div className="font-semibold text-sm mt-1 break-words">{item.title}</div>
                        <div className="text-xs text-slate-500 mt-0.5 leading-snug">{item.detail}</div>
                      </div>
                      <div className="flex flex-wrap gap-1.5 shrink-0">
                        {(item.kind === 'BOQ_UNKNOWN' || item.kind === 'BOQ_PROVISIONAL') && (
                          <button onClick={() => openRfqFor(item)} className="inline-flex items-center gap-1 bg-navy-700 text-white rounded-lg px-2.5 py-1.5 text-[11px] font-bold">
                            <Send size={12} /> Send RFQ
                          </button>
                        )}
                        {tel && (
                          <a href={tel} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold hover:bg-slate-50">
                            <Phone size={12} /> Call Supplier
                          </a>
                        )}
                        <button onClick={() => setAssigned(a => ({ ...a, [item.id]: !a[item.id] }))}
                          className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold hover:bg-slate-50">
                          <UserCheck size={12} /> {isAssigned ? 'Unassign' : 'Assign'}
                        </button>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </Section>

        {/* Evidence Appendix */}
        <Section title="Evidence Appendix" subtitle="Every extracted field traced to its source document, page and section." icon={FileText}>
          {evidence.length === 0 ? (
            <div className="border border-dashed border-slate-200 rounded-xl p-6 text-center text-sm text-slate-500">
              No extractions recorded. Run the scan on the tender documents.
            </div>
          ) : (
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-[11px] tracking-wide text-slate-500">
                  <tr>
                    <th className="text-left font-bold px-3 py-2">FIELD</th>
                    <th className="text-left font-bold px-3 py-2">VALUE</th>
                    <th className="text-left font-bold px-3 py-2">SOURCE</th>
                    <th className="text-right font-bold px-3 py-2">CONFIDENCE</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {evidence.map((e, i) => {
                    const b = e.confidence >= 0.85 ? bandStyle('VERIFIED') : e.confidence >= 0.5 ? bandStyle('PROVISIONAL') : bandStyle('UNKNOWN')
                    return (
                      <tr key={i} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-semibold whitespace-nowrap">{e.field}</td>
                        <td className="px-3 py-2 max-w-[280px] truncate">{e.value || '—'}</td>
                        <td className="px-3 py-2">
                          <Link to={`/tenders/${tenderId}`} className="inline-flex items-center gap-1 text-xs font-semibold text-navy-700 hover:underline">
                            <FileText size={12} />
                            {e.document} · p{e.page}{e.table ? ` · ${e.table}` : ''}{e.row != null ? ` · row ${e.row}` : ''}
                          </Link>
                          <div className="text-[11px] text-slate-400">{e.section}</div>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${b.chip}`}>{Math.round(e.confidence * 100)}%</span>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-[11px] text-slate-400">
            Field / Value / Confidence / Document / Page / Section is stored for every extraction. Human review is required before pricing is finalised.
          </p>
        </Section>
      </div>

      {/* Floating task button (mobile) */}
      <button onClick={() => setTasksOpen(true)}
        className="md:hidden fixed bottom-[88px] right-4 z-30 px-4 py-3 rounded-full bg-navy-700 text-white shadow-lg inline-flex items-center gap-2 text-sm font-bold">
        <ListChecks size={16} /> {openItems.length}
      </button>

      <TaskDrawer
        open={tasksOpen}
        onClose={() => setTasksOpen(false)}
        tenderId={tenderId}
        items={openItems}
        loading={loading}
        onRefresh={load}
        onSendRfq={openRfqFor}
      />

      <BoqLineDetail
        open={!!activeLine}
        onClose={() => setActiveLine(null)}
        line={activeLine}
        tenderId={tenderId}
        suppliers={report.suppliers}
        onSaved={load}
        onRequestRfq={openRfqFor}
      />

      <RfqGenerator
        open={rfqOpen}
        onClose={() => setRfqOpen(false)}
        tender={tender}
        boqItems={report.boq}
        selectedItemIds={rfqSeed.itemIds}
        suppliers={report.suppliers}
        preferredSupplierId={rfqSeed.supplierId}
        onSent={load}
      />
    </div>
  )
}

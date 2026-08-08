import { useEffect, useMemo, useState } from 'react'
import { X, Check, Loader2, Sparkles, PencilLine, FileText, ArrowRight, AlertTriangle, Phone, Send } from 'lucide-react'
import api from '../lib/api'
import { currency } from '../lib/utils'
import { bandStyle, telLink, type BoqLine, type SupplierRef } from '../lib/autopilot'

export interface BoqLineDetailProps {
  open: boolean
  onClose: () => void
  line: BoqLine | null
  tenderId: string
  suppliers: SupplierRef[]
  onSaved?: () => void
  onRequestRfq?: (line: BoqLine) => void
}

interface Candidate {
  supplierId: string | null
  supplierName: string
  unitPrice: number
  currency: string
  confidence: number
  source: string
  evidence: string
  leadTimeDays: number | null
  recommended: boolean
}

/** Unit conversion factors normalised to a base unit per family. */
const UOM_FAMILIES: { base: string; units: Record<string, number> }[] = [
  { base: 'm', units: { mm: 0.001, cm: 0.01, m: 1, km: 1000 } },
  { base: 'kg', units: { g: 0.001, kg: 1, t: 1000, ton: 1000, tonne: 1000 } },
  { base: 'l', units: { ml: 0.001, l: 1, kl: 1000, m3: 1000 } },
  { base: 'm2', units: { cm2: 0.0001, m2: 1, ha: 10000 } },
  { base: 'ea', units: { ea: 1, each: 1, no: 1, unit: 1, pc: 1, pcs: 1, dozen: 12, box: 1 } },
]

function normaliseUnit(u: string | null | undefined): string {
  if (!u) return ''
  return u.toLowerCase().replace(/[.\s]/g, '').replace('³', '3').replace('²', '2')
}

function familyOf(unit: string) {
  const n = normaliseUnit(unit)
  return UOM_FAMILIES.find(f => n in f.units) || null
}

function convert(value: number, from: string, to: string): number | null {
  const f = familyOf(from)
  if (!f) return null
  const a = f.units[normaliseUnit(from)]
  const b = f.units[normaliseUnit(to)]
  if (a == null || b == null) return null
  return (value * a) / b
}

/** Title-case and strip filler so lines match supplier catalogues. */
function normaliseName(description: string): string {
  return description
    .replace(/\s+/g, ' ')
    .replace(/\b(supply and install|supply only|as per spec(ification)?|approved equal|or similar)\b/gi, '')
    .replace(/[,;]\s*$/, '')
    .trim()
    .replace(/\b\w/g, c => c.toUpperCase())
}

export default function BoqLineDetail({ open, onClose, line, tenderId, suppliers, onSaved, onRequestRfq }: BoqLineDetailProps) {
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [loading, setLoading] = useState(false)
  const [override, setOverride] = useState<string>('')
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [convertTo, setConvertTo] = useState<string>('')

  useEffect(() => {
    if (!open || !line) return
    setError(null)
    setOverride(line.unit_price != null ? String(line.unit_price) : '')
    setNote('')
    setConvertTo(normaliseUnit(line.unit) || '')
    setLoading(true)
    const q = normaliseName(line.description).split(' ').slice(0, 3).join(' ')
    api.get('/api/v1/prices/search', { params: { q, limit: 8 } })
      .then(r => {
        const rows: any[] = r.data.items || r.data.results || []
        const mapped: Candidate[] = rows.map((row: any) => ({
          supplierId: row.supplier_id ? String(row.supplier_id) : null,
          supplierName: row.supplier_name || row.supplier || 'Unknown supplier',
          unitPrice: Number(row.unit_price ?? row.price ?? 0),
          currency: row.currency || 'NAD',
          confidence: Number(row.confidence ?? 0.6),
          source: row.source || 'Price memory',
          evidence: row.quote_date || row.recorded_at || row.created_at || 'no date on record',
          leadTimeDays: row.lead_time_days ?? null,
          recommended: false,
        })).filter(c => c.unitPrice > 0)
        mapped.sort((a, b) => b.confidence - a.confidence || a.unitPrice - b.unitPrice)
        if (mapped.length) mapped[0].recommended = true
        setCandidates(mapped)
      })
      .catch(() => setCandidates([]))
      .finally(() => setLoading(false))
  }, [open, line])

  const family = useMemo(() => (line ? familyOf(line.unit || '') : null), [line])
  const converted = useMemo(() => {
    if (!line?.quantity || !line.unit || !convertTo) return null
    const v = convert(line.quantity, line.unit, convertTo)
    return v == null ? null : v
  }, [line, convertTo])

  if (!open || !line) return null

  const style = bandStyle(line.band)
  const parsedOverride = parseFloat(override)
  const lineTotal = line.quantity && !isNaN(parsedOverride) ? line.quantity * parsedOverride : null

  const apply = async (price: number, sourceNote: string) => {
    setSaving(true); setError(null)
    try {
      await api.put(`/api/v1/tenders/${tenderId}/boq/${line.id}`, {
        unit_price: price,
        specification: note ? `${line.specification ? line.specification + ' — ' : ''}${note}` : line.specification,
      })
      onSaved?.()
      onClose()
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || `Could not save (${sourceNote})`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center p-0 md:p-6">
      <div className="absolute inset-0 bg-slate-900/30 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full md:max-w-3xl max-h-[92vh] bg-white md:rounded-2xl rounded-t-2xl border border-slate-200 shadow-xl flex flex-col slide-up">
        <div className="px-5 py-4 border-b border-slate-100 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="small">BOQ LINE {line.item_number || ''}</span>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${style.chip}`}>{line.band}</span>
            </div>
            <h2 className="h2 mt-0.5 truncate">{normaliseName(line.description)}</h2>
            <p className="text-xs text-slate-500 mt-0.5 truncate">
              Original: {line.description}{line.source_page ? ` · page ${line.source_page}` : ''}
            </p>
          </div>
          <button onClick={onClose} className="w-8 h-8 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50 shrink-0"><X size={15} /></button>
        </div>

        <div className="flex-1 overflow-auto p-5 space-y-5">
          {/* Quantity + UOM converter */}
          <div className="grid sm:grid-cols-3 gap-3">
            <div className="border border-slate-200 rounded-xl p-3">
              <div className="small">QUANTITY</div>
              <div className="metric text-lg mt-1">{line.quantity ?? '—'} <span className="text-sm font-normal text-slate-500">{line.unit || ''}</span></div>
            </div>
            <div className="border border-slate-200 rounded-xl p-3">
              <div className="small">CURRENT UNIT PRICE</div>
              <div className="metric text-lg mt-1">{line.unit_price != null ? currency(line.unit_price) : '—'}</div>
            </div>
            <div className="border border-slate-200 rounded-xl p-3">
              <div className="small">LINE TOTAL</div>
              <div className="metric text-lg mt-1">{line.total_price != null ? currency(line.total_price) : '—'}</div>
            </div>
          </div>

          {family && (
            <div className="border border-slate-200 rounded-xl p-3 bg-slate-50/60">
              <div className="small">UNIT CONVERTER</div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                <span className="font-semibold">{line.quantity ?? 0} {line.unit}</span>
                <ArrowRight size={14} className="text-slate-400" />
                <select value={convertTo} onChange={e => setConvertTo(e.target.value)} className="border border-slate-200 rounded-lg px-2 py-1 text-sm bg-white">
                  {Object.keys(family.units).map(u => <option key={u} value={u}>{u}</option>)}
                </select>
                <span className="font-bold text-navy-700 tabular-nums">
                  {converted != null ? converted.toLocaleString('en-NA', { maximumFractionDigits: 4 }) : '—'}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-slate-400">Conversion is arithmetic only — it does not change the tender quantity until you save.</div>
            </div>
          )}

          {/* Candidates */}
          <div>
            <div className="flex items-center justify-between">
              <div className="small">CANDIDATE SUPPLIERS &amp; PRICES</div>
              {loading && <Loader2 size={14} className="animate-spin text-slate-400" />}
            </div>
            <div className="mt-2 space-y-2">
              {!loading && candidates.length === 0 && (
                <div className="border border-dashed border-slate-200 rounded-xl p-5 text-center">
                  <div className="text-sm font-semibold text-slate-700">No price on record</div>
                  <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">Nothing in price memory matches this item. Request a quote rather than estimating.</p>
                  <div className="mt-3 flex flex-wrap gap-2 justify-center">
                    {onRequestRfq && (
                      <button onClick={() => { onClose(); onRequestRfq(line) }} className="inline-flex items-center gap-1.5 bg-navy-700 text-white rounded-xl px-3 py-2 text-xs font-bold"><Send size={13} /> Send RFQ</button>
                    )}
                    {suppliers[0] && telLink(suppliers[0].phone) && (
                      <a href={telLink(suppliers[0].phone)!} className="inline-flex items-center gap-1.5 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold hover:bg-slate-50"><Phone size={13} /> Call {suppliers[0].company_name}</a>
                    )}
                  </div>
                </div>
              )}
              {candidates.map((c, i) => {
                const cb = c.confidence >= 0.85 ? bandStyle('VERIFIED') : bandStyle('PROVISIONAL')
                return (
                  <div key={i} className={`border rounded-xl p-3 transition-shadow hover:shadow-card ${c.recommended ? 'border-navy-600/40 bg-navy-50/40' : 'border-slate-200'}`}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm">{c.supplierName}</span>
                          {c.recommended && <span className="inline-flex items-center gap-1 text-[10px] font-bold bg-navy-700 text-white px-2 py-0.5 rounded-full"><Sparkles size={10} /> RECOMMENDED</span>}
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${cb.chip}`}>{Math.round(c.confidence * 100)}%</span>
                        </div>
                        <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-1">
                          <FileText size={11} /> {c.source} · {c.evidence}{c.leadTimeDays != null ? ` · ${c.leadTimeDays}d lead` : ''}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="font-black tabular-nums">{currency(c.unitPrice)}</div>
                        {line.quantity && <div className="text-[11px] text-slate-500 tabular-nums">= {currency(c.unitPrice * line.quantity)}</div>}
                      </div>
                    </div>
                    <div className="mt-2 flex gap-2">
                      <button onClick={() => apply(c.unitPrice, c.supplierName)} disabled={saving}
                        className="inline-flex items-center gap-1 bg-navy-700 text-white rounded-lg px-3 py-1.5 text-[11px] font-bold disabled:opacity-40">
                        <Check size={12} /> {c.recommended ? 'Choose recommended' : 'Use this price'}
                      </button>
                      <button onClick={() => setOverride(String(c.unitPrice))} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-3 py-1.5 text-[11px] font-bold hover:bg-white">
                        <PencilLine size={12} /> Override
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Manual override */}
          <div className="border border-slate-200 rounded-xl p-4">
            <div className="small">MANUAL OVERRIDE</div>
            <div className="mt-2 grid sm:grid-cols-2 gap-3">
              <div>
                <label className="text-[11px] font-semibold text-slate-500">Unit price (NAD, excl. VAT)</label>
                <input type="number" step="0.01" min="0" value={override} onChange={e => setOverride(e.target.value)}
                  className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm tabular-nums" placeholder="0.00" />
              </div>
              <div>
                <label className="text-[11px] font-semibold text-slate-500">Resulting line total</label>
                <div className="mt-1 border border-slate-100 bg-slate-50 rounded-xl px-3 py-2 text-sm font-bold tabular-nums">
                  {lineTotal != null ? currency(lineTotal) : '—'}
                </div>
              </div>
            </div>
            <div className="mt-3">
              <label className="text-[11px] font-semibold text-slate-500">Note (recorded on the line)</label>
              <textarea value={note} onChange={e => setNote(e.target.value)} rows={2} placeholder="e.g. Verbal quote from Kobus at Pupkewitz, 12 Aug — written quote to follow."
                className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm resize-none" />
            </div>
            <p className="mt-2 text-[11px] text-slate-400">Overrides are audit-logged. Totals are recalculated server-side, never by the assistant.</p>
          </div>

          {error && (
            <div className="flex items-center gap-2 bg-red-50 border border-red-200 text-red-700 rounded-xl px-3 py-2 text-xs font-semibold">
              <AlertTriangle size={14} /> {error}
            </div>
          )}
        </div>

        <div className="px-5 py-3 border-t border-slate-100 flex justify-end gap-2">
          <button onClick={onClose} className="border border-slate-200 bg-white rounded-xl px-4 py-2 text-sm font-semibold hover:bg-slate-50">Cancel</button>
          <button onClick={() => apply(parsedOverride, 'manual override')} disabled={saving || isNaN(parsedOverride) || parsedOverride < 0}
            className="inline-flex items-center gap-1.5 bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-40">
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />} Save override
          </button>
        </div>
      </div>
    </div>
  )
}

import { useEffect, useMemo, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'
import { Search, Download, Plus, TrendingUp, TrendingDown, Minus, AlertCircle, X, BarChart3 } from 'lucide-react'

type PriceRecord = {
  id: string
  supplier_id: string | null
  supplier_name?: string | null
  product_original: string
  product_normalized: string
  price: number
  currency: string
  vat_status: string | null
  quantity: number | null
  unit: string | null
  source_type: string
  source_reference: string | null
  confidence: number | null
  verified_date: string | null
  age_days?: number | null
  verdict?: string
  verdict_reason?: string
  created_at?: string
}

type SearchResult = {
  query: string
  records: PriceRecord[]
  best_price: number | null
  worst_price: number | null
  average_price: number | null
  median_price: number | null
  source_count: number
  provider: string
  rule?: string
}

const VERDICTS = ['RECOMMENDED', 'ACCEPTABLE', 'REVIEW_NEEDED', 'STALE'] as const
const SOURCE_TYPES = ['QUOTE', 'INVOICE', 'CATALOGUE', 'MANUAL', 'AWARD'] as const

function verdictStyle(v?: string | null) {
  switch ((v || '').toUpperCase()) {
    case 'RECOMMENDED': return 'bg-emerald-50 border-emerald-200 text-emerald-700'
    case 'ACCEPTABLE': return 'bg-amber-50 border-amber-200 text-amber-700'
    case 'REVIEW_NEEDED': return 'bg-orange-50 border-orange-200 text-orange-700'
    case 'STALE': return 'bg-red-50 border-red-200 text-red-700'
    default: return 'bg-slate-50 border-slate-200 text-slate-600'
  }
}

function Sparkline({ values }: { values: number[] }) {
  if (values.length < 2) return <span className="text-[11px] text-slate-400">—</span>
  const w = 96, h = 26, min = Math.min(...values), max = Math.max(...values)
  const span = max - min || 1
  const pts = values.map((v, i) => {
    const x = (i / (values.length - 1)) * w
    const y = h - ((v - min) / span) * (h - 4) - 2
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
  const rising = values[values.length - 1] >= values[0]
  const stroke = rising ? '#dc2626' : '#0e8a3e'
  return (
    <svg width={w} height={h} className="overflow-visible">
      <polyline points={pts} fill="none" stroke={stroke} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={w} cy={h - ((values[values.length - 1] - min) / span) * (h - 4) - 2} r={2.2} fill={stroke} />
    </svg>
  )
}

export default function PriceMemory() {
  const [q, setQ] = useState('')
  const [records, setRecords] = useState<PriceRecord[]>([])
  const [result, setResult] = useState<SearchResult | null>(null)
  const [suppliers, setSuppliers] = useState<any[]>([])
  const [supplierFilter, setSupplierFilter] = useState('')
  const [sourceFilter, setSourceFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [importing, setImporting] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm<any>({
    defaultValues: { product_name: '', price: '', supplier_id: '', unit: '', quantity: '', source_type: 'MANUAL', source_reference: '', vat_inclusive: false, confidence: '0.8' },
  })

  const supplierName = (id: string | null | undefined) =>
    suppliers.find((s) => s.id === id)?.company_name || null

  const loadHistory = async () => {
    setLoading(true); setError(null)
    try {
      const params: Record<string, any> = { limit: 100 }
      if (supplierFilter) params.supplier_id = supplierFilter
      const r = await api.get('/api/v1/prices/history', { params })
      setRecords(r.data.items || [])
      setResult(null)
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setLoading(false) }
  }

  const runSearch = async () => {
    if (!q.trim()) return loadHistory()
    setLoading(true); setError(null)
    try {
      const r = await api.get('/api/v1/prices/search', { params: { q, limit: 50 } })
      setResult(r.data)
      setRecords(r.data.records || [])
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setLoading(false) }
  }

  useEffect(() => {
    api.get('/api/v1/suppliers').then((r) => setSuppliers(r.data.items || [])).catch(() => {})
    loadHistory()
  }, [])

  const filtered = useMemo(() => records.filter((r) => {
    if (supplierFilter && r.supplier_id !== supplierFilter) return false
    if (sourceFilter && (r.source_type || '').toUpperCase() !== sourceFilter) return false
    return true
  }), [records, supplierFilter, sourceFilter])

  const seriesFor = (r: PriceRecord) =>
    records
      .filter((x) => x.product_normalized === r.product_normalized)
      .slice()
      .sort((a, b) => String(a.created_at || a.verified_date || '').localeCompare(String(b.created_at || b.verified_date || '')))
      .map((x) => Number(x.price))

  const onImport = async () => {
    setImporting(true); setNotice(null)
    try {
      const r = await api.post('/api/v1/prices/history/import', {}, { params: supplierFilter ? { supplier_id: supplierFilter } : {} })
      setNotice(r.data.message || `${r.data.imported} quotes imported`)
      await loadHistory()
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setImporting(false) }
  }

  const onAdd = async (data: any) => {
    setError(null)
    try {
      await api.post('/api/v1/prices/history', {
        product_name: data.product_name,
        price: Number(data.price),
        supplier_id: data.supplier_id || null,
        currency: 'NAD',
        vat_inclusive: !!data.vat_inclusive,
        quantity: data.quantity ? Number(data.quantity) : null,
        unit: data.unit || null,
        source_type: data.source_type,
        source_reference: data.source_reference || null,
        confidence: data.confidence ? Number(data.confidence) : null,
      })
      reset()
      setShowAdd(false)
      setNotice('Price record added')
      await loadHistory()
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    }
  }

  const Stat = ({ label, value, icon: Icon, tone }: { label: string; value: string; icon: any; tone?: string }) => (
    <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-card">
      <div className="flex items-center justify-between">
        <span className="small">{label}</span>
        <Icon size={14} className={tone || 'text-slate-400'} />
      </div>
      <div className="metric mt-1">{value}</div>
    </div>
  )

  const nad = (n: number | null | undefined) => (n == null ? '—' : `NAD ${Number(n).toLocaleString('en-NA', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`)

  return (
    <div className="max-w-[1440px] mx-auto pb-10">
      <div className="px-4 md:px-6 pt-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="h1">Price Memory</h1>
          <p className="text-sm text-slate-500 mt-1">Historical price intelligence — advisory only. Always verify with the supplier before quoting.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={onImport} disabled={importing} className="inline-flex items-center gap-2 border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm font-semibold hover:border-slate-300 disabled:opacity-50">
            <Download size={15} /> {importing ? 'Importing…' : 'Import from Quotes'}
          </button>
          <button onClick={() => setShowAdd(true)} className="inline-flex items-center gap-2 bg-navy-700 text-white rounded-xl px-3 py-2 text-sm font-bold hover:bg-navy-800">
            <Plus size={15} /> Add Price
          </button>
        </div>
      </div>

      {/* Search */}
      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-card flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[220px]">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && runSearch()}
              placeholder="Search product — e.g. galvanised pipe 50mm"
              className="w-full border border-slate-200 rounded-xl pl-9 pr-3 py-2 text-sm focus:border-navy-700"
            />
          </div>
          <select value={supplierFilter} onChange={(e) => setSupplierFilter(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 text-sm bg-white">
            <option value="">All suppliers</option>
            {suppliers.map((s) => <option key={s.id} value={s.id}>{s.company_name}</option>)}
          </select>
          <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 text-sm bg-white">
            <option value="">All sources</option>
            {SOURCE_TYPES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button onClick={runSearch} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold hover:bg-navy-800">Search</button>
          {(q || supplierFilter || sourceFilter) && (
            <button onClick={() => { setQ(''); setSupplierFilter(''); setSourceFilter(''); loadHistory() }} className="border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold text-slate-600">Reset</button>
          )}
        </div>
      </div>

      {notice && (
        <div className="px-4 md:px-6 mt-3">
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl px-3 py-2 text-sm flex items-center justify-between">
            <span>{notice}</span>
            <button onClick={() => setNotice(null)}><X size={14} /></button>
          </div>
        </div>
      )}
      {error && (
        <div className="px-4 md:px-6 mt-3">
          <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl px-3 py-2 text-sm flex items-center gap-2">
            <AlertCircle size={14} /> {error}
          </div>
        </div>
      )}

      {/* Stats */}
      {result && (
        <div className="px-4 md:px-6 mt-4 grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="Best Price" value={nad(result.best_price)} icon={TrendingDown} tone="text-emerald-600" />
          <Stat label="Average" value={nad(result.average_price)} icon={Minus} tone="text-slate-400" />
          <Stat label="Median" value={nad(result.median_price)} icon={BarChart3} tone="text-blue-600" />
          <Stat label="Highest" value={nad(result.worst_price)} icon={TrendingUp} tone="text-red-600" />
        </div>
      )}

      {/* Results table */}
      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
            <h3 className="h3">{result ? `Results for "${result.query}"` : 'Price History'}</h3>
            <span className="text-[11px] font-bold tracking-widest text-slate-400">{filtered.length} RECORDS</span>
          </div>

          {loading ? (
            <div className="p-6 space-y-2">
              {[0, 1, 2, 3].map((i) => <div key={i} className="h-10 bg-slate-100 rounded-lg animate-pulse" />)}
            </div>
          ) : filtered.length === 0 ? (
            <div className="p-10 text-center">
              <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><BarChart3 size={20} className="text-slate-400" /></div>
              <div className="font-bold mt-3 text-sm">No price records</div>
              <p className="text-sm text-slate-500 mt-1">Import supplier quotes or add a manual price entry to build price memory.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-500">
                  <tr className="text-left">
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">PRODUCT</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest text-right">PRICE</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">TREND</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">SUPPLIER</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">SOURCE</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">CONFIDENCE</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">VERDICT</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5">
                        <div className="font-semibold">{r.product_original}</div>
                        <div className="text-xs text-slate-500">{r.quantity ? `${r.quantity} ` : ''}{r.unit || ''} {r.vat_status ? `• VAT ${r.vat_status}` : ''}</div>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono font-bold whitespace-nowrap">{nad(r.price)}</td>
                      <td className="px-4 py-2.5"><Sparkline values={seriesFor(r)} /></td>
                      <td className="px-4 py-2.5 text-slate-600">{r.supplier_name || supplierName(r.supplier_id) || '—'}</td>
                      <td className="px-4 py-2.5">
                        <span className="text-[11px] font-bold px-2 py-1 rounded-full border border-slate-200 bg-slate-50 text-slate-600">{r.source_type}</span>
                        {r.source_reference && <div className="text-[11px] text-slate-400 mt-0.5 truncate max-w-[140px]">{r.source_reference}</div>}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-2">
                          <div className="w-14 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                            <div className="h-full bg-navy-700" style={{ width: `${Math.round((r.confidence || 0) * 100)}%` }} />
                          </div>
                          <span className="text-xs font-semibold text-slate-500">{Math.round((r.confidence || 0) * 100)}%</span>
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <span title={r.verdict_reason || ''} className={`text-[11px] font-bold px-2 py-1 rounded-full border ${verdictStyle(r.verdict)}`}>
                          {r.verdict || '—'}
                        </span>
                        {r.age_days != null && <div className="text-[11px] text-slate-400 mt-0.5">{r.age_days}d old</div>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="px-4 py-2.5 border-t border-slate-100 bg-slate-50 flex flex-wrap gap-2 items-center">
            {VERDICTS.map((v) => (
              <span key={v} className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${verdictStyle(v)}`}>{v}</span>
            ))}
            <span className="text-[11px] text-slate-500 ml-auto">{result?.rule || 'Price memory is advisory — verify with supplier before quoting.'}</span>
          </div>
        </div>
      </div>

      {/* Add modal */}
      {showAdd && (
        <div className="fixed inset-0 z-40 bg-slate-900/40 grid place-items-center p-4" onClick={() => setShowAdd(false)}>
          <div className="bg-white rounded-2xl w-full max-w-lg shadow-lg slide-up" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
              <h3 className="h3">Add price entry</h3>
              <button onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-slate-700"><X size={18} /></button>
            </div>
            <form onSubmit={handleSubmit(onAdd)} className="p-5 grid gap-3">
              <div>
                <label className="small">Product name *</label>
                <input {...register('product_name', { required: true })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="Galvanised pipe 50mm" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="small">Price (NAD) *</label>
                  <input {...register('price', { required: true })} type="number" step="0.01" className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="small">Supplier</label>
                  <select {...register('supplier_id')} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm bg-white">
                    <option value="">— none —</option>
                    {suppliers.map((s) => <option key={s.id} value={s.id}>{s.company_name}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="small">Quantity</label>
                  <input {...register('quantity')} type="number" step="0.01" className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="small">Unit</label>
                  <input {...register('unit')} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="ea / m / kg" />
                </div>
                <div>
                  <label className="small">Source</label>
                  <select {...register('source_type')} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm bg-white">
                    {SOURCE_TYPES.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="small">Source reference</label>
                  <input {...register('source_reference')} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="Quote #, invoice #" />
                </div>
                <div>
                  <label className="small">Confidence (0–1)</label>
                  <input {...register('confidence')} type="number" step="0.05" min="0" max="1" className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" {...register('vat_inclusive')} className="rounded border-slate-300" /> Price is VAT inclusive
              </label>
              <div className="flex gap-2 justify-end pt-1">
                <button type="button" onClick={() => setShowAdd(false)} className="border border-slate-200 rounded-xl px-4 py-2 text-sm font-semibold">Cancel</button>
                <button disabled={isSubmitting} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">{isSubmitting ? 'Saving…' : 'Save price'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

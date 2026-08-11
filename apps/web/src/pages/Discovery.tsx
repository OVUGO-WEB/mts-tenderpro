import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../lib/api'
import { useForm } from 'react-hook-form'
import { Radar, RefreshCw, Globe, CheckCircle2, XCircle, Clock, Plus, X, Bell, BellRing, Download, AlertCircle, Eye } from 'lucide-react'

type Source = {
  id: string
  name: string
  kind: string
  base_url: string
  entity?: string | null
  last_fetch_at?: string | null
  last_status?: string | null
  last_error?: string | null
  last_items_found?: number
  is_active: boolean
}

type Discovered = {
  id: string
  source_id: string
  source_name?: string | null
  title: string
  url: string
  published_at?: string | null
  closing_at?: string | null
  reference?: string | null
  status: string
  match_score?: number | null
  imported_tender_id?: string | null
}

type WatchlistItem = {
  id: string
  name: string
  keywords: string[]
  exclude_keywords?: string[]
  notify_instant: boolean
  notify_digest: boolean
  is_active: boolean
}

const fmtDate = (v?: string | null) => (v ? new Date(v).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—')
const fmtDateTime = (v?: string | null) => (v ? new Date(v).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'Never')

function sourceStatusStyle(s?: string | null) {
  switch ((s || '').toUpperCase()) {
    case 'OK': return 'bg-emerald-50 border-emerald-200 text-emerald-700'
    case 'ERROR': return 'bg-red-50 border-red-200 text-red-700'
    case 'PARTIAL': return 'bg-amber-50 border-amber-200 text-amber-700'
    default: return 'bg-slate-50 border-slate-200 text-slate-500'
  }
}

function itemStatusStyle(s?: string) {
  switch ((s || '').toLowerCase()) {
    case 'imported': return 'bg-emerald-50 border-emerald-200 text-emerald-700'
    case 'dismissed': return 'bg-slate-50 border-slate-200 text-slate-500'
    default: return 'bg-blue-50 border-blue-200 text-blue-700'
  }
}

export default function Discovery() {
  const nav = useNavigate()
  const [sources, setSources] = useState<Source[]>([])
  const [items, setItems] = useState<Discovered[]>([])
  const [watchlists, setWatchlists] = useState<WatchlistItem[]>([])
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [unavailable, setUnavailable] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [sourceFilter, setSourceFilter] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [showWatchlist, setShowWatchlist] = useState(false)
  const [editing, setEditing] = useState<WatchlistItem | null>(null)

  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm<any>({
    defaultValues: { name: '', keywords: '', exclude_keywords: '', notify_instant: true, notify_digest: false },
  })

  const handleErr = (e: any) => {
    if (e?.response?.status === 404) { setUnavailable(true); return }
    setError(e?.response?.data?.detail || e?.message || 'Request failed')
  }

  const load = async () => {
    setLoading(true); setError(null)
    try {
      const [s, d, w] = await Promise.all([
        api.get('/api/v1/discovery/sources'),
        api.get('/api/v1/discovery/tenders'),
        api.get('/api/v1/discovery/watchlists'),
      ])
      setSources(s.data.items || s.data.sources || [])
      setItems(d.data.items || d.data.tenders || [])
      setWatchlists((w.data.items || w.data.watchlists || []).map((x: any) => ({
        ...x,
        keywords: Array.isArray(x.keywords) ? x.keywords : JSON.parse(x.keywords_json || '[]'),
        exclude_keywords: Array.isArray(x.exclude_keywords) ? x.exclude_keywords : JSON.parse(x.exclude_keywords_json || '[]'),
      })))
      setUnavailable(false)
    } catch (e: any) { handleErr(e) } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  const runAll = async () => {
    setRunning(true); setError(null); setNotice(null)
    try {
      const r = await api.post('/api/v1/discovery/run-all', {})
      setNotice(r.data.message || `Fetched ${r.data.items_found ?? 0} items — ${r.data.items_new ?? 0} new`)
      await load()
    } catch (e: any) { handleErr(e) } finally { setRunning(false) }
  }

  const runOne = async (id: string) => {
    setError(null)
    try {
      await api.post(`/api/v1/discovery/sources/${id}/fetch`, {})
      await load()
    } catch (e: any) { handleErr(e) }
  }

  const importTender = async (d: Discovered) => {
    setError(null)
    try {
      const r = await api.post(`/api/v1/discovery/tenders/${d.id}/import`, {})
      const tenderId = r.data.tender_id || r.data.id
      setNotice(`Imported "${d.title}"`)
      await load()
      if (tenderId) nav(`/tenders/${tenderId}`)
    } catch (e: any) { handleErr(e) }
  }

  const saveWatchlist = async (data: any) => {
    setError(null)
    const payload = {
      name: data.name,
      keywords: String(data.keywords || '').split(',').map((k: string) => k.trim()).filter(Boolean),
      exclude_keywords: String(data.exclude_keywords || '').split(',').map((k: string) => k.trim()).filter(Boolean),
      notify_instant: !!data.notify_instant,
      notify_digest: !!data.notify_digest,
    }
    try {
      if (editing) await api.put(`/api/v1/discovery/watchlists/${editing.id}`, payload)
      else await api.post('/api/v1/discovery/watchlists', payload)
      setShowWatchlist(false); setEditing(null); reset()
      await load()
    } catch (e: any) { handleErr(e) }
  }

  const toggleNotify = async (w: WatchlistItem, mode: 'instant' | 'digest') => {
    setError(null)
    try {
      await api.put(`/api/v1/discovery/watchlists/${w.id}`, {
        notify_instant: mode === 'instant' ? !w.notify_instant : w.notify_instant,
        notify_digest: mode === 'digest' ? !w.notify_digest : w.notify_digest,
      })
      await load()
    } catch (e: any) { handleErr(e) }
  }

  const openEdit = (w: WatchlistItem) => {
    setEditing(w)
    reset({
      name: w.name,
      keywords: (w.keywords || []).join(', '),
      exclude_keywords: (w.exclude_keywords || []).join(', '),
      notify_instant: w.notify_instant,
      notify_digest: w.notify_digest,
    })
    setShowWatchlist(true)
  }

  const deleteWatchlist = async (id: string) => {
    if (!confirm('Delete this watchlist?')) return
    setError(null)
    try {
      await api.delete(`/api/v1/discovery/watchlists/${id}`)
      await load()
    } catch (e: any) { handleErr(e) }
  }

  const toggleWatchlistActive = async (w: WatchlistItem) => {
    setError(null)
    try {
      await api.put(`/api/v1/discovery/watchlists/${w.id}`, {
        name: w.name,
        keywords: w.keywords || [],
        exclude_keywords: w.exclude_keywords || [],
        notify_instant: w.notify_instant,
        notify_digest: w.notify_digest,
        is_active: !w.is_active,
      })
      await load()
    } catch (e: any) { handleErr(e) }
  }

  const sourceName = (id: string) => sources.find((s) => s.id === id)?.name || '—'

  const filtered = useMemo(() => items.filter((d) => {
    if (sourceFilter && d.source_id !== sourceFilter) return false
    const pub = d.published_at ? new Date(d.published_at) : null
    if (from && (!pub || pub < new Date(from))) return false
    if (to && (!pub || pub > new Date(`${to}T23:59:59`))) return false
    return true
  }), [items, sourceFilter, from, to])

  const totalFound = sources.reduce((a, s) => a + (s.last_items_found || 0), 0)
  const newCount = items.filter((i) => i.status === 'new').length

  return (
    <div className="max-w-[1440px] mx-auto pb-10">
      <div className="px-4 md:px-6 pt-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="h1">Tender Discovery</h1>
          <p className="text-sm text-slate-500 mt-1">Namibian procurement portals — harvested listings stay traceable to their source URL.</p>
        </div>
        <div className="flex gap-2">
          <button data-new-watchlist onClick={() => { setEditing(null); reset({ name: '', keywords: '', exclude_keywords: '', notify_instant: true, notify_digest: false }); setShowWatchlist(true) }} className="inline-flex items-center gap-2 border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm font-semibold hover:border-slate-300">
            <Plus size={15} /> New watchlist
          </button>
          <button data-run-all onClick={runAll} disabled={running || unavailable} className="inline-flex items-center gap-2 bg-navy-700 text-white rounded-xl px-3 py-2 text-sm font-bold hover:bg-navy-800 disabled:opacity-50">
            <RefreshCw size={15} className={running ? 'animate-spin' : ''} /> {running ? 'Fetching…' : 'Run All'}
          </button>
        </div>
      </div>

      {unavailable && (
        <div className="px-4 md:px-6 mt-4">
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex gap-3">
            <AlertCircle size={18} className="text-amber-600 shrink-0 mt-0.5" />
            <div className="text-sm">
              <div className="font-bold text-amber-900">Discovery API not available</div>
              <div className="text-amber-800 mt-0.5">
                The discovery data model exists (<span className="font-mono text-xs">discovery_sources</span>, <span className="font-mono text-xs">discovered_tenders</span>, <span className="font-mono text-xs">watchlists</span>) but no
                <span className="font-mono text-xs"> /api/v1/discovery</span> router is mounted yet. This page will populate once the backend router is added.
              </div>
            </div>
          </div>
        </div>
      )}

      {notice && (
        <div className="px-4 md:px-6 mt-3">
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl px-3 py-2 text-sm flex items-center justify-between">
            <span>{notice}</span><button onClick={() => setNotice(null)}><X size={14} /></button>
          </div>
        </div>
      )}
      {error && (
        <div className="px-4 md:px-6 mt-3">
          <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl px-3 py-2 text-sm flex items-center gap-2"><AlertCircle size={14} /> {error}</div>
        </div>
      )}

      {/* KPIs */}
      <div className="px-4 md:px-6 mt-4 grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          ['Sources', `${sources.length}`, `${sources.filter((s) => s.is_active).length} active`, Globe],
          ['Items Found', `${totalFound}`, 'last fetch run', Radar],
          ['New Listings', `${newCount}`, 'awaiting review', Download],
          ['Watchlists', `${watchlists.length}`, `${watchlists.filter((w) => w.notify_instant).length} instant alerts`, Bell],
        ].map(([label, value, sub, Icon]: any) => (
          <div key={label} className="bg-white border border-slate-200 rounded-xl p-4 shadow-card">
            <div className="flex items-center justify-between"><span className="small">{label}</span><Icon size={14} className="text-slate-400" /></div>
            <div className="metric mt-1">{value}</div>
            <div className="text-xs text-slate-500 mt-1">{sub}</div>
          </div>
        ))}
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        {/* Sources */}
        <div className="space-y-3">
          <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
              <h3 className="h3">Sources</h3>
              <span className="text-[11px] font-bold tracking-widest text-slate-400">{sources.length}</span>
            </div>
            <div className="divide-y divide-slate-100 max-h-[380px] overflow-auto">
              {loading ? (
                <div className="p-4 space-y-2">{[0, 1, 2].map((i) => <div key={i} className="h-12 bg-slate-100 rounded-lg animate-pulse" />)}</div>
              ) : sources.length === 0 ? (
                <div className="p-6 text-center text-sm text-slate-500">No sources configured — add CPBN, NamWater and other portals.</div>
              ) : sources.map((s) => (
                <div key={s.id} className="p-3 hover:bg-slate-50">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-bold text-sm truncate">{s.name}</div>
                      <div className="text-xs text-slate-500 truncate">{s.entity || s.base_url}</div>
                    </div>
                    <span className={`text-[10px] font-bold px-2 py-1 rounded-full border shrink-0 ${sourceStatusStyle(s.last_status)}`}>
                      {s.last_status || 'NEVER RUN'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between mt-2">
                    <div className="text-[11px] text-slate-500 flex items-center gap-3">
                      <span className="inline-flex items-center gap-1"><Clock size={11} />{fmtDateTime(s.last_fetch_at)}</span>
                      <span className="inline-flex items-center gap-1">
                        {s.last_status === 'ERROR' ? <XCircle size={11} className="text-red-500" /> : <CheckCircle2 size={11} className="text-emerald-500" />}
                        {s.last_items_found ?? 0} items
                      </span>
                    </div>
                    <button onClick={() => runOne(s.id)} className="text-[11px] font-bold text-navy-700 hover:underline">Fetch</button>
                  </div>
                  {s.last_error && <div className="mt-1.5 text-[11px] text-red-600 bg-red-50 border border-red-100 rounded-lg px-2 py-1 truncate">{s.last_error}</div>}
                </div>
              ))}
            </div>
          </div>

          {/* Watchlists */}
          <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
              <h3 className="h3">Watchlists</h3>
              <button onClick={() => { setEditing(null); reset(); setShowWatchlist(true) }} className="text-[11px] font-bold text-navy-700 hover:underline">Add</button>
            </div>
            <div className="divide-y divide-slate-100">
              {watchlists.length === 0 ? (
                <div className="p-6 text-center text-sm text-slate-500">No watchlists — add keywords to auto-flag relevant tenders.</div>
              ) : watchlists.map((w) => (
                <div key={w.id} className={`p-3 rounded-xl border ${w.is_active ? 'border-slate-200 bg-white' : 'border-slate-100 bg-slate-50 opacity-60'}`}>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className={`w-2 h-2 rounded-full ${w.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                        <span className="font-bold text-sm">{w.name}</span>
                        {!w.is_active && <span className="text-[10px] font-bold text-slate-400 uppercase">Paused</span>}
                      </div>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {(w.keywords || []).slice(0, 6).map((k) => (
                          <span key={k} className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-navy-50 border border-blue-100 text-navy-700">{k}</span>
                        ))}
                        {(w.keywords || []).length > 6 && <span className="text-[10px] text-slate-400">+{w.keywords.length - 6}</span>}
                      </div>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button onClick={() => openEdit(w)} className="text-[11px] font-bold text-navy-700 hover:underline px-2 py-1">Edit</button>
                      <button onClick={() => toggleWatchlistActive(w)} className="text-[11px] font-bold text-amber-600 hover:underline px-2 py-1" title={w.is_active ? 'Pause' : 'Resume'}>
                        {w.is_active ? 'Pause' : 'Resume'}
                      </button>
                      <button onClick={() => deleteWatchlist(w.id)} className="text-[11px] font-bold text-red-600 hover:underline px-2 py-1">Delete</button>
                    </div>
                  </div>
                  <div className="flex gap-2 mt-2">
                    <button onClick={() => toggleNotify(w, 'instant')} className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-1 rounded-full border ${w.notify_instant ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>
                      <BellRing size={10} /> Instant
                    </button>
                    <button onClick={() => toggleNotify(w, 'digest')} className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-1 rounded-full border ${w.notify_digest ? 'bg-blue-50 border-blue-200 text-blue-700' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>
                      <Bell size={10} /> Daily digest
                    </button>
                    {(w as any).last_match_count > 0 && <span className="text-[10px] text-slate-500 ml-auto">{(w as any).last_match_count} matches</span>}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Discovered tenders */}
        <div className="lg:col-span-2">
          <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex flex-wrap items-center gap-2 justify-between">
              <h3 className="h3">Discovered Tenders</h3>
              <div className="flex flex-wrap gap-2">
                <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)} className="border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs bg-white">
                  <option value="">All sources</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
                <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs" />
                <input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs" />
                {(sourceFilter || from || to) && (
                  <button onClick={() => { setSourceFilter(''); setFrom(''); setTo('') }} className="text-xs font-semibold text-slate-600 border border-slate-200 rounded-xl px-2.5 py-1.5">Clear</button>
                )}
              </div>
            </div>

            {loading ? (
              <div className="p-4 space-y-2">{[0, 1, 2, 3].map((i) => <div key={i} className="h-14 bg-slate-100 rounded-lg animate-pulse" />)}</div>
            ) : filtered.length === 0 ? (
              <div className="p-10 text-center">
                <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><Radar size={20} className="text-slate-400" /></div>
                <div className="font-bold mt-3 text-sm">No discovered tenders</div>
                <p className="text-sm text-slate-500 mt-1">Run a fetch across your configured sources to harvest new listings.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr className="text-left">
                      <th className="px-4 py-2 font-bold text-[11px] tracking-widest">TITLE</th>
                      <th className="px-4 py-2 font-bold text-[11px] tracking-widest">SOURCE</th>
                      <th className="px-4 py-2 font-bold text-[11px] tracking-widest">PUBLISHED</th>
                      <th className="px-4 py-2 font-bold text-[11px] tracking-widest">CLOSING</th>
                      <th className="px-4 py-2 font-bold text-[11px] tracking-widest">STATUS</th>
                      <th className="px-4 py-2 font-bold text-[11px] tracking-widest text-right">ACTION</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filtered.map((d) => (
                      <tr key={d.id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 max-w-[360px]">
                          <div className="font-semibold truncate">{d.title}</div>
                          <div className="text-[11px] text-slate-500">
                            {d.reference ? `Ref ${d.reference} • ` : ''}
                            {d.match_score != null && <span className="font-semibold text-navy-700">match {Math.round(Number(d.match_score) * 100)}%</span>}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 text-slate-600">{d.source_name || sourceName(d.source_id)}</td>
                        <td className="px-4 py-2.5 text-slate-600 whitespace-nowrap">{fmtDate(d.published_at)}</td>
                        <td className="px-4 py-2.5 text-slate-600 whitespace-nowrap">{fmtDate(d.closing_at)}</td>
                        <td className="px-4 py-2.5">
                          <span className={`text-[10px] font-bold px-2 py-1 rounded-full border ${itemStatusStyle(d.status)}`}>{(d.status || 'new').toUpperCase()}</span>
                        </td>
                        <td className="px-4 py-2.5">
                          <div className="flex gap-1.5 justify-end">
                            <a href={d.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-semibold hover:border-slate-300">
                              <Eye size={11} /> View
                            </a>
                            {d.status === 'imported' && d.imported_tender_id ? (
                              <button onClick={() => nav(`/tenders/${d.imported_tender_id}`)} className="border border-emerald-200 bg-emerald-50 text-emerald-700 rounded-lg px-2 py-1 text-[11px] font-bold">Open</button>
                            ) : (
                              <button onClick={() => importTender(d)} className="bg-navy-700 text-white rounded-lg px-2.5 py-1 text-[11px] font-bold hover:bg-navy-800">Import</button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Watchlist modal */}
      {showWatchlist && (
        <div className="fixed inset-0 z-40 bg-slate-900/40 grid place-items-center p-4" onClick={() => { setShowWatchlist(false); setEditing(null) }}>
          <div className="bg-white rounded-2xl w-full max-w-lg shadow-lg slide-up" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
              <h3 className="h3">{editing ? 'Edit watchlist' : 'New watchlist'}</h3>
              <button onClick={() => { setShowWatchlist(false); setEditing(null) }} className="text-slate-400 hover:text-slate-700"><X size={18} /></button>
            </div>
            <form onSubmit={handleSubmit(saveWatchlist)} className="p-5 grid gap-3">
              <div>
                <label className="small">Name *</label>
                <input {...register('name', { required: true })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="Civil works — Khomas" />
              </div>
              <div>
                <label className="small">Keywords (comma separated) *</label>
                <textarea {...register('keywords', { required: true })} rows={2} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="construction, road, water pipeline" />
              </div>
              <div>
                <label className="small">Exclude keywords</label>
                <textarea {...register('exclude_keywords')} rows={2} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="consultancy, catering" />
              </div>
              <div className="border border-slate-200 rounded-xl p-3">
                <div className="small">Notification preferences</div>
                <label className="flex items-center gap-2 text-sm mt-2"><input type="checkbox" {...register('notify_instant')} className="rounded border-slate-300" /> Instant alert on match</label>
                <label className="flex items-center gap-2 text-sm mt-1.5"><input type="checkbox" {...register('notify_digest')} className="rounded border-slate-300" /> Daily digest summary</label>
              </div>
              <div className="flex gap-2 justify-end pt-1">
                <button type="button" onClick={() => { setShowWatchlist(false); setEditing(null) }} className="border border-slate-200 rounded-xl px-4 py-2 text-sm font-semibold">Cancel</button>
                <button disabled={isSubmitting} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">{isSubmitting ? 'Saving…' : 'Save watchlist'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

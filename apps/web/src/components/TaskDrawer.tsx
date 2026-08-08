import { useEffect, useMemo, useRef, useState } from 'react'
import { X, Send, Phone, Upload, Check, Loader2, ListChecks, FileWarning, ShieldAlert, Coins, RefreshCw } from 'lucide-react'
import api from '../lib/api'
import { priorityStyle, telLink, type OpenItem, type Priority } from '../lib/autopilot'

export interface TaskDrawerProps {
  open: boolean
  onClose: () => void
  tenderId: string
  items: OpenItem[]
  loading?: boolean
  /** Called when the drawer wants fresh pipeline data. */
  onRefresh?: () => void | Promise<void>
  /** Poll interval in ms while the drawer is open. 0 disables. */
  refreshInterval?: number
  onSendRfq?: (item: OpenItem) => void
  onUploadDoc?: (item: OpenItem) => void
}

const KIND_ICON: Record<OpenItem['kind'], any> = {
  BOQ_UNKNOWN: Coins,
  BOQ_PROVISIONAL: Coins,
  COMPLIANCE: ShieldAlert,
  CONFLICT: FileWarning,
  DOCUMENT: FileWarning,
}

const KIND_LABEL: Record<OpenItem['kind'], string> = {
  BOQ_UNKNOWN: 'Unpriced item',
  BOQ_PROVISIONAL: 'Provisional price',
  COMPLIANCE: 'Compliance',
  CONFLICT: 'Conflict',
  DOCUMENT: 'Document',
}

type Filter = 'ALL' | Priority

export default function TaskDrawer({
  open, onClose, tenderId, items, loading, onRefresh, refreshInterval = 20000, onSendRfq, onUploadDoc,
}: TaskDrawerProps) {
  const [filter, setFilter] = useState<Filter>('ALL')
  const [handled, setHandled] = useState<Record<string, boolean>>({})
  const [busy, setBusy] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const fileRef = useRef<HTMLInputElement | null>(null)
  const pendingUpload = useRef<OpenItem | null>(null)

  useEffect(() => {
    if (!open || !onRefresh || !refreshInterval) return
    const iv = setInterval(() => { void onRefresh() }, refreshInterval)
    return () => clearInterval(iv)
  }, [open, onRefresh, refreshInterval])

  const counts = useMemo(() => ({
    HIGH: items.filter(i => i.priority === 'HIGH').length,
    MEDIUM: items.filter(i => i.priority === 'MEDIUM').length,
    LOW: items.filter(i => i.priority === 'LOW').length,
  }), [items])

  const visible = useMemo(
    () => items.filter(i => (filter === 'ALL' || i.priority === filter) && !handled[i.id]),
    [items, filter, handled]
  )

  if (!open) return null

  const refresh = async () => {
    if (!onRefresh) return
    setRefreshing(true)
    try { await onRefresh() } finally { setRefreshing(false) }
  }

  const logCall = async (item: OpenItem) => {
    setBusy(item.id)
    const who = item.suggestedSupplier?.company_name || 'supplier'
    try {
      await api.post('/api/v1/audit/manual', {
        action: 'SUPPLIER_CALL_LOGGED',
        entity_type: 'tenders',
        entity_id: tenderId,
        new_value: `Called ${who} regarding: ${item.title}`,
      })
    } catch { /* endpoint optional — the tel: link still works */ }
    setHandled(h => ({ ...h, [item.id]: true }))
    setBusy(null)
  }

  const markHandled = (item: OpenItem) => setHandled(h => ({ ...h, [item.id]: true }))

  const chooseFile = (item: OpenItem) => {
    if (onUploadDoc) { onUploadDoc(item); return }
    pendingUpload.current = item
    fileRef.current?.click()
  }

  const doUpload = async (file: File) => {
    const item = pendingUpload.current
    if (!item) return
    setBusy(item.id)
    try {
      const fd = new FormData()
      fd.append('file', file)
      await api.post(`/api/v1/tenders/${tenderId}/documents`, fd, { headers: { 'Content-Type': 'multipart/form-data' } })
      setHandled(h => ({ ...h, [item.id]: true }))
      await refresh()
    } catch { /* surfaced by the report on refresh */ }
    setBusy(null)
    pendingUpload.current = null
  }

  const FilterBtn = ({ k, label, n }: { k: Filter; label: string; n?: number }) => (
    <button onClick={() => setFilter(k)}
      className={`px-2.5 py-1 rounded-full text-[11px] font-bold whitespace-nowrap border transition-colors ${filter === k ? 'bg-navy-700 text-white border-navy-700' : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
      {label}{n != null ? ` ${n}` : ''}
    </button>
  )

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px] fade-in" onClick={onClose} />
      <aside className="relative w-full sm:w-[420px] bg-white border-l border-slate-200 shadow-xl flex flex-col slide-up">
        <input ref={fileRef} type="file" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) void doUpload(f); e.target.value = '' }} />

        <div className="px-4 py-4 border-b border-slate-100 flex items-start justify-between gap-3">
          <div>
            <div className="small">AUTO-PILOT</div>
            <h3 className="h2 mt-0.5 flex items-center gap-2"><ListChecks size={18} className="text-navy-700" /> Tasks</h3>
            <p className="text-xs text-slate-500 mt-1">Everything blocking a clean submission.</p>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {onRefresh && (
              <button onClick={refresh} title="Refresh" className="w-8 h-8 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50">
                <RefreshCw size={14} className={refreshing || loading ? 'animate-spin text-navy-700' : 'text-slate-500'} />
              </button>
            )}
            <button onClick={onClose} className="w-8 h-8 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50"><X size={15} /></button>
          </div>
        </div>

        <div className="px-4 py-3 flex gap-1.5 overflow-auto border-b border-slate-100">
          <FilterBtn k="ALL" label="All" n={items.length} />
          <FilterBtn k="HIGH" label="High" n={counts.HIGH} />
          <FilterBtn k="MEDIUM" label="Medium" n={counts.MEDIUM} />
          <FilterBtn k="LOW" label="Low" n={counts.LOW} />
        </div>

        <div className="flex-1 overflow-auto p-3 space-y-2.5">
          {loading && items.length === 0 && (
            <div className="space-y-2">
              {[0, 1, 2].map(i => <div key={i} className="h-24 rounded-xl bg-slate-100 animate-pulse" />)}
            </div>
          )}

          {!loading && visible.length === 0 && (
            <div className="border border-dashed border-slate-200 rounded-2xl p-8 text-center">
              <div className="w-11 h-11 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-600 grid place-items-center mx-auto"><Check size={20} strokeWidth={3} /></div>
              <div className="font-bold text-sm mt-3">Nothing outstanding</div>
              <p className="text-xs text-slate-500 mt-1">Every extracted field is verified and all compliance documents are in place.</p>
            </div>
          )}

          {visible.map(item => {
            const Icon = KIND_ICON[item.kind]
            const tel = telLink(item.suggestedSupplier?.phone)
            const isBusy = busy === item.id
            return (
              <div key={item.id} className="border border-slate-200 rounded-xl p-3 hover:shadow-card transition-shadow">
                <div className="flex items-start gap-2.5">
                  <div className={`w-7 h-7 rounded-lg grid place-items-center shrink-0 border ${priorityStyle(item.priority)}`}>
                    <Icon size={14} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full border ${priorityStyle(item.priority)}`}>{item.priority}</span>
                      <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wide">{KIND_LABEL[item.kind]}</span>
                    </div>
                    <div className="font-bold text-[13px] leading-snug mt-1 break-words">{item.title}</div>
                    <div className="text-xs text-slate-500 mt-0.5 leading-snug">{item.detail}</div>
                    {item.suggestedSupplier && (
                      <div className="text-[11px] text-slate-400 mt-1">
                        Suggested: <span className="font-semibold text-slate-600">{item.suggestedSupplier.company_name}</span>
                        {item.suggestedSupplier.phone ? ` · ${item.suggestedSupplier.phone}` : ''}
                      </div>
                    )}
                  </div>
                </div>

                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {(item.kind === 'BOQ_UNKNOWN' || item.kind === 'BOQ_PROVISIONAL') && onSendRfq && (
                    <button onClick={() => onSendRfq(item)} className="inline-flex items-center gap-1 bg-navy-700 text-white rounded-lg px-2.5 py-1.5 text-[11px] font-bold">
                      <Send size={12} /> Send RFQ
                    </button>
                  )}
                  {tel && (
                    <a href={tel} onClick={() => void logCall(item)} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold hover:bg-slate-50">
                      {isBusy ? <Loader2 size={12} className="animate-spin" /> : <Phone size={12} />} Log Call
                    </a>
                  )}
                  {(item.kind === 'COMPLIANCE' || item.kind === 'DOCUMENT') && (
                    <button onClick={() => chooseFile(item)} disabled={isBusy} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold hover:bg-slate-50 disabled:opacity-40">
                      {isBusy ? <Loader2 size={12} className="animate-spin" /> : <Upload size={12} />} Upload Doc
                    </button>
                  )}
                  <button onClick={() => markHandled(item)} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-bold text-slate-500 hover:bg-slate-50">
                    <Check size={12} /> Handled
                  </button>
                </div>
              </div>
            )
          })}
        </div>

        <div className="px-4 py-3 border-t border-slate-100 text-[11px] text-slate-500 flex items-center justify-between gap-2">
          <span>{visible.length} open · {Object.keys(handled).length} cleared this session</span>
          {onRefresh && refreshInterval > 0 && <span className="text-slate-400">Auto-refresh {Math.round(refreshInterval / 1000)}s</span>}
        </div>
      </aside>
    </div>
  )
}

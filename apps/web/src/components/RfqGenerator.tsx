import { useEffect, useMemo, useState } from 'react'
import { X, Mail, MessageCircle, Paperclip, Send, Loader2, Check, AlertTriangle, Copy } from 'lucide-react'
import api from '../lib/api'
import { categoriesOf, waLink, type BoqLine, type SupplierRef } from '../lib/autopilot'

export interface RfqGeneratorProps {
  open: boolean
  onClose: () => void
  tender: any
  boqItems: BoqLine[]
  selectedItemIds?: string[]
  suppliers: SupplierRef[]
  preferredSupplierId?: string | null
  onSent?: () => void
}

type Channel = 'email' | 'whatsapp'

function defaultDeadline(): string {
  const d = new Date()
  d.setDate(d.getDate() + 3)
  return d.toISOString().slice(0, 10)
}

export default function RfqGenerator({ open, onClose, tender, boqItems, selectedItemIds, suppliers, preferredSupplierId, onSent }: RfqGeneratorProps) {
  const [supplierId, setSupplierId] = useState<string>('')
  const [itemIds, setItemIds] = useState<string[]>([])
  const [deadline, setDeadline] = useState<string>(defaultDeadline())
  const [channel, setChannel] = useState<Channel>('email')
  const [notes, setNotes] = useState('')
  const [sending, setSending] = useState(false)
  const [result, setResult] = useState<{ rfq_number: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!open) return
    setResult(null)
    setError(null)
    setDeadline(defaultDeadline())
    setItemIds(selectedItemIds?.length ? selectedItemIds : boqItems.slice(0, 10).map(b => b.id))
    setSupplierId(preferredSupplierId || suppliers[0]?.id || '')
  }, [open, preferredSupplierId, selectedItemIds, boqItems, suppliers])

  const supplier = useMemo(() => suppliers.find(s => s.id === supplierId) || null, [suppliers, supplierId])
  const chosen = useMemo(() => boqItems.filter(b => itemIds.includes(b.id)), [boqItems, itemIds])

  const ranked = useMemo(
    () => [...suppliers].sort((a, b) => (b.reliability_score ?? 0) - (a.reliability_score ?? 0)).slice(0, 5),
    [suppliers]
  )

  const snippet = useMemo(
    () => chosen.map((b, i) => `${b.item_number || i + 1}. ${b.description}${b.specification ? ` (${b.specification})` : ''} — qty ${b.quantity ?? '?'} ${b.unit || ''}`.trim()).join('\n'),
    [chosen]
  )

  const whatsappBody = useMemo(() => {
    const who = supplier?.contact_person || supplier?.company_name || 'there'
    return [
      `Hello ${who},`,
      ``,
      `Please quote for ${chosen.length} item${chosen.length === 1 ? '' : 's'} on tender ${tender?.tender_number || ''} (${tender?.title || ''}), closing ${tender?.closing_date || 'TBC'}.`,
      ``,
      snippet,
      ``,
      `Please include: unit price excl. VAT, VAT, delivery to ${tender?.location || 'Windhoek'}, lead time and validity.`,
      `Quote needed by ${deadline}.`,
      notes ? `\n${notes}` : '',
      ``,
      `Thank you — MTS Investment CC`,
    ].filter(x => x !== undefined).join('\n')
  }, [supplier, chosen, tender, snippet, deadline, notes])

  const emailBody = useMemo(() => {
    return [
      `To: ${supplier?.email || '—'}`,
      `Subject: RFQ — ${tender?.tender_number || 'Tender'} — ${tender?.title || ''}`,
      ``,
      `Dear ${supplier?.contact_person || supplier?.company_name || 'Sir/Madam'},`,
      ``,
      `We are preparing a bid for ${tender?.procuring_entity || 'a Namibian procuring entity'} under tender ${tender?.tender_number || ''}${tender?.closing_date ? `, closing ${tender.closing_date}` : ''}. Kindly provide a formal quotation for the items below.`,
      ``,
      `BILL OF QUANTITIES EXTRACT`,
      `-------------------------`,
      snippet || '(no items selected)',
      ``,
      `Please confirm for each line:`,
      `  • Unit price excluding VAT (NAD)`,
      `  • VAT at 15%`,
      `  • Delivery cost to ${tender?.location || 'Windhoek'}`,
      `  • Lead time in working days`,
      `  • Quote validity period`,
      ``,
      `Quotation required by ${deadline}.`,
      notes ? `\nAdditional notes:\n${notes}` : '',
      ``,
      `Regards,`,
      `MTS Investment CC — Procurement`,
    ].join('\n')
  }, [supplier, tender, snippet, deadline, notes])

  const preview = channel === 'email' ? emailBody : whatsappBody

  if (!open) return null

  const toggleItem = (id: string) =>
    setItemIds(prev => (prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]))

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(preview)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch { /* clipboard unavailable */ }
  }

  const send = async () => {
    if (!supplierId) { setError('Select a supplier first.'); return }
    setSending(true); setError(null)
    try {
      const created = await api.post('/api/v1/rfqs', {
        supplier_id: supplierId,
        tender_id: tender?.id,
        boq_item_ids: itemIds,
        quote_deadline: deadline || null,
        notes: notes || null,
      })
      await api.post(`/api/v1/rfqs/${created.data.id}/send`)
      setResult({ rfq_number: created.data.rfq_number })
      onSent?.()
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || 'Failed to create RFQ')
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center p-0 md:p-6">
      <div className="absolute inset-0 bg-slate-900/30 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full md:max-w-4xl max-h-[92vh] bg-white md:rounded-2xl rounded-t-2xl border border-slate-200 shadow-xl flex flex-col slide-up">
        <div className="px-5 py-4 border-b border-slate-100 flex items-start justify-between gap-4">
          <div>
            <div className="small">REQUEST FOR QUOTATION</div>
            <h2 className="h2 mt-0.5">Generate RFQ</h2>
            <p className="text-xs text-slate-500 mt-1">Nothing is auto-sent. Review the draft, then log it and copy to your channel.</p>
          </div>
          <button onClick={onClose} className="w-8 h-8 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50 shrink-0"><X size={15} /></button>
        </div>

        <div className="flex-1 overflow-auto">
          {result ? (
            <div className="p-8 text-center">
              <div className="w-14 h-14 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-600 grid place-items-center mx-auto"><Check size={26} strokeWidth={3} /></div>
              <div className="h2 mt-4">{result.rfq_number} logged</div>
              <p className="text-sm text-slate-500 mt-1 max-w-md mx-auto">The RFQ is recorded against this tender and the activity log. Copy the draft below and send it from your own email or WhatsApp.</p>
              <div className="mt-4 flex flex-wrap gap-2 justify-center">
                <button onClick={copy} className="inline-flex items-center gap-1.5 border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-slate-50">
                  <Copy size={14} /> {copied ? 'Copied' : 'Copy draft'}
                </button>
                {supplier?.email && (
                  <a href={`mailto:${supplier.email}?subject=${encodeURIComponent(`RFQ — ${tender?.tender_number || ''}`)}&body=${encodeURIComponent(whatsappBody)}`} className="inline-flex items-center gap-1.5 border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-slate-50">
                    <Mail size={14} /> Open email
                  </a>
                )}
                {supplier && waLink(supplier) && (
                  <a href={`${waLink(supplier)}?text=${encodeURIComponent(whatsappBody)}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-slate-50">
                    <MessageCircle size={14} /> Open WhatsApp
                  </a>
                )}
                <button onClick={onClose} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold">Done</button>
              </div>
            </div>
          ) : (
            <div className="grid md:grid-cols-2 gap-0 md:divide-x divide-slate-100">
              {/* Left: configuration */}
              <div className="p-5 space-y-5">
                <div>
                  <label className="small block">SUPPLIER</label>
                  <select value={supplierId} onChange={e => setSupplierId(e.target.value)} className="mt-1.5 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm">
                    <option value="">Select supplier…</option>
                    {suppliers.map(s => <option key={s.id} value={s.id}>{s.company_name}{s.location ? ` — ${s.location}` : ''}</option>)}
                  </select>
                  {supplier && (
                    <div className="mt-2 text-xs text-slate-500 leading-relaxed">
                      {supplier.contact_person && <span className="font-semibold text-slate-700">{supplier.contact_person} · </span>}
                      {supplier.email || 'no email'} · {supplier.phone || 'no phone'}
                      <div className="mt-0.5">{categoriesOf(supplier).join(' · ')}{supplier.reliability_score != null ? ` · reliability ${supplier.reliability_score}/100` : ''}</div>
                    </div>
                  )}
                </div>

                {ranked.length > 1 && (
                  <div>
                    <div className="small">TOP SUPPLIERS</div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {ranked.map(s => (
                        <button key={s.id} onClick={() => setSupplierId(s.id)}
                          className={`px-2.5 py-1 rounded-full text-[11px] font-bold border transition-colors ${supplierId === s.id ? 'bg-navy-700 text-white border-navy-700' : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
                          {s.company_name}{s.reliability_score != null ? ` · ${s.reliability_score}` : ''}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="small block">QUOTE DEADLINE</label>
                    <input type="date" value={deadline} onChange={e => setDeadline(e.target.value)} className="mt-1.5 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" />
                  </div>
                  <div>
                    <label className="small block">CHANNEL</label>
                    <div className="mt-1.5 flex gap-1 bg-slate-100 rounded-xl p-1">
                      <button onClick={() => setChannel('email')} className={`flex-1 inline-flex items-center justify-center gap-1 rounded-lg py-1.5 text-xs font-bold ${channel === 'email' ? 'bg-white shadow-sm text-navy-700' : 'text-slate-500'}`}><Mail size={13} /> Email</button>
                      <button onClick={() => setChannel('whatsapp')} className={`flex-1 inline-flex items-center justify-center gap-1 rounded-lg py-1.5 text-xs font-bold ${channel === 'whatsapp' ? 'bg-white shadow-sm text-navy-700' : 'text-slate-500'}`}><MessageCircle size={13} /> WhatsApp</button>
                    </div>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between">
                    <label className="small">BOQ ITEMS ({itemIds.length}/{boqItems.length})</label>
                    <div className="flex gap-2">
                      <button onClick={() => setItemIds(boqItems.map(b => b.id))} className="text-[11px] font-bold text-navy-700 hover:underline">All</button>
                      <button onClick={() => setItemIds([])} className="text-[11px] font-bold text-slate-400 hover:underline">None</button>
                    </div>
                  </div>
                  <div className="mt-1.5 border border-slate-200 rounded-xl max-h-52 overflow-auto divide-y divide-slate-100">
                    {boqItems.length === 0 && <div className="p-4 text-xs text-slate-400 text-center">No BOQ lines captured yet.</div>}
                    {boqItems.map(b => (
                      <label key={b.id} className="flex items-start gap-2.5 px-3 py-2 hover:bg-slate-50 cursor-pointer">
                        <input type="checkbox" checked={itemIds.includes(b.id)} onChange={() => toggleItem(b.id)} className="mt-1 accent-[#0d2a54]" />
                        <span className="min-w-0 flex-1">
                          <span className="block text-[13px] font-medium text-slate-800 truncate">{b.item_number ? `${b.item_number} · ` : ''}{b.description}</span>
                          <span className="block text-[11px] text-slate-400">{b.quantity ?? '—'} {b.unit || ''}{b.band === 'UNKNOWN' ? ' · unpriced' : ''}</span>
                        </span>
                      </label>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="small block">NOTES (OPTIONAL)</label>
                  <textarea value={notes} onChange={e => setNotes(e.target.value)} rows={2} placeholder="e.g. Delivery to site required before 30 September."
                    className="mt-1.5 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm resize-none" />
                </div>
              </div>

              {/* Right: preview */}
              <div className="p-5 bg-slate-50/60">
                <div className="flex items-center justify-between">
                  <div className="small">{channel === 'email' ? 'EMAIL PREVIEW' : 'WHATSAPP PREVIEW'}</div>
                  <button onClick={copy} className="inline-flex items-center gap-1 text-[11px] font-bold text-navy-700 hover:underline"><Copy size={12} /> {copied ? 'Copied' : 'Copy'}</button>
                </div>
                <pre className="mt-2 bg-white border border-slate-200 rounded-xl p-3 text-[12px] leading-relaxed text-slate-700 whitespace-pre-wrap font-sans max-h-[420px] overflow-auto">{preview}</pre>
                <div className="mt-3 inline-flex items-center gap-1.5 text-[11px] text-slate-500 bg-white border border-slate-200 rounded-xl px-2.5 py-1.5">
                  <Paperclip size={12} /> BOQ extract attached — {chosen.length} line{chosen.length === 1 ? '' : 's'}
                </div>
              </div>
            </div>
          )}
        </div>

        {!result && (
          <div className="px-5 py-3 border-t border-slate-100 flex items-center justify-between gap-3">
            <div className="text-[11px] text-slate-500 min-w-0">
              {error
                ? <span className="inline-flex items-center gap-1 text-red-600 font-semibold"><AlertTriangle size={12} /> {error}</span>
                : 'Sending logs the RFQ and records the activity — the message is not transmitted automatically.'}
            </div>
            <div className="flex gap-2 shrink-0">
              <button onClick={onClose} className="border border-slate-200 bg-white rounded-xl px-4 py-2 text-sm font-semibold hover:bg-slate-50">Cancel</button>
              <button onClick={send} disabled={sending || !supplierId || itemIds.length === 0}
                className="inline-flex items-center gap-1.5 bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-40">
                {sending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />} {sending ? 'Logging…' : 'Send RFQ'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

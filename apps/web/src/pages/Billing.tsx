import { useEffect, useMemo, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'
import { CreditCard, Building2, Copy, Check, Upload, Download, X, AlertCircle, ShieldCheck, Receipt, Clock, CircleDollarSign } from 'lucide-react'

type Subscription = {
  id: string
  status: string
  activated_at: string | null
  next_billing_at: string | null
  grace_days: number
  special_approval: boolean
}

type Plan = {
  name: string | null
  monthly_fee_cents: number
  vat_rate_bps: number
  onboarding_fee_cents?: number
  currency?: string
  storage_quota_gb?: number
  training_sessions?: number
  activation_sla_days?: number
  vat_rate_percent?: number
}

type Invoice = {
  id: string
  invoice_no: string
  kind: string
  amount_cents: number
  vat_cents: number
  total_cents: number
  status: string
  due_at: string
  paid_at: string | null
  unique_reference: string | null
}

type BankDetails = {
  display_name: string
  bank_name: string
  account_name: string
  account_number: string
  branch_code: string | null
  swift_bic: string | null
  instructions: string | null
}

const nad = (cents: number) => `NAD ${(cents / 100).toLocaleString('en-NA', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const fmtDate = (v?: string | null) => (v ? new Date(v).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—')

function subStyle(s?: string) {
  switch ((s || '').toLowerCase()) {
    case 'active': return { chip: 'bg-emerald-50 border-emerald-200 text-emerald-700', label: 'ACTIVE' }
    case 'pending_onboarding': return { chip: 'bg-amber-50 border-amber-200 text-amber-700', label: 'PENDING' }
    case 'past_due': return { chip: 'bg-orange-50 border-orange-200 text-orange-700', label: 'PAST DUE' }
    case 'suspended': return { chip: 'bg-red-50 border-red-200 text-red-700', label: 'SUSPENDED' }
    case 'canceled': return { chip: 'bg-slate-100 border-slate-200 text-slate-600', label: 'CANCELED' }
    default: return { chip: 'bg-slate-50 border-slate-200 text-slate-500', label: (s || 'UNKNOWN').toUpperCase() }
  }
}

function invStyle(s?: string) {
  switch ((s || '').toLowerCase()) {
    case 'paid': return 'bg-emerald-50 border-emerald-200 text-emerald-700'
    case 'issued': return 'bg-blue-50 border-blue-200 text-blue-700'
    case 'overdue': return 'bg-red-50 border-red-200 text-red-700'
    case 'void': return 'bg-slate-100 border-slate-200 text-slate-500'
    default: return 'bg-slate-50 border-slate-200 text-slate-500'
  }
}

export default function Billing() {
  const [subscription, setSubscription] = useState<Subscription | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [bank, setBank] = useState<BankDetails | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [payInvoice, setPayInvoice] = useState<Invoice | null>(null)
  const [copied, setCopied] = useState<string | null>(null)

  const { register, handleSubmit, reset, formState: { isSubmitting } } = useForm<any>({
    defaultValues: { reference: '', source_note: '' },
  })

  const load = async () => {
    setLoading(true); setError(null)
    try {
      const [s, p, i, b] = await Promise.all([
        api.get('/api/v1/subscription').catch(() => ({ data: { subscription: null } })),
        api.get('/api/v1/plans/default').catch(() => ({ data: { plan: null } })),
        api.get('/api/v1/invoices').catch(() => ({ data: { invoices: [] } })),
        api.get('/api/v1/bank-details/active').catch(() => ({ data: { bank_details: null } })),
      ])
      setSubscription(s.data.subscription || null)
      setPlan(s.data.plan?.name ? { ...p.data.plan, ...s.data.plan } : p.data.plan || null)
      setInvoices(i.data.invoices || [])
      setBank(b.data.bank_details || null)
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  const copy = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(label)
      setTimeout(() => setCopied(null), 1600)
    } catch { /* clipboard unavailable */ }
  }

  const submitPayment = async (data: any) => {
    if (!payInvoice) return
    setError(null)
    try {
      const r = await api.post(`/api/v1/invoices/${payInvoice.id}/payments`, {
        reference: data.reference || payInvoice.unique_reference,
        source_note: data.source_note || null,
      })
      setNotice(r.data.message || 'Proof of payment submitted — awaiting confirmation')
      setPayInvoice(null); reset()
      await load()
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    }
  }

  const downloadReceipt = (inv: Invoice) => {
    const lines = [
      'MTS TENDERPRO AI — PAYMENT RECEIPT',
      '===================================',
      `Invoice number : ${inv.invoice_no}`,
      `Type           : ${inv.kind}`,
      `Status         : ${inv.status.toUpperCase()}`,
      `Reference      : ${inv.unique_reference || '—'}`,
      '',
      `Amount (excl.) : ${nad(inv.amount_cents)}`,
      `VAT            : ${nad(inv.vat_cents)}`,
      `Total          : ${nad(inv.total_cents)}`,
      '',
      `Due date       : ${fmtDate(inv.due_at)}`,
      `Paid date      : ${fmtDate(inv.paid_at)}`,
      '',
      `Generated      : ${new Date().toLocaleString('en-GB', { timeZone: 'Africa/Windhoek' })} (Africa/Windhoek)`,
    ]
    const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `receipt-${inv.invoice_no}.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  const pending = useMemo(() => invoices.filter((i) => i.status !== 'paid' && i.status !== 'void'), [invoices])
  const paid = useMemo(() => invoices.filter((i) => i.status === 'paid'), [invoices])
  const outstanding = pending.reduce((a, i) => a + i.total_cents, 0)
  const st = subStyle(subscription?.status)

  const Row = ({ label, value, copyable }: { label: string; value: string; copyable?: boolean }) => (
    <div className="flex items-center justify-between border border-slate-100 rounded-lg px-3 py-2">
      <span className="text-xs text-slate-500">{label}</span>
      <span className="flex items-center gap-2">
        <span className="text-sm font-mono font-semibold">{value}</span>
        {copyable && (
          <button onClick={() => copy(label, value)} className="text-slate-400 hover:text-navy-700">
            {copied === label ? <Check size={13} className="text-emerald-600" /> : <Copy size={13} />}
          </button>
        )}
      </span>
    </div>
  )

  return (
    <div className="max-w-[1440px] mx-auto pb-10">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Billing & Subscription</h1>
        <p className="text-sm text-slate-500 mt-1">Manual EFT billing in NAD — payments are confirmed by an administrator before activation.</p>
      </div>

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

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        {/* Subscription status */}
        <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
          <div className="bg-navy-700 text-white p-4">
            <div className="text-[11px] tracking-widest font-bold opacity-80">SUBSCRIPTION</div>
            {loading ? (
              <div className="h-8 mt-2 bg-white/20 rounded animate-pulse" />
            ) : (
              <>
                <div className="text-2xl font-black mt-1">{plan?.name || 'No plan'}</div>
                <div className="mt-2 inline-flex items-center gap-1.5">
                  <span className={`text-[10px] font-bold px-2 py-1 rounded-full border ${st.chip}`}>{st.label}</span>
                  {subscription?.special_approval && <span className="text-[10px] font-bold px-2 py-1 rounded-full bg-white/15 border border-white/25">SPECIAL APPROVAL</span>}
                </div>
              </>
            )}
          </div>
          <div className="p-4 space-y-2">
            <Row label="Monthly fee" value={plan ? nad(plan.monthly_fee_cents) : '—'} />
            <Row label="VAT rate" value={plan ? `${(plan.vat_rate_bps / 100).toFixed(0)}%` : '—'} />
            <Row label="Activated" value={fmtDate(subscription?.activated_at)} />
            <Row label="Next billing" value={fmtDate(subscription?.next_billing_at)} />
            <Row label="Grace period" value={subscription ? `${subscription.grace_days} days` : '—'} />
            {plan?.storage_quota_gb != null && <Row label="Storage quota" value={`${plan.storage_quota_gb} GB`} />}
            {plan?.training_sessions != null && <Row label="Training sessions" value={`${plan.training_sessions}`} />}
          </div>
        </div>

        {/* Outstanding + EFT */}
        <div className="lg:col-span-2 space-y-4">
          <div className="grid sm:grid-cols-3 gap-3">
            {[
              ['Outstanding', nad(outstanding), `${pending.length} unpaid invoice${pending.length === 1 ? '' : 's'}`, CircleDollarSign],
              ['Paid to date', nad(paid.reduce((a, i) => a + i.total_cents, 0)), `${paid.length} receipt${paid.length === 1 ? '' : 's'}`, Receipt],
              ['Activation SLA', plan?.activation_sla_days != null ? `${plan.activation_sla_days} days` : '—', 'after payment confirmed', Clock],
            ].map(([label, value, sub, Icon]: any) => (
              <div key={label} className="bg-white border border-slate-200 rounded-xl p-4 shadow-card">
                <div className="flex items-center justify-between"><span className="small">{label}</span><Icon size={14} className="text-slate-400" /></div>
                <div className="text-xl font-black mt-1 tracking-tight">{value}</div>
                <div className="text-xs text-slate-500 mt-1">{sub}</div>
              </div>
            ))}
          </div>

          {bank && (
            <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center gap-2">
                <Building2 size={15} className="text-slate-400" />
                <h3 className="h3">EFT Payment Details</h3>
                <span className="ml-auto inline-flex items-center gap-1 text-[10px] font-bold px-2 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700"><ShieldCheck size={10} /> VERIFIED</span>
              </div>
              <div className="p-4 grid sm:grid-cols-2 gap-2">
                <Row label="Bank" value={bank.bank_name} />
                <Row label="Account name" value={bank.account_name} />
                <Row label="Account number" value={bank.account_number} copyable />
                <Row label="Branch code" value={bank.branch_code || '—'} copyable />
                {bank.swift_bic && <Row label="SWIFT / BIC" value={bank.swift_bic} copyable />}
              </div>
              {bank.instructions && <div className="px-4 pb-4 text-xs text-slate-600">{bank.instructions}</div>}
            </div>
          )}
        </div>
      </div>

      {/* Invoices */}
      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
            <h3 className="h3">Invoices</h3>
            <span className="text-[11px] font-bold tracking-widest text-slate-400">{invoices.length} TOTAL</span>
          </div>
          {loading ? (
            <div className="p-4 space-y-2">{[0, 1, 2].map((i) => <div key={i} className="h-12 bg-slate-100 rounded-lg animate-pulse" />)}</div>
          ) : invoices.length === 0 ? (
            <div className="p-10 text-center">
              <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><CreditCard size={20} className="text-slate-400" /></div>
              <div className="font-bold mt-3 text-sm">No invoices</div>
              <p className="text-sm text-slate-500 mt-1">Invoices appear here once a subscription is created.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-500">
                  <tr className="text-left">
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">INVOICE</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">TYPE</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest text-right">EXCL. VAT</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest text-right">VAT</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest text-right">TOTAL</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">DUE</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest">STATUS</th>
                    <th className="px-4 py-2 font-bold text-[11px] tracking-widest text-right">ACTION</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {invoices.map((inv) => (
                    <tr key={inv.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5">
                        <div className="font-mono font-bold">{inv.invoice_no}</div>
                        {inv.unique_reference && <div className="text-[11px] text-slate-400 font-mono">{inv.unique_reference}</div>}
                      </td>
                      <td className="px-4 py-2.5 capitalize text-slate-600">{inv.kind}</td>
                      <td className="px-4 py-2.5 text-right font-mono">{nad(inv.amount_cents)}</td>
                      <td className="px-4 py-2.5 text-right font-mono text-slate-500">{nad(inv.vat_cents)}</td>
                      <td className="px-4 py-2.5 text-right font-mono font-bold">{nad(inv.total_cents)}</td>
                      <td className="px-4 py-2.5 text-slate-600 whitespace-nowrap">{fmtDate(inv.due_at)}</td>
                      <td className="px-4 py-2.5"><span className={`text-[10px] font-bold px-2 py-1 rounded-full border ${invStyle(inv.status)}`}>{inv.status.toUpperCase()}</span></td>
                      <td className="px-4 py-2.5">
                        <div className="flex gap-1.5 justify-end">
                          {inv.status === 'paid' ? (
                            <button onClick={() => downloadReceipt(inv)} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-semibold hover:border-slate-300">
                              <Download size={11} /> Receipt
                            </button>
                          ) : (
                            <button onClick={() => { setPayInvoice(inv); reset({ reference: inv.unique_reference || '', source_note: '' }) }} className="bg-navy-700 text-white rounded-lg px-2.5 py-1 text-[11px] font-bold hover:bg-navy-800">
                              Pay Now
                            </button>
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

      {/* Payment history */}
      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
            <h3 className="h3">Payment History</h3>
            <span className="text-[11px] font-bold tracking-widest text-slate-400">{paid.length} CONFIRMED</span>
          </div>
          {paid.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">No confirmed payments yet.</div>
          ) : (
            <div className="divide-y divide-slate-100">
              {paid.map((inv) => (
                <div key={inv.id} className="px-4 py-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-sm">{inv.invoice_no} <span className="text-slate-400 font-normal capitalize">• {inv.kind}</span></div>
                    <div className="text-[11px] text-slate-500">Paid {fmtDate(inv.paid_at)} • Ref {inv.unique_reference || '—'}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-mono font-bold text-sm">{nad(inv.total_cents)}</span>
                    <button onClick={() => downloadReceipt(inv)} className="inline-flex items-center gap-1 border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-semibold hover:border-slate-300">
                      <Download size={11} /> Download
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Pay modal */}
      {payInvoice && (
        <div className="fixed inset-0 z-40 bg-slate-900/40 grid place-items-center p-4" onClick={() => setPayInvoice(null)}>
          <div className="bg-white rounded-2xl w-full max-w-lg shadow-lg slide-up max-h-[90vh] overflow-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
              <h3 className="h3">Pay {payInvoice.invoice_no}</h3>
              <button onClick={() => setPayInvoice(null)} className="text-slate-400 hover:text-slate-700"><X size={18} /></button>
            </div>
            <div className="p-5 space-y-4">
              <div className="bg-navy-700 text-white rounded-xl p-4">
                <div className="text-[11px] tracking-widest font-bold opacity-80">AMOUNT DUE</div>
                <div className="text-3xl font-black mt-1">{nad(payInvoice.total_cents)}</div>
                <div className="text-xs opacity-80 mt-1">{nad(payInvoice.amount_cents)} + {nad(payInvoice.vat_cents)} VAT • due {fmtDate(payInvoice.due_at)}</div>
              </div>

              <div>
                <div className="small">EFT instructions</div>
                <div className="mt-2 space-y-2">
                  {bank ? (
                    <>
                      <Row label="Bank" value={bank.bank_name} />
                      <Row label="Account name" value={bank.account_name} />
                      <Row label="Account number" value={bank.account_number} copyable />
                      <Row label="Branch code" value={bank.branch_code || '—'} copyable />
                    </>
                  ) : (
                    <div className="text-sm text-slate-500 border border-dashed border-slate-200 rounded-xl p-3">No bank details configured — contact the administrator.</div>
                  )}
                  <div className="border-2 border-navy-700 rounded-xl px-3 py-2 flex items-center justify-between bg-navy-50">
                    <div>
                      <div className="text-[10px] tracking-widest font-bold text-navy-700">UNIQUE REFERENCE — USE EXACTLY</div>
                      <div className="font-mono font-black text-navy-900">{payInvoice.unique_reference || payInvoice.invoice_no}</div>
                    </div>
                    <button onClick={() => copy('ref', payInvoice.unique_reference || payInvoice.invoice_no)} className="text-navy-700">
                      {copied === 'ref' ? <Check size={16} className="text-emerald-600" /> : <Copy size={16} />}
                    </button>
                  </div>
                </div>
              </div>

              <form onSubmit={handleSubmit(submitPayment)} className="grid gap-3 border-t border-slate-100 pt-4">
                <div className="small inline-flex items-center gap-1.5"><Upload size={12} /> Proof of payment</div>
                <div>
                  <label className="text-xs text-slate-500">Payment reference used *</label>
                  <input {...register('reference', { required: true })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm font-mono" />
                </div>
                <div>
                  <label className="text-xs text-slate-500">Note (bank, date paid, payer)</label>
                  <textarea {...register('source_note')} rows={3} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="Paid via FNB online banking on 08/08/2026 by MTS Investment CC" />
                </div>
                <p className="text-[11px] text-slate-500">An administrator will confirm receipt before the subscription is activated. Nothing is auto-approved.</p>
                <div className="flex gap-2 justify-end">
                  <button type="button" onClick={() => setPayInvoice(null)} className="border border-slate-200 rounded-xl px-4 py-2 text-sm font-semibold">Cancel</button>
                  <button disabled={isSubmitting} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">{isSubmitting ? 'Submitting…' : 'Submit proof of payment'}</button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

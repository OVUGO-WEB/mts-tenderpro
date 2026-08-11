import { useEffect, useState } from 'react'
import api from '../lib/api'

export default function Awards(){
  const [tenders,setTenders]=useState<any[]>([])
  const [awards,setAwards]=useState<any[]>([])
  const [form,setForm]=useState<any>({tender_id:'', outcome:'AWARDED', awarded_value:'', actual_cost:''})
  const [loading,setLoading]=useState(true)

  const load=async()=>{
    try {
      const [t, a] = await Promise.all([
        api.get('/api/v1/tenders'),
        api.get('/api/v1/awards'),
      ])
      setTenders(t.data.items); setAwards(a.data.items)
    } catch (e: any) {
      const toast = (window as any).__tenderproToast
      if (toast) toast('Failed to load awards', 'error')
    } finally { setLoading(false) }
  }
  useEffect(()=>{load()},[])

  const submit=async(e:React.FormEvent)=>{
    e.preventDefault()
    try{
      await api.post(`/api/v1/tenders/${form.tender_id}/award`, {
        outcome: form.outcome,
        awarded_value: form.awarded_value?parseFloat(form.awarded_value):null,
        actual_cost: form.actual_cost?parseFloat(form.actual_cost):null,
        award_date: new Date().toISOString().slice(0,10)
      })
      setForm({tender_id:'', outcome:'AWARDED', awarded_value:'', actual_cost:''})
      await load()
      const toast = (window as any).__tenderproToast
      if (toast) toast('Award recorded', 'success')
    }catch(e:any){
      const toast = (window as any).__tenderproToast
      if (toast) toast(e.response?.data?.detail || e.message, 'error')
    }
  }

  return (
    <div className="p-4 md:p-6 max-w-[1100px] mx-auto space-y-6">
      <div><h1 className="text-2xl font-black">Awards & Performance (§40)</h1><p className="text-sm text-slate-500">Track AWARDED / LOST / CANCELLED — profit, margin, winning supplier, lessons</p></div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Record outcome</h3>
          <form onSubmit={submit} className="mt-3 grid gap-3">
            <select value={form.tender_id} onChange={e=>setForm({...form,tender_id:e.target.value})} className="border rounded-xl px-3 py-2 text-sm" required>
              <option value="">Select tender *</option>
              {tenders.map(t=><option key={t.id} value={t.id}>{t.tender_number} — {t.title}</option>)}
            </select>
            <select value={form.outcome} onChange={e=>setForm({...form,outcome:e.target.value})} className="border rounded-xl px-3 py-2 text-sm">
              <option value="AWARDED">AWARDED</option><option value="LOST">LOST</option><option value="CANCELLED">CANCELLED</option><option value="DISQUALIFIED">DISQUALIFIED</option>
            </select>
            <input value={form.awarded_value} onChange={e=>setForm({...form,awarded_value:e.target.value})} placeholder="Awarded value NAD" type="number" className="border rounded-xl px-3 py-2 text-sm" />
            <input value={form.actual_cost} onChange={e=>setForm({...form,actual_cost:e.target.value})} placeholder="Actual cost NAD" type="number" className="border rounded-xl px-3 py-2 text-sm" />
            <button className="bg-[#0d2a54] text-white rounded-xl py-2.5 font-semibold text-sm">Record award</button>
            <p className="text-[11px] text-slate-400">Profit & margin auto-calc. Status updates to AWARDED/LOST. Becomes analytics (§41).</p>
          </form>
        </div>
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Award history ({awards.length})</h3>
          <div className="mt-3 space-y-2">
            {awards.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No awards yet — mark a tender as AWARDED after submission</div>}
            {awards.map(a=>(
              <div key={a.id} className="border border-slate-200 rounded-xl p-3 flex justify-between">
                <div><div className="font-mono text-xs text-slate-500">{a.tender_id.slice(0,8)} • {a.outcome}</div><div className="font-bold text-sm">{a.outcome} — Profit NAD {a.profit ?? '—'} • Margin {a.margin ?? '—'}%</div></div>
                <span className={`text-xs font-bold px-2.5 py-1 rounded-full border h-fit ${a.outcome==='AWARDED'?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-red-50 border-red-200 text-red-700'}`}>{a.outcome}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

import { useEffect, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'

export default function Suppliers(){
  const [items,setItems]=useState<any[]>([])
  const [q,setQ]=useState('')
  const {register,handleSubmit,reset}=useForm<any>({defaultValues:{company_name:'', contact_person:'', phone:'', location:'', product_categories:'', email:''}})
  const [loading,setLoading]=useState(false)

  const load=async()=>{ const r=await api.get('/api/v1/suppliers',{params: q?{q}: {}}); setItems(r.data.items) }
  useEffect(()=>{load()},[])

  const onSubmit=async(data:any)=>{
    setLoading(true)
    try{ await api.post('/api/v1/suppliers', data); reset({company_name:'', contact_person:'', phone:'', location:'', product_categories:'', email:''}); await load(); }catch(e:any){alert(e.response?.data?.detail || e.message)} finally{setLoading(false)}
  }

  return (
    <div className="p-4 md:p-6 max-w-[1200px] mx-auto space-y-6">
      <div className="flex flex-wrap justify-between gap-3 items-center">
        <div><h1 className="text-2xl font-black">Suppliers</h1><p className="text-sm text-slate-500">Ranked by product match • price history • response • delivery • location • reliability (§19)</p></div>
        <div className="flex gap-2">
          <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search supplier" className="border border-slate-200 rounded-xl px-3 py-2 text-sm" />
          <button onClick={()=>load()} className="bg-white border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold">Search</button>
        </div>
      </div>
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="bg-white border border-slate-200 rounded-2xl p-5 h-fit">
          <h3 className="font-bold">Add supplier</h3>
          <form onSubmit={handleSubmit(onSubmit)} className="mt-3 grid gap-3">
            <input {...register('company_name',{required:true})} placeholder="Company name *" className="border border-slate-200 rounded-xl px-3 py-2.5 text-sm" />
            <input {...register('contact_person')} placeholder="Contact person" className="border rounded-xl px-3 py-2.5 text-sm" />
            <div className="grid grid-cols-2 gap-3">
              <input {...register('phone')} placeholder="Phone" className="border rounded-xl px-3 py-2.5 text-sm" />
              <input {...register('whatsapp')} placeholder="WhatsApp" className="border rounded-xl px-3 py-2.5 text-sm" />
            </div>
            <input {...register('email')} placeholder="Email" className="border rounded-xl px-3 py-2.5 text-sm" />
            <input {...register('location')} placeholder="Location (Windhoek, Swakopmund)" className="border rounded-xl px-3 py-2.5 text-sm" />
            <input {...register('product_categories')} placeholder="Categories (PVC, Electrical, Medical)" className="border rounded-xl px-3 py-2.5 text-sm" />
            <div className="grid grid-cols-2 gap-3">
              <select {...register('reliability_score')} className="border rounded-xl px-3 py-2.5 text-sm"><option value="">Reliability</option><option value="5">5 — Excellent</option><option value="4">4 — Good</option><option value="3">3 — Average</option></select>
              <select {...register('response_rate')} className="border rounded-xl px-3 py-2.5 text-sm"><option value="">Response</option><option value="Excellent">Excellent</option><option value="Good">Good</option><option value="Poor">Poor</option></select>
            </div>
            <button disabled={loading} className="bg-[#0d2a54] text-white rounded-xl py-2.5 font-semibold text-sm disabled:opacity-50">{loading?'Saving…':'Create supplier'}</button>
            <p className="text-[11px] text-slate-400">Used for RFQ ranking + price waterfall (§17 Level 2) + quote comparison</p>
          </form>
        </div>
        <div className="lg:col-span-2 space-y-3">
          {items.length===0 && <div className="bg-white border border-dashed rounded-2xl p-8 text-center"><div className="font-semibold">No suppliers yet</div><div className="text-sm text-slate-500">Add ABC Supplies Windhoek to test RFQ workflow</div></div>}
          {items.map(s=>(
            <div key={s.id} className="bg-white border border-slate-200 rounded-2xl p-4">
              <div className="flex justify-between">
                <div><div className="font-bold">{s.company_name}</div><div className="text-sm text-slate-600">{s.contact_person || '—'} • {s.phone || s.whatsapp || '—'} • {s.location || '—'}</div><div className="text-xs text-slate-500 mt-1">{s.product_categories || ''}</div></div>
                <span className={`text-xs font-bold px-2.5 py-1 rounded-full border h-fit ${s.reliability_score===5?'bg-emerald-50 border-emerald-200 text-emerald-700': s.reliability_score===4?'bg-blue-50 border-blue-200 text-blue-700':'bg-slate-50'}`}>{s.response_rate || '—'} • ★{s.reliability_score ?? '—'}</span>
              </div>
              <div className="text-[11px] font-mono text-slate-400 mt-2">{s.id}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

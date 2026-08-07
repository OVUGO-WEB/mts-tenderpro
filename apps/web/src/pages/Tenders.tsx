import { useEffect, useState } from 'react'
import api from '../lib/api'
import { Link } from 'react-router-dom'
import { useForm } from 'react-hook-form'

export default function Tenders(){
  const [items,setItems]=useState<any[]>([])
  const [companies,setCompanies]=useState<any[]>([])
  const [q,setQ]=useState('')
  const [loading,setLoading]=useState(false)
  const {register,handleSubmit,reset}=useForm<any>({defaultValues:{tender_number:'', title:'', procuring_entity:'', closing_date:'', closing_time:'', estimated_value:'', source:'', company_id:''}})

  const load=async()=>{ const r=await api.get('/api/v1/tenders',{params:{q: q||undefined}}); setItems(r.data.items) }
  useEffect(()=>{ load(); api.get('/api/v1/companies').then(r=>setCompanies(r.data.items)).catch(()=>{}) },[])

  const onSubmit=async(data:any)=>{
    setLoading(true)
    try{
      const payload:any={...data}
      if(payload.estimated_value) payload.estimated_value=parseFloat(payload.estimated_value)
      if(payload.company_id==='') delete payload.company_id
      if(payload.closing_date==='') delete payload.closing_date
      if(payload.closing_time==='') delete payload.closing_time
      if(payload.source==='') delete payload.source
      await api.post('/api/v1/tenders', payload)
      reset({tender_number:'', title:'', procuring_entity:'', closing_date:'', closing_time:'', estimated_value:'', source:'', company_id:''})
      await load()
    }catch(e:any){ alert(e.response?.data?.detail || JSON.stringify(e.response?.data) || e.message) }
    finally{ setLoading(false) }
  }

  const statusColor=(s:string)=> ({DISCOVERED:'bg-slate-100 text-slate-700', SCREENING:'bg-blue-50 text-blue-700 border-blue-200', REVIEWING:'bg-amber-50 text-amber-700', READY:'bg-emerald-50 text-emerald-700', SUBMITTED:'bg-violet-50 text-violet-700'}[s] || 'bg-slate-50 text-slate-600')

  return (
    <div className="p-4 md:p-6 max-w-[1300px] mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-black">Tenders</h1>
          <p className="text-sm text-slate-500">Workflow: DISCOVERED → … → AWARDED/LOST • Currency NAD • Evidence-driven • Audit-logged</p>
        </div>
        <div className="flex gap-2">
          <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search tender no / title" className="border border-slate-200 rounded-xl px-3 py-2 text-sm w-[240px]" />
          <button onClick={()=>load()} className="bg-white border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold">Search</button>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 bg-white border border-slate-200 rounded-2xl p-5 h-fit">
          <h3 className="font-bold">Create tender</h3>
          <p className="text-xs text-slate-500 mt-1">All tenders are Namibia-only. Addendum & BOQ extraction in Phase 3.</p>
          <form onSubmit={handleSubmit(onSubmit)} className="mt-4 grid gap-3">
            <input {...register('tender_number',{required:true})} placeholder="Tender number *" className="border border-slate-200 rounded-xl px-3 py-2.5 text-sm" />
            <input {...register('title',{required:true})} placeholder="Title *" className="border rounded-xl px-3 py-2.5 text-sm" />
            <input {...register('procuring_entity')} placeholder="Procuring entity (e.g. NamPower)" className="border rounded-xl px-3 py-2.5 text-sm" />
            <div className="grid grid-cols-2 gap-3">
              <input type="date" {...register('closing_date')} className="border rounded-xl px-3 py-2.5 text-sm" />
              <input type="time" {...register('closing_time')} className="border rounded-xl px-3 py-2.5 text-sm" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <input {...register('estimated_value')} placeholder="Est. value (NAD)" type="number" step="0.01" className="border rounded-xl px-3 py-2.5 text-sm" />
              <input {...register('source')} placeholder="Source (e-Gov/CPBN)" className="border rounded-xl px-3 py-2.5 text-sm" />
            </div>
            <select {...register('company_id')} className="border rounded-xl px-3 py-2.5 text-sm">
              <option value="">Assign company (optional)</option>
              {companies.map(c=> <option key={c.id} value={c.id}>{c.registered_name}</option>)}
            </select>
            <button disabled={loading} className="bg-[#0d2a54] text-white rounded-xl py-2.5 font-semibold text-sm disabled:opacity-50">{loading?'Creating…':'Create tender'}</button>
          </form>
        </div>

        <div className="lg:col-span-2 space-y-3">
          {items.length===0 && <div className="bg-white border border-dashed border-slate-300 rounded-2xl p-10 text-center"><div className="font-semibold">No tenders yet</div><div className="text-sm text-slate-500 mt-1">Create your first tender on the left. Upload documents, pricing & compliance arrive in Phases 2-5.</div></div>}
          {items.map(t=>(
            <Link key={t.id} to={`/tenders/${t.id}`} className="block bg-white border border-slate-200 rounded-2xl p-4 hover:shadow-md transition">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="font-mono text-xs text-slate-500">{t.tender_number}</div>
                  <div className="font-bold leading-tight">{t.title}</div>
                  <div className="text-sm text-slate-600">{t.procuring_entity || '—'} {t.source?`• ${t.source}`:''}</div>
                </div>
                <span className={`text-[11px] font-bold tracking-widest px-2.5 py-1 rounded-full border ${statusColor(t.status)}`}>{t.status}</span>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <span className="border border-slate-200 bg-slate-50 rounded-full px-2.5 py-1">Closing: {t.closing_date || '—'} {t.closing_time || ''}</span>
                <span className="border border-slate-200 bg-slate-50 rounded-full px-2.5 py-1">NAD {t.estimated_value ?? '—'}</span>
                {t.bid_decision && <span className="bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-full px-2.5 py-1 font-semibold">{t.bid_decision}</span>}
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}

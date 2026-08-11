import { useEffect, useState } from 'react'
import api from '../lib/api'
import { Link } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { Search, Plus, FileText } from 'lucide-react'
import { useToast } from '../components/ToastProvider'

export default function Tenders(){
  const [items,setItems]=useState<any[]>([])
  const [companies,setCompanies]=useState<any[]>([])
  const [q,setQ]=useState('')
  const [loading,setLoading]=useState(false)
  const [showCreate,setShowCreate]=useState(false)
  const toast = useToast()
  const {register,handleSubmit,reset}=useForm<any>({defaultValues:{tender_number:'', title:'', procuring_entity:'', closing_date:'', closing_time:'', estimated_value:'', source:'', company_id:''}})

  const load=async(signal?: AbortSignal)=>{ const r=await api.get('/api/v1/tenders',{params:{q: q||undefined}, signal}); setItems(r.data.items) }
  useEffect(()=>{
    const ctrl = new AbortController()
    load(ctrl.signal).catch(()=>{})
    api.get('/api/v1/companies', { signal: ctrl.signal }).then(r=>setCompanies(r.data.items)).catch(()=>{})
    return () => ctrl.abort()
  },[])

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
      setShowCreate(false)
      await load()
    }catch(e:any){ toast(e.response?.data?.detail || e.message, 'error') }
    finally{ setLoading(false) }
  }

  const RiskBadge=({risk}:{risk:string})=>{
    const r=risk||'MEDIUM'
    const cls=r==='HIGH'?'bg-red-50 border-red-200 text-red-700': r==='LOW'?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-amber-50 border-amber-200 text-amber-700'
    return <span className={`text-[11px] font-bold tracking-wide px-2 py-1 rounded-full border ${cls}`}>{r}</span>
  }

  return (
    <div className="max-w-[1440px] mx-auto">
      <div className="px-4 md:px-6 pt-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="h1">My Tenders</h1>
          <p className="text-sm text-slate-500 mt-1">Namibia Only • NAD • {items.length} active • DISCOVER → … → AWARDED</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="hidden md:flex items-center gap-2 border border-slate-200 bg-white rounded-xl px-3 py-1.5">
            <Search size={14} className="text-slate-400" />
            <input value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>e.key==='Enter'&&load()} placeholder="Search tender, entity, company…" className="outline-none text-sm w-[240px] placeholder:text-slate-400" />
          </div>
          <button onClick={()=>load()} className="hidden md:inline-flex border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-sm font-semibold">Search</button>
          <button onClick={()=>setShowCreate(!showCreate)} className="inline-flex items-center gap-1.5 bg-navy-700 text-white rounded-xl px-4 py-1.5 text-sm font-bold hover:bg-navy-800"><Plus size={14} /> New Tender</button>
        </div>
      </div>

      {showCreate && (
        <div className="px-4 md:px-6 mt-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Create Tender — Namibia Only</h3>
            <form onSubmit={handleSubmit(onSubmit)} className="mt-3 grid md:grid-cols-3 gap-3">
              <input {...register('tender_number',{required:true})} placeholder="Tender number * (e.g. TND-2026-014)" className="border border-slate-200 rounded-xl px-3 py-2 text-sm" />
              <input {...register('title',{required:true})} placeholder="Title * (e.g. Supply of Medical Equipment)" className="border rounded-xl px-3 py-2 text-sm md:col-span-2" />
              <input {...register('procuring_entity')} placeholder="Procuring entity (Ministry of Health, NamPower...)" className="border rounded-xl px-3 py-2 text-sm" />
              <input type="date" {...register('closing_date')} className="border rounded-xl px-3 py-2 text-sm" />
              <input type="time" {...register('closing_time')} className="border rounded-xl px-3 py-2 text-sm" />
              <input {...register('estimated_value')} placeholder="Est. value NAD" type="number" step="0.01" className="border rounded-xl px-3 py-2 text-sm" />
              <input {...register('source')} placeholder="Source (e-Gov, CPBN...)" className="border rounded-xl px-3 py-2 text-sm" />
              <select {...register('company_id')} className="border rounded-xl px-3 py-2 text-sm">
                <option value="">Assign company</option>
                {companies.map(c=> <option key={c.id} value={c.id}>{c.registered_name}</option>)}
              </select>
              <div className="md:col-span-3 flex gap-2">
                <button disabled={loading} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">{loading?'Creating…':'Create'}</button>
                <button type="button" onClick={()=>setShowCreate(false)} className="border border-slate-200 bg-white rounded-xl px-4 py-2 text-sm font-semibold">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Mobile cards */}
      <div className="px-4 md:px-6 mt-4 grid md:hidden gap-3">
        {items.map(t=>(
          <Link key={t.id} to={`/tenders/${t.id}`} className="bg-white border border-slate-200 rounded-xl p-4 card">
            <div className="flex justify-between items-start">
              <div className="font-mono text-[11px] tracking-widest text-slate-500">{t.tender_number}</div>
              <RiskBadge risk={t.risk_score} />
            </div>
            <div className="font-bold leading-tight mt-1">{t.title}</div>
            <div className="text-xs text-slate-500 mt-1">{t.procuring_entity || '—'}</div>
            <div className="grid grid-cols-2 gap-3 mt-3 text-xs">
              <div><div className="small">Closing</div><div className="font-semibold">{t.closing_date ? new Date(t.closing_date).toLocaleDateString('en-GB',{day:'2-digit',month:'short'}) : '—'} {t.closing_time || ''}</div></div>
              <div><div className="small">Bid Score</div><div className="font-bold">{t.bid_score ?? '—'}/100</div></div>
            </div>
            <div className="mt-3 space-y-1.5">
              <div className="flex justify-between text-[11px]"><span>Pricing</span><span>78%</span></div>
              <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-navy-700" style={{width:'78%'}} /></div>
              <div className="flex justify-between text-[11px]"><span>Compliance</span><span>91%</span></div>
              <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-emerald-500" style={{width:'91%'}} /></div>
            </div>
            <div className="mt-3 flex gap-2">
              <span className="flex-1 bg-navy-700 text-white rounded-xl py-1.5 text-xs font-bold text-center">Open Tender</span>
              <span className="px-2.5 py-1 rounded-full bg-slate-900 text-white text-[11px] font-bold tracking-wide">{t.status}</span>
            </div>
          </Link>
        ))}
        {items.length===0 && <div className="bg-white border border-dashed border-slate-300 rounded-xl p-8 text-center"><div className="w-10 h-10 rounded-full bg-slate-100 grid place-items-center mx-auto"><FileText size={18} className="text-slate-500" /></div><div className="font-bold mt-3">No tenders</div><div className="text-sm text-slate-500">Create your first tender above</div></div>}
      </div>

      {/* Desktop table */}
      <div className="hidden md:block px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          {items.length===0 ? (
            <div className="p-10 text-center">
              <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><FileText size={20} className="text-slate-500" /></div>
              <div className="font-bold mt-3">No active tenders</div>
              <div className="text-sm text-slate-500 mt-1">Upload a tender document or add an opportunity to begin your bid workspace.</div>
              <button onClick={()=>setShowCreate(true)} className="mt-3 bg-navy-700 text-white rounded-xl px-4 py-1.5 text-sm font-bold">Add Tender</button>
            </div>
          ) : (
            <div className="overflow-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-[11px] tracking-widest font-bold text-slate-500">
                  <tr>
                    <th className="text-left p-3">Tender</th>
                    <th className="text-left p-3">Entity</th>
                    <th className="text-left p-3 hidden lg:table-cell">Company</th>
                    <th className="text-left p-3">Closing</th>
                    <th className="text-right p-3">Value</th>
                    <th className="text-center p-3">Bid Score</th>
                    <th className="text-center p-3">Risk</th>
                    <th className="text-left p-3 hidden xl:table-cell">Progress</th>
                    <th className="text-left p-3">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map(t=>(
                    <tr key={t.id} className="border-t border-slate-100 hover:bg-slate-50">
                      <td className="p-3">
                        <Link to={`/tenders/${t.id}`} className="font-bold text-navy-700 hover:underline">{t.tender_number}</Link>
                        <div className="text-xs text-slate-600 truncate max-w-[240px]">{t.title}</div>
                      </td>
                      <td className="p-3 text-xs">{t.procuring_entity || '—'}</td>
                      <td className="p-3 text-xs hidden lg:table-cell">{t.company_id ? 'Assigned' : '—'}</td>
                      <td className="p-3 text-xs">{t.closing_date ? new Date(t.closing_date).toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'numeric'}) : '—'} {t.closing_time || ''}</td>
                      <td className="p-3 text-right text-xs font-semibold">NAD {(t.estimated_value||0).toLocaleString()}</td>
                      <td className="p-3 text-center"><span className="inline-flex w-7 h-7 rounded-full bg-slate-900 text-white grid place-items-center text-xs font-bold">{t.bid_score ?? '—'}</span></td>
                      <td className="p-3 text-center"><RiskBadge risk={t.risk_score} /></td>
                      <td className="p-3 hidden xl:table-cell">
                        <div className="flex items-center gap-2 min-w-[100px]">
                          <div className="flex-1 h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-navy-700" style={{width: `${t.status==='READY'?'100': t.status==='PRICING'?'78':'42'}%`}} /></div>
                          <span className="text-[11px] font-semibold">{t.status==='READY'?'100': t.status==='PRICING'?'78':'42'}%</span>
                        </div>
                      </td>
                      <td className="p-3"><span className="text-[11px] font-bold tracking-wide px-2 py-1 rounded-full bg-slate-900 text-white">{t.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

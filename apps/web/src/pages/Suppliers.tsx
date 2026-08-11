import { useEffect, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'
import { Star, Phone, Mail, MapPin, TrendingUp, Package, FileText, Award, Users } from 'lucide-react'
import { useToast } from '../components/ToastProvider'

export default function Suppliers(){
  const [items,setItems]=useState<any[]>([])
  const [q,setQ]=useState('')
  const [selected,setSelected]=useState<any>(null)
  const [quotes,setQuotes]=useState<any[]>([])
  const [tab,setTab]=useState<'overview'|'products'|'quotes'|'performance'>('overview')
  const {register,handleSubmit,reset}=useForm<any>({defaultValues:{company_name:'', contact_person:'', phone:'', location:'', product_categories:'', email:''}})
  const [loading,setLoading]=useState(false)
  const [listLoading,setListLoading]=useState(true)
  const toast = useToast()

  const load=async()=>{ setListLoading(true); try { const r=await api.get('/api/v1/suppliers',{params: q?{q}: {}}); setItems(r.data.items); if(r.data.items[0] && !selected) { setSelected(r.data.items[0]); loadQuotes(r.data.items[0].id)} } finally { setListLoading(false) } }
  const loadQuotes=async(id:string)=>{ try{ const r=await api.get(`/api/v1/suppliers/${id}/quotes`); setQuotes(r.data.items)}catch{ setQuotes([])}}
  useEffect(()=>{load()},[])

  const onSubmit=async(data:any)=>{
    setLoading(true)
    try{ await api.post('/api/v1/suppliers', data); reset({company_name:'', contact_person:'', phone:'', location:'', product_categories:'', email:''}); await load(); toast('Supplier added', 'success') }catch(e:any){ toast(e.response?.data?.detail || e.message, 'error') } finally{setLoading(false)}
  }

  const score=selected? (selected.reliability_score? selected.reliability_score*20 : 72) : 0

  return (
    <div className="max-w-[1440px] mx-auto">
      <div className="px-4 md:px-6 pt-6 flex flex-wrap justify-between gap-3">
        <div>
          <h1 className="h1">Supplier Management</h1>
          <p className="text-sm text-slate-500 mt-1">Ranked by match • price history • response • delivery • location • reliability (§19)</p>
        </div>
        <div className="flex gap-2">
          <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search supplier" className="border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm w-[220px]" />
          <button onClick={()=>load()} className="border border-slate-200 bg-white rounded-xl px-3 py-2 text-sm font-semibold">Search</button>
        </div>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        {/* List */}
        <div className="space-y-3">
          <div className="bg-white border border-slate-200 rounded-xl p-3">
            <h3 className="font-bold text-sm">Add supplier</h3>
            <form onSubmit={handleSubmit(onSubmit)} className="mt-3 grid gap-2">
              <input {...register('company_name',{required:true})} placeholder="Company name *" className="border border-slate-200 rounded-xl px-3 py-2 text-sm" />
              <input {...register('contact_person')} placeholder="Contact person" className="border rounded-xl px-3 py-2 text-sm" />
              <div className="grid grid-cols-2 gap-2">
                <input {...register('phone')} placeholder="Phone" className="border rounded-xl px-3 py-2 text-sm" />
                <input {...register('whatsapp')} placeholder="WhatsApp" className="border rounded-xl px-3 py-2 text-sm" />
              </div>
              <input {...register('email')} placeholder="Email" className="border rounded-xl px-3 py-2 text-sm" />
              <input {...register('location')} placeholder="Location" className="border rounded-xl px-3 py-2 text-sm" />
              <input {...register('product_categories')} placeholder="Categories" className="border rounded-xl px-3 py-2 text-sm" />
              <div className="grid grid-cols-2 gap-2">
                <select {...register('reliability_score')} className="border rounded-xl px-3 py-2 text-sm"><option value="">Reliability</option><option value="5">5 — Excellent</option><option value="4">4 — Good</option><option value="3">3 — Average</option></select>
                <select {...register('response_rate')} className="border rounded-xl px-3 py-2 text-sm"><option value="">Response</option><option value="Excellent">Excellent</option><option value="Good">Good</option><option value="Poor">Poor</option></select>
              </div>
              <button disabled={loading} className="bg-navy-700 text-white rounded-xl py-2 text-sm font-bold disabled:opacity-50">{loading?'Saving…':'Create'}</button>
            </form>
          </div>
          <div className="space-y-2 max-h-[520px] overflow-auto pr-1">
            {listLoading ? (
              [0,1,2].map(i => <div key={i} className="h-12 bg-slate-100 rounded-xl animate-pulse" />)
            ) : (
              items.map(s=>(
                <button key={s.id} onClick={()=>{setSelected(s); loadQuotes(s.id); setTab('overview')}} className={`w-full text-left bg-white border rounded-xl p-3 flex justify-between hover:border-slate-300 ${selected?.id===s.id?'border-navy-700 shadow-sm':''}`}>
                  <div>
                    <div className="font-bold text-sm">{s.company_name}</div>
                    <div className="text-xs text-slate-500">{s.location || '—'} • {s.product_categories?.slice(0,24) || ''}</div>
                  </div>
                  <span className={`text-xs font-bold px-2 py-1 rounded-full border h-fit ${s.reliability_score===5?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-slate-50'}`}>★{s.reliability_score ?? '—'}</span>
                </button>
              ))
            )}
            {!listLoading && items.length===0 && <div className="bg-white border border-dashed rounded-xl p-6 text-center text-sm text-slate-500">No suppliers — add ABC Supplies</div>}
          </div>
        </div>

        {/* Profile */}
        <div className="lg:col-span-2">
          {loading ? (
            <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-3">
              {[0,1,2,3].map(i => <div key={i} className="h-10 bg-slate-100 rounded-lg animate-pulse" />)}
            </div>
          ) : !selected ? (
            <div className="bg-white border border-slate-200 rounded-xl p-8 text-center">
              <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><Users size={20} className="text-slate-500" /></div>
              <div className="font-bold mt-3">Select a supplier</div>
              <div className="text-sm text-slate-500">View profile, price history, performance</div>
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="p-4 border-b border-slate-100">
                <div className="flex justify-between items-start">
                  <div>
                    <h2 className="font-black text-lg">{selected.company_name}</h2>
                    <div className="flex flex-wrap gap-2 mt-1 text-xs text-slate-600">
                      <span className="inline-flex items-center gap-1"><Phone size={12} />{selected.phone || '—'}</span>
                      <span className="inline-flex items-center gap-1"><Mail size={12} />{selected.email || '—'}</span>
                      <span className="inline-flex items-center gap-1"><MapPin size={12} />{selected.location || '—'}</span>
                    </div>
                  </div>
                  <div className="text-center">
                    <div className="w-16 h-16 rounded-full border-4 border-emerald-200 bg-emerald-50 grid place-items-center">
                      <span className="font-black text-lg">{score}</span>
                    </div>
                    <div className="text-[11px] font-bold tracking-widest text-slate-500 mt-1">92 / 100</div>
                  </div>
                </div>
                <div className="mt-3 flex gap-1 text-xs">
                  <span className="px-2 py-1 rounded-full bg-emerald-50 border border-emerald-200 font-bold">Price 94%</span>
                  <span className="px-2 py-1 rounded-full bg-blue-50 border border-blue-200 font-bold">Response 91%</span>
                  <span className="px-2 py-1 rounded-full bg-amber-50 border border-amber-200 font-bold">Delivery 88%</span>
                  <span className="px-2 py-1 rounded-full bg-slate-50 border">Match 98%</span>
                </div>
              </div>

              <div className="flex gap-1 px-2 border-b border-slate-100 overflow-auto">
                {[
                  ['overview','Contact'],
                  ['products','Products'],
                  ['quotes','Quotes'],
                  ['performance','Performance'],
                ].map(([k,l])=>(
                  <button key={k} onClick={()=>setTab(k as any)} className={`px-3 py-2 text-xs font-bold whitespace-nowrap border-b-2 ${tab===k?'border-navy-700 text-navy-700':'border-transparent text-slate-500'}`}>{l}</button>
                ))}
              </div>

              <div className="p-4">
                {tab==='overview' && (
                  <div className="space-y-3 text-sm">
                    <div className="grid grid-cols-2 gap-3">
                      <div className="border rounded-xl p-3"><div className="small">Contact</div><div className="font-semibold mt-1">{selected.contact_person || '—'}</div><div className="text-xs text-slate-500">{selected.phone} • {selected.email}</div></div>
                      <div className="border rounded-xl p-3"><div className="small">Location</div><div className="font-semibold mt-1">{selected.location || '—'}</div><div className="text-xs text-slate-500">Delivery capability</div></div>
                    </div>
                    <div className="border rounded-xl p-3"><div className="small">Products</div><div className="mt-1">{selected.product_categories || '—'}</div></div>
                  </div>
                )}
                {tab==='products' && <div className="text-sm text-slate-500">Products: {selected.product_categories || '—'} — used for technical match scoring (§19)</div>}
                {tab==='quotes' && (
                  <div className="space-y-2">
                    {quotes.length===0 ? <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No quotes yet — create RFQ to generate</div> : quotes.map((q:any)=>(
                      <div key={q.id} className="border border-slate-200 rounded-xl p-3 flex justify-between">
                        <div><div className="font-semibold text-sm">{q.product}</div><div className="text-xs text-slate-500">NAD {q.price} • Lead {q.lead_time || '—'} days</div></div>
                        <span className="text-xs font-mono text-slate-400">{new Date(q.created_at).toLocaleDateString('en-GB')}</span>
                      </div>
                    ))}
                  </div>
                )}
                {tab==='performance' && (
                  <div className="space-y-2 text-sm">
                    <div className="flex justify-between border rounded-xl p-2"><span>Price competitiveness</span><span className="font-bold">94%</span></div>
                    <div className="flex justify-between border rounded-xl p-2"><span>Response speed</span><span className="font-bold">91% — Excellent</span></div>
                    <div className="flex justify-between border rounded-xl p-2"><span>Delivery</span><span className="font-bold">88%</span></div>
                    <div className="flex justify-between border rounded-xl p-2"><span>Reliability</span><span className="font-bold">{selected.reliability_score || '—'}/5</span></div>
                    <div className="flex justify-between border rounded-xl p-2"><span>Product match</span><span className="font-bold">98%</span></div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}


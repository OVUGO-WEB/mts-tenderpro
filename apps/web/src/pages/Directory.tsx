import { useEffect, useState } from 'react'
import api from '../lib/api'
import { useToast } from '../components/ToastProvider'

export default function Directory(){
  const [q,setQ]=useState('')
  const [category,setCategory]=useState('')
  const [country,setCountry]=useState<'NA'|'SA'|'ALL'>('NA')
  const [data,setData]=useState<any>(null)
  const [cats,setCats]=useState<string[]>([])
  const [loading,setLoading]=useState(false)
  const toast = useToast()

  const loadCats=async()=>{ const r=await api.get('/api/v1/directory/categories'); setCats(r.data.categories) }
  const search=async()=>{
    setLoading(true)
    try{ const r=await api.get('/api/v1/directory/suppliers',{params:{q: q||undefined, category: category||undefined, country, fallback:true}}); setData(r.data)}catch(e:any){ toast(e.message, 'error') } finally{setLoading(false)}
  }
  useEffect(()=>{loadCats(); search()},[])

  const Card=({s}:{s:any})=>(
    <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2">
      <div className="flex justify-between items-start gap-2">
        <div><div className="font-bold leading-tight">{s.company_name} {s.is_own && <span className="text-xs bg-emerald-50 border border-emerald-200 text-emerald-700 px-2 py-0.5 rounded-full">MY SUPPLIER</span>}</div><div className="text-xs text-slate-500 mt-1">{s.categories}</div></div>
        <span className="text-[11px] font-bold tracking-widest px-2 py-1 rounded-full border bg-slate-50 border-slate-200">{s.location?.slice(0,24) || 'Namibia'}</span>
      </div>
      <div className="text-xs space-y-1">
        <div>📞 <a href={`tel:${s.phone}`} className="text-[#0d2a54] hover:underline">{s.phone || '—'}</a> {s.phone?.includes('/') && <span className="text-slate-400">({s.phone})</span>}</div>
        <div>✉️ <a href={`mailto:${s.email}`} className="text-[#0d2a54] hover:underline">{s.email || '—'}</a></div>
        {s.website && <div>🌐 <a href={s.website} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline font-semibold">{s.website.replace('https://','').replace('http://','')}</a> <span className="text-[11px] border border-slate-200 rounded-full px-1.5 py-0.5">↗ online store</span></div>}
        {s.notes && <div className="text-slate-600 bg-slate-50 border border-slate-100 rounded-xl p-2 mt-1">{s.notes}</div>}
      </div>
      <div className="flex gap-2">
        {s.phone && <a href={`https://wa.me/${s.phone.replace(/[^0-9]/g,'')}`} target="_blank" rel="noreferrer" className="flex-1 text-center text-xs font-semibold border border-emerald-200 bg-emerald-50 text-emerald-700 rounded-lg py-1.5">WhatsApp</a>}
        {s.website && <a href={s.website} target="_blank" rel="noreferrer" className="flex-1 text-center text-xs font-semibold bg-[#0d2a54] text-white rounded-lg py-1.5">Visit website</a>}
      </div>
    </div>
  )

  return (
    <div className="p-4 md:p-6 max-w-[1300px] mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-black">Supplier Directory — Namibia First</h1>
        <p className="text-sm text-slate-500">Embedded Namibian contacts + websites + online stores • If not found in Namibia, pulls SA suppliers automatically (§17 Level 3) • Verify before ordering</p>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3">
        <div className="grid md:grid-cols-4 gap-3">
          <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search 'PVC', 'electrical', 'plumbing', 'cement'" className="border border-slate-200 rounded-xl px-3 py-2.5 text-sm md:col-span-2" />
          <select value={category} onChange={e=>setCategory(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2.5 text-sm">
            <option value="">All categories</option>
            {cats.map(c=><option key={c} value={c}>{c.trim()}</option>)}
          </select>
          <select value={country} onChange={e=>setCountry(e.target.value as any)} className="border border-slate-200 rounded-xl px-3 py-2.5 text-sm">
            <option value="NA">🇳🇦 Namibia Only (with SA fallback)</option>
            <option value="SA">🇿🇦 South Africa Only</option>
            <option value="ALL">🌍 Namibia + SA</option>
          </select>
        </div>
        <div className="flex gap-2">
          <button onClick={search} disabled={loading} className="bg-[#0d2a54] text-white rounded-xl px-5 py-2.5 text-sm font-bold disabled:opacity-50">{loading?'Searching…':'Search directory'}</button>
          <button onClick={()=>{setQ(''); setCategory(''); setCountry('NA'); setTimeout(search,100)}} className="bg-white border border-slate-200 rounded-xl px-4 py-2.5 text-sm font-semibold">Clear</button>
          <span className="text-xs text-slate-500 self-center">{data?.total_results ?? 0} results • {data?.total_my ?? 0} my suppliers • Fallback {data?.fallback_used?'🇿🇦 SA pulled':'🇳🇦 Namibia'}</span>
        </div>
        {data?.fallback_used && <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-sm">⚠️ No Namibia match for "{data.query}" — pulled <b>South African suppliers</b> as fallback. Check freight to Windhoek.</div>}
        {data?.disclaimer && <div className="text-xs text-slate-500">{data.disclaimer}</div>}
      </div>

      {data?.online_stores && (
        <div className="bg-white border border-slate-200 rounded-2xl p-4">
          <h3 className="font-bold text-sm">Online Stores — Quick Access</h3>
          <div className="mt-3 flex flex-wrap gap-2">
            {data.online_stores.map((o:any)=><a key={o.url} href={o.url} target="_blank" rel="noreferrer" className="border border-slate-200 bg-slate-50 hover:bg-white rounded-full px-3 py-1.5 text-xs font-semibold">{o.name} ↗ <span className="text-slate-400">{o.country}</span></a>)}
          </div>
        </div>
      )}

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {(data?.results||[]).map((s:any,i:number)=><Card key={i} s={s} />)}
        {(data?.results||[]).length===0 && data && <div className="md:col-span-3 bg-white border border-dashed rounded-2xl p-8 text-center">
          <div className="font-semibold">No suppliers found for "{q}" in Namibia</div>
          <div className="text-sm text-slate-500 mt-1">Try SA fallback or check category. SA stores: Builders Warehouse, Leroy Merlin, Cashbuild SA, Takealot (delivery to Namibia via freight).</div>
          <div className="mt-3 flex justify-center gap-2"><a href="https://www.builders.co.za" target="_blank" rel="noreferrer" className="text-xs bg-white border border-slate-200 rounded-full px-3 py-1.5">Builders.co.za ↗</a><a href="https://leroymerlin.co.za" target="_blank" rel="noreferrer" className="text-xs bg-white border border-slate-200 rounded-full px-3 py-1.5">LeroyMerlin.co.za ↗</a></div>
        </div>}
      </div>

      {data?.my_suppliers?.length>0 && (
        <div className="bg-white border border-slate-200 rounded-2xl p-4">
          <h3 className="font-bold text-sm">My Suppliers ({data.my_suppliers.length}) — your saved contacts</h3>
          <div className="mt-3 grid md:grid-cols-2 lg:grid-cols-3 gap-4">
            {data.my_suppliers.map((s:any,i:number)=><Card key={'my'+i} s={s} />)}
          </div>
        </div>
      )}

      <div className="bg-slate-900 text-white rounded-2xl p-4 text-xs">
        <div className="font-bold">How it works (§17)</div>
        <div className="text-white/80 mt-1">Search → Namibia first → if 0 results, SA fallback auto-pulls. Every online price still requires: Source, URL, Date, Currency, Match confidence, Availability. Never invent prices (§18).</div>
      </div>
    </div>
  )
}

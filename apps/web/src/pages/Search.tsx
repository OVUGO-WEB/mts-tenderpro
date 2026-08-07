import { useState } from 'react'
import api from '../lib/api'
import { Link } from 'react-router-dom'

export default function Search(){
  const [q,setQ]=useState('PVC')
  const [res,setRes]=useState<any>(null)
  const [loading,setLoading]=useState(false)
  const doSearch=async()=>{
    setLoading(true)
    try{ const r=await api.get('/api/v1/search',{params:{q}}); setRes(r.data)}catch(e:any){alert(e.message)} finally{setLoading(false)}
  }
  return (
    <div className="p-4 md:p-6 max-w-[1000px] mx-auto space-y-6">
      <div><h1 className="text-2xl font-black">Universal Search (§54)</h1><p className="text-sm text-slate-500">Full-text + semantic (Postgres FTS now, OpenSearch later) • Tenders, BoQ, Suppliers, Quotes, Docs</p></div>
      <div className="bg-white border border-slate-200 rounded-2xl p-5">
        <div className="flex gap-2">
          <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search 'medical equipment', 'PVC pipe', 'NamWater'" className="flex-1 border border-slate-200 rounded-xl px-3 py-2.5 text-sm" />
          <button onClick={doSearch} disabled={loading} className="bg-[#0d2a54] text-white rounded-xl px-4 py-2.5 text-sm font-semibold disabled:opacity-50">{loading?'Searching…':'Search'}</button>
        </div>
        {res && (
          <div className="mt-4 space-y-4">
            <div><div className="text-xs font-bold tracking-widest text-slate-500">TENDERS ({res.tenders.length})</div><div className="mt-2 space-y-2">{res.tenders.map((t:any)=><Link key={t.id} to={`/tenders/${t.id}`} className="block border border-slate-200 rounded-xl p-3 hover:bg-slate-50"><div className="font-mono text-xs text-slate-500">{t.tender_number}</div><div className="font-bold text-sm">{t.title}</div><div className="text-xs text-slate-500">{t.entity} • {t.status}</div></Link>)}{res.tenders.length===0 && <div className="text-xs text-slate-500">No tenders</div>}</div></div>
            <div><div className="text-xs font-bold tracking-widest text-slate-500">BOQ ({res.boq.length})</div><div className="mt-2 space-y-1">{res.boq.map((b:any)=><div key={b.id} className="border border-slate-100 rounded-xl p-2 text-sm"><div className="font-medium">{b.description}</div><div className="text-xs text-slate-500">Qty {b.quantity} • NAD {b.price ?? '—'}</div></div>)}</div></div>
            <div className="grid md:grid-cols-2 gap-4">
              <div><div className="text-xs font-bold tracking-widest text-slate-500">SUPPLIERS ({res.suppliers.length})</div><div className="mt-2 space-y-1">{res.suppliers.map((s:any)=><div key={s.id} className="border border-slate-100 rounded-xl p-2 text-sm">{s.company} • {s.location}</div>)}</div></div>
              <div><div className="text-xs font-bold tracking-widest text-slate-500">QUOTES ({res.quotes.length})</div><div className="mt-2 space-y-1">{res.quotes.map((qq:any,i:number)=><div key={i} className="border border-slate-100 rounded-xl p-2 text-sm">{qq.product} • NAD {qq.price}</div>)}</div></div>
            </div>
            <div className="text-xs text-slate-500">{res.note}</div>
          </div>
        )}
      </div>
    </div>
  )
}

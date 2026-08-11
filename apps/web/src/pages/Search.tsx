import { useState, useEffect } from 'react'
import api from '../lib/api'
import { Link, useSearchParams } from 'react-router-dom'
import { Search as SearchIcon, FileText, Users, FileStack, Building2, History } from 'lucide-react'
import { useToast } from '../components/ToastProvider'

export default function Search(){
  const [params]=useSearchParams()
  const initial=params.get('q')||'PVC'
  const [q,setQ]=useState(initial)
  const [res,setRes]=useState<any>(null)
  const [loading,setLoading]=useState(false)
  const toast = useToast()
  const doSearch=async()=>{
    if(!q.trim()) return
    setLoading(true)
    try{ const r=await api.get('/api/v1/search',{params:{q}}); setRes(r.data)}catch(e:any){ toast(e.message, 'error') } finally{setLoading(false)}
  }
  useEffect(()=>{ if(initial) doSearch()},[])
  const Group=({title, count, icon:Icon, children}:{title:string,count:number,icon:any, children:React.ReactNode})=>(
    <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
      <div className="px-4 py-2.5 border-b border-slate-100 flex items-center justify-between bg-slate-50">
        <div className="flex items-center gap-2"><Icon size={14} className="text-slate-500" /><span className="text-xs font-bold tracking-widest text-slate-600">{title}</span></div>
        <span className="text-xs font-bold bg-white border border-slate-200 rounded-full px-2 py-0.5">{count} results</span>
      </div>
      <div className="p-3 space-y-2 max-h-[320px] overflow-auto">
        {children}
      </div>
    </div>
  )

  return (
    <div className="max-w-[1200px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Global Search</h1>
        <p className="text-sm text-slate-500 mt-1">Search tenders, suppliers, documents, BOQ items, companies, RFQs, historical prices — grouped (§32)</p>
      </div>

      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl p-3 flex gap-2">
          <div className="flex-1 flex items-center gap-2 border border-slate-200 rounded-xl px-3 py-2 bg-slate-50 focus-within:bg-white">
            <SearchIcon size={16} className="text-slate-400" />
            <input value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>e.key==='Enter'&&doSearch()} placeholder="Search tenders, suppliers, documents, BOQ items…" className="flex-1 bg-transparent outline-none text-sm placeholder:text-slate-400" />
            <span className="hidden md:inline-flex text-[11px] font-bold tracking-wide text-slate-400 border border-slate-200 bg-white rounded-md px-1.5 py-0.5">⌘K</span>
          </div>
          <button onClick={doSearch} disabled={loading} className="bg-navy-700 text-white rounded-xl px-5 py-2 text-sm font-bold disabled:opacity-50">{loading?'Searching…':'Search'}</button>
        </div>
      </div>

      {res ? (
        <div className="px-4 md:px-6 mt-4 space-y-4">
          <div className="text-xs text-slate-500">Query "{res.query}" • {res.tenders.length + res.boq.length + res.suppliers.length + res.quotes.length} total results</div>
          <div className="grid md:grid-cols-2 gap-4">
            <Group title="TENDERS" count={res.tenders.length} icon={FileText}>
              {res.tenders.map((t:any)=><Link key={t.id} to={`/tenders/${t.id}`} className="block border border-slate-200 rounded-xl p-3 hover:bg-slate-50 hover:border-slate-300"><div className="font-mono text-xs text-slate-500">{t.tender_number}</div><div className="font-bold text-sm leading-tight">{t.title}</div><div className="text-xs text-slate-500">{t.entity} • {t.status}</div></Link>)}
              {res.tenders.length===0 && <div className="text-xs text-slate-500 border border-dashed rounded-xl p-4 text-center">No tenders</div>}
            </Group>
            <Group title="SUPPLIERS" count={res.suppliers.length} icon={Users}>
              {res.suppliers.map((s:any)=><div key={s.id} className="border border-slate-200 rounded-xl p-3"><div className="font-bold text-sm">{s.company}</div><div className="text-xs text-slate-500">{s.location}</div></div>)}
              {res.suppliers.length===0 && <div className="text-xs text-slate-500 border border-dashed rounded-xl p-4 text-center">No suppliers</div>}
            </Group>
            <Group title="DOCUMENTS" count={0} icon={FileStack}>
              <div className="text-xs text-slate-500 border border-dashed rounded-xl p-4 text-center">Documents search via tender docs — open tender → Documents tab</div>
            </Group>
            <Group title="BOQ ITEMS" count={res.boq.length} icon={Building2}>
              {res.boq.map((b:any)=><div key={b.id} className="border border-slate-200 rounded-xl p-3"><div className="font-semibold text-sm">{b.description}</div><div className="text-xs text-slate-500">Qty {b.quantity} • NAD {b.price ?? '—'} • Tender {b.tender_id.slice(0,8)}</div></div>)}
              {res.boq.length===0 && <div className="text-xs text-slate-500 border border-dashed rounded-xl p-4 text-center">No BoQ items</div>}
            </Group>
          </div>
          <div className="grid md:grid-cols-2 gap-4">
            <Group title="HISTORICAL PRICES" count={res.quotes.length} icon={History}>
              {res.quotes.map((qq:any,i:number)=><div key={i} className="border border-slate-200 rounded-xl p-3 flex justify-between"><div><div className="font-semibold text-sm">{qq.product}</div><div className="text-xs text-slate-500">{qq.supplier.slice(0,8)}</div></div><span className="font-bold text-sm">NAD {qq.price}</span></div>)}
              {res.quotes.length===0 && <div className="text-xs text-slate-500 border border-dashed rounded-xl p-4 text-center">No historical prices — add supplier quotes</div>}
            </Group>
            <div className="bg-navy-700 text-white rounded-xl p-4">
              <div className="text-xs tracking-widest font-bold opacity-80">SEARCH TIP</div>
              <div className="text-sm mt-1">Use tender number for exact match, or product name for price history. Results grouped per §32 — tender similarity via <Link to="/analytics" className="underline">Analytics → Similar</Link></div>
              <div className="text-xs opacity-70 mt-2">{res.note}</div>
            </div>
          </div>
        </div>
      ) : (
        <div className="px-4 md:px-6 mt-4">
          <div className="bg-white border border-dashed border-slate-300 rounded-xl p-8 text-center">
            <div className="w-10 h-10 rounded-full bg-slate-100 grid place-items-center mx-auto"><SearchIcon size={18} className="text-slate-500" /></div>
            <div className="font-bold mt-3">Search anything</div>
            <div className="text-sm text-slate-500">Try "PVC", "medical equipment", "NamWater" — results grouped by type</div>
          </div>
        </div>
      )}

      <div className="h-6" />
    </div>
  )
}

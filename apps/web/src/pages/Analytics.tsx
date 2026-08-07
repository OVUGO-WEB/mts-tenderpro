import { useEffect, useState } from 'react'
import api from '../lib/api'

export default function Analytics(){
  const [overview,setOverview]=useState<any>(null)
  const [suppliers,setSuppliers]=useState<any>(null)
  const [q,setQ]=useState('PVC')
  const [pricing,setPricing]=useState<any>(null)

  const load=async()=>{
    const o=await api.get('/api/v1/analytics/overview'); setOverview(o.data)
    const s=await api.get('/api/v1/analytics/suppliers'); setSuppliers(s.data)
  }
  useEffect(()=>{load()},[])
  const searchPricing=async()=>{
    const r=await api.get('/api/v1/analytics/pricing/history',{params:{q}}); setPricing(r.data)
  }

  return (
    <div className="p-4 md:p-6 max-w-[1200px] mx-auto space-y-6">
      <div><h1 className="text-2xl font-black">Analytics & Intelligence (§41)</h1><p className="text-sm text-slate-500">Historical evidence — distinguishes evidence from prediction • Win patterns • Supplier performance • Price memory</p></div>

      <div className="grid md:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-2xl p-4"><div className="text-xs font-bold tracking-widest text-slate-500">TOTAL TENDERS</div><div className="text-2xl font-black mt-1">{overview?.total_tenders ?? '—'}</div><div className="text-xs text-slate-500 mt-1">Value NAD {overview?.total_value?.toLocaleString()}</div></div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4"><div className="text-xs font-bold tracking-widest text-slate-500">WIN RATE</div><div className="text-2xl font-black mt-1">{overview?.win_rate ?? 0}%</div><div className="text-xs text-slate-500 mt-1">{overview?.won} won / {overview?.submitted} submitted</div></div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4"><div className="text-xs font-bold tracking-widest text-slate-500">AVG VALUE</div><div className="text-2xl font-black mt-1">NAD {overview?.avg_value?.toFixed(0) ?? '—'}</div><div className="text-xs text-slate-500 mt-1">Per tender</div></div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4"><div className="text-xs font-bold tracking-widest text-slate-500">BY STATUS</div><div className="text-xs mt-1 space-y-1">{overview && Object.entries(overview.by_status).map(([k,v]:any)=><div key={k} className="flex justify-between"><span>{k}</span><b>{v as any}</b></div>)}</div></div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Top Procuring Entities</h3>
          <div className="mt-3 space-y-2">
            {overview && Object.entries(overview.by_entity).map(([e,c]:any)=><div key={e} className="flex justify-between text-sm border border-slate-100 rounded-xl p-2"><span>{e}</span><b>{c as any}</b></div>)}
            {(!overview || Object.keys(overview.by_entity).length===0) && <div className="text-sm text-slate-500">No entities yet</div>}
          </div>
          <div className="mt-3 text-xs text-slate-500">Repeat entities → build price memory + compliance templates per entity (§41)</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Supplier Performance</h3>
          <div className="mt-3 space-y-2 max-h-[300px] overflow-auto">
            {(suppliers?.suppliers||[]).map((s:any)=>(
              <div key={s.supplier_id} className="border border-slate-200 rounded-xl p-3 text-sm flex justify-between">
                <div><div className="font-bold">{s.company}</div><div className="text-xs text-slate-500">{s.location} • {s.quotes} quotes • avg NAD {s.avg_price?.toFixed(2) ?? '—'}</div></div>
                <span className={`text-xs font-bold px-2 py-1 rounded-full border h-fit ${s.reliability===5?'bg-emerald-50 border-emerald-200 text-emerald-700':'bg-slate-50'}`}>★{s.reliability ?? '—'} • {s.response ?? '—'}</span>
              </div>
            ))}
            {(suppliers?.suppliers||[]).length===0 && <div className="text-sm text-slate-500">No supplier quotes yet — add suppliers + quotes to see ranking</div>}
          </div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5">
        <h3 className="font-bold">Price Memory — Search History</h3>
        <div className="mt-3 flex gap-2">
          <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Product e.g. PVC pipe" className="border border-slate-200 rounded-xl px-3 py-2 text-sm flex-1" />
          <button onClick={searchPricing} className="bg-[#0d2a54] text-white rounded-xl px-4 py-2 text-sm font-semibold">Search history</button>
        </div>
        {pricing && (
          <div className="mt-3">
            <div className="text-sm">Avg NAD {pricing.avg_price?.toFixed(2) ?? '—'} • {pricing.count} records for "{pricing.query}"</div>
            <div className="mt-2 grid md:grid-cols-2 gap-2">
              {(pricing.trend||[]).map((t:any,i:number)=>(
                <div key={i} className="border border-slate-100 rounded-xl p-2 text-xs"><div className="font-semibold">{t.product}</div><div>NAD {t.price} • {t.date} • {t.supplier.slice(0,8)}</div></div>
              ))}
            </div>
            <div className="text-xs text-slate-500 mt-2">{pricing.note}</div>
          </div>
        )}
      </div>

      <div className="bg-[#0d2a54] text-white rounded-2xl p-5">
        <div className="font-bold">Learning Loop (§41)</div>
        <div className="text-sm text-white/80 mt-1">Unknown Item → Supplier Search → Verified Price → Price Memory → Future Tender Automatic Match • Every verified price stores Product/Normalized/Supplier/Price/Currency/VAT/Date/Spec/Qty/LeadTime/Confidence/VerifiedBy/Tender</div>
      </div>
    </div>
  )
}

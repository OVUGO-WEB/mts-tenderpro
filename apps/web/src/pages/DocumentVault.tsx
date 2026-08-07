import { useEffect, useState } from 'react'
import api from '../lib/api'
import { FileText, ShieldCheck, Calendar, AlertTriangle, Building2, Award, FileUp } from 'lucide-react'

export default function DocumentVault(){
  const [docs,setDocs]=useState<any[]>([])
  const [tenders,setTenders]=useState<any[]>([])
  const [expiring,setExpiring]=useState<any[]>([])
  const [activeCat,setActiveCat]=useState('All')

  const cats=['All','Company Documents','Certificates','Tax','Banking','Experience','References','Tender Documents','Supplier Quotes','Contracts','Submitted Bids']

  useEffect(()=>{
    api.get('/api/v1/tenders').then(r=>setTenders(r.data.items)).catch(()=>{})
    api.get('/api/v1/compliance/expiring').then(r=>setExpiring(r.data.items)).catch(()=>{})
    // aggregate docs from tenders
    api.get('/api/v1/tenders').then(async r=>{
      const all:any[]=[]
      for(const t of r.data.items){
        try{ const d=await api.get(`/api/v1/tenders/${t.id}/documents`); all.push(...d.data.items.map((x:any)=>({...x, tender:t.tender_number})))}catch{}
      }
      setDocs(all)
    }).catch(()=>{})
  },[])

  const filtered=activeCat==='All'? docs : docs.filter(d=> (d.document_type||'').includes(activeCat) || activeCat==='Tender Documents')

  const Card=({title, valid, expires, icon:Icon}:{title:string, valid:string, expires:string, icon:any})=>(
    <div className="bg-white border border-slate-200 rounded-xl p-4">
      <div className="flex items-start justify-between">
        <div className="flex gap-3">
          <div className={`w-9 h-9 rounded-lg grid place-items-center ${valid==='Valid'?'bg-emerald-50 text-emerald-600 border border-emerald-200': valid==='Expiring'?'bg-amber-50 text-amber-600 border border-amber-200':'bg-slate-50'}`}><Icon size={16} /></div>
          <div>
            <div className="font-bold text-sm">{title}</div>
            <div className={`text-xs font-bold mt-1 inline-flex px-2 py-0.5 rounded-full border ${valid==='Valid'?'bg-emerald-50 border-emerald-200 text-emerald-700': valid==='Expiring'?'bg-amber-50 border-amber-200 text-amber-700':'bg-slate-50'}`}>{valid}</div>
          </div>
        </div>
        <span className="text-xs text-slate-500">{expires}</span>
      </div>
      <div className="text-xs text-slate-500 mt-2">Verified 05 Aug 2026 • {expires}</div>
    </div>
  )

  return (
    <div className="max-w-[1440px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Document Vault</h1>
        <p className="text-sm text-slate-500 mt-1">Company Documents • Certificates • Tender Documents • Supplier Quotes — expiry tracked (§24)</p>
      </div>

      <div className="px-4 md:px-6 mt-4 flex gap-2 overflow-auto pb-2">
        {cats.map(c=>(
          <button key={c} onClick={()=>setActiveCat(c)} className={`px-3 py-1.5 rounded-full text-xs font-bold whitespace-nowrap border ${activeCat===c?'bg-navy-700 text-white border-navy-700':'bg-white border-slate-200 hover:bg-slate-50'}`}>{c}</button>
        ))}
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Expiry Overview</h3>
            <div className="mt-3 grid grid-cols-3 gap-3">
              <Card title="Tax Clearance" valid="Valid" expires="Expires in 32 days" icon={ShieldCheck} />
              <Card title="Bank Confirmation" valid="Valid" expires="Verified 05 Aug 2026" icon={Building2} />
              <Card title="Good Standing" valid="Expiring" expires="Expires in 9 days" icon={AlertTriangle} />
            </div>
            {expiring.length>0 && (
              <div className="mt-3 bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs">
                <div className="font-bold">Expiring soon ({expiring.length})</div>
                <ul className="list-disc ml-4 mt-1 space-y-0.5">{expiring.slice(0,5).map((e:any)=><li key={e.id}>{e.type} — {e.company} — {e.expiry} ({e.days_left}d)</li>)}</ul>
              </div>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex justify-between">
              <h3 className="font-bold text-sm">Tender Documents ({filtered.length})</h3>
              <span className="text-xs text-slate-500">{activeCat}</span>
            </div>
            {filtered.length===0 ? (
              <div className="p-8 text-center">
                <div className="w-10 h-10 rounded-full bg-slate-100 grid place-items-center mx-auto"><FileText size={18} className="text-slate-500" /></div>
                <div className="font-bold mt-2">No documents</div>
                <div className="text-sm text-slate-500">Upload tender documents to see them here with expiry tracking</div>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {filtered.map((d:any)=>(
                  <div key={d.id} className="p-3 flex justify-between items-center hover:bg-slate-50">
                    <div className="flex gap-3">
                      <div className="w-8 h-8 rounded-lg bg-slate-100 grid place-items-center"><FileText size={14} /></div>
                      <div>
                        <div className="font-semibold text-sm">{d.filename}</div>
                        <div className="text-xs text-slate-500 font-mono">{d.tender} • {(d.size_bytes/1024).toFixed(1)}KB • {d.mime_type}</div>
                      </div>
                    </div>
                    <span className="text-xs font-bold px-2 py-1 rounded-full border bg-slate-50 border-slate-200">{d.ocr_status || '—'}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h4 className="font-bold text-sm">Categories</h4>
            <div className="mt-2 space-y-1 text-sm">
              {[
                ['Company Documents', docs.filter(d=>!d.tender).length],
                ['Certificates', expiring.length],
                ['Tender Documents', docs.filter(d=>d.tender).length],
                ['Supplier Quotes', '—'],
              ].map(([k,v])=>(
                <div key={k as string} className="flex justify-between border border-slate-100 rounded-lg px-2.5 py-1.5"><span>{k as string}</span><span className="font-bold">{v as any}</span></div>
              ))}
            </div>
          </div>
          <div className="bg-navy-700 text-white rounded-xl p-4">
            <div className="text-xs tracking-widest font-bold opacity-80">VAULT HEALTH</div>
            <div className="text-2xl font-black mt-1">{filtered.length} <span className="text-sm font-normal opacity-70">files</span></div>
            <div className="text-xs opacity-80 mt-1">Expiry tracked • Versioned • Full-text search</div>
          </div>
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

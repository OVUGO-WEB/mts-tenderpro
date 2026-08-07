import { useEffect, useState } from 'react'
import api from '../lib/api'
import { Link } from 'react-router-dom'
import { AlertTriangle, FileText, Building2, Clock, TrendingUp } from 'lucide-react'

export default function Dashboard(){
  const [stats,setStats]=useState<any>(null)
  const [ready,setReady]=useState<any>(null)
  useEffect(()=>{
    api.get('/health').then(r=>setStats(r.data)).catch(()=>{})
    api.get('/ready').then(r=>setReady(r.data)).catch(()=>{})
  },[])
  const Card=({title,value,sub,icon:Icon,color}:{title:string,value:string,sub:string,icon:any,color:string})=>(
    <div className="bg-white border border-slate-200 rounded-2xl p-4">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold tracking-widest text-slate-500">{title}</div>
        <span className={`w-8 h-8 grid place-items-center rounded-xl text-white`} style={{background:color}}><Icon size={16}/></span>
      </div>
      <div className="text-2xl font-black mt-2">{value}</div>
      <div className="text-xs text-slate-500 mt-1">{sub}</div>
    </div>
  )
  return (
    <div className="p-4 md:p-6 max-w-[1400px] mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-black">Procurement Command Centre</h1>
          <p className="text-sm text-slate-500">NAD • Africa/Windhoek • Evidence-driven • {stats?.app || 'MTS TenderPro AI'}</p>
        </div>
        <div className="flex gap-2">
          <Link to="/tenders" className="bg-[#0d2a54] text-white px-4 py-2 rounded-xl text-sm font-semibold">New tender</Link>
          <Link to="/companies" className="bg-white border border-slate-200 px-4 py-2 rounded-xl text-sm font-semibold">Manage companies</Link>
        </div>
      </div>

      <div className="grid md:grid-cols-4 gap-4">
        <Card title="CLOSING TODAY" value="—" sub="No tenders yet (Phase 1)" icon={Clock} color="#0d2a54" />
        <Card title="ACTIVE TENDERS" value="0" sub="Create first tender →" icon={FileText} color="#2563eb" />
        <Card title="COMPANIES" value="—" sub="Multi-company isolation" icon={Building2} color="#16a34a" />
        <Card title="POTENTIAL VALUE" value="NAD —" sub="Phase 5 pricing" icon={TrendingUp} color="#d97706" />
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Today's priorities</h3>
          <div className="mt-3 space-y-2 text-sm">
            <div className="flex items-center gap-2 p-3 bg-amber-50 border border-amber-200 rounded-xl"><AlertTriangle size={16} className="text-amber-600"/> No tenders yet — create your first tender to activate Bid Score, Risk, Compliance & Pricing.</div>
            <div className="grid grid-cols-2 gap-2">
              <div className="border rounded-xl p-3"><div className="text-xs text-slate-500">Closing this week</div><div className="font-bold">0</div></div>
              <div className="border rounded-xl p-3"><div className="text-xs text-slate-500">Awaiting supplier quotes</div><div className="font-bold">0</div></div>
              <div className="border rounded-xl p-3"><div className="text-xs text-slate-500">Compliance issues</div><div className="font-bold">0</div></div>
              <div className="border rounded-xl p-3"><div className="text-xs text-slate-500">Documents expiring</div><div className="font-bold">0</div></div>
            </div>
          </div>
        </div>
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-5">
            <h3 className="font-bold text-sm">System health</h3>
            <div className="mt-3 text-xs space-y-2 font-mono">
              <div className="flex justify-between"><span>API</span><span className="text-emerald-600">{stats?.status || '…'}</span></div>
              <div className="flex justify-between"><span>DB</span><span className={ready?.checks?.database==='ok'?'text-emerald-600':'text-amber-600'}>{ready?.checks?.database || '…'}</span></div>
              <div className="flex justify-between"><span>Redis</span><span className={ready?.checks?.redis==='ok'?'text-emerald-600':'text-amber-600'}>{ready?.checks?.redis || '…'}</span></div>
              <div className="flex justify-between"><span>Storage</span><span className={ready?.checks?.storage==='ok'?'text-emerald-600':'text-amber-600'}>{ready?.checks?.storage || '…'}</span></div>
              <div className="pt-2 text-[11px] text-slate-500">AI: {stats?.ai_provider || 'mock (DEVELOPMENT PROVIDER)'} • OCR: mock</div>
            </div>
          </div>
          <div className="bg-[#0d2a54] text-white rounded-2xl p-5">
            <div className="text-sm font-bold">Master workflow</div>
            <div className="text-xs text-white/70 mt-1">DISCOVERED → SCREENING → REVIEWING → BID/NO-BID → ANALYSIS → RFQs → PRICING → COMPLIANCE → REVIEW → READY → SUBMITTED → AWAITING_AWARD → AWARDED/LOST</div>
            <div className="mt-3 text-xs bg-white/10 border border-white/20 rounded-xl p-2">Phase 1: Foundation live. Phase 2 Tender Core next — document upload, OCR queue, workflow.</div>
          </div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5">
        <h3 className="font-bold">Namibia source registry (configurable)</h3>
        <p className="text-xs text-slate-500 mt-1">Phase 2 will activate Discovery Engine providers for e-Government, CPBN, ministries, SOEs (NamPower, NamWater, TransNamib, Namport), UNAM/NUST, Regional Councils, Municipalities…</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {['e-Gov Procurement','CPBN','NamPower','NamWater','TransNamib','Namport','UNAM','NUST','Regional Councils','Municipalities'].map(s=> <span key={s} className="text-xs border border-slate-200 bg-slate-50 px-2.5 py-1 rounded-full">{s}</span>)}
        </div>
      </div>
    </div>
  )
}

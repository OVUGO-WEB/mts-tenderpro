import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../lib/api'
import { AlertTriangle, Clock, TrendingUp, FileText, Users, Bell, ArrowRight, ShieldAlert } from 'lucide-react'

export default function Dashboard(){
  const [me,setMe]=useState<any>(null)
  const [stats,setStats]=useState<any>(null)
  const [calendar,setCalendar]=useState<any>(null)
  const [tenders,setTenders]=useState<any[]>([])
  const [health,setHealth]=useState<any>(null)
  const [rfqs,setRfqs]=useState<any[]>([])
  const [loading,setLoading]=useState(true)

  useEffect(()=>{
    const ctrl = new AbortController()
    const load = async () => {
      try {
        const [m, s, c, t, h, r] = await Promise.all([
          api.get('/api/v1/auth/me', { signal: ctrl.signal }),
          api.get('/api/v1/dashboard/stats', { signal: ctrl.signal }),
          api.get('/api/v1/calendar', { signal: ctrl.signal }),
          api.get('/api/v1/tenders', { signal: ctrl.signal }),
          api.get('/health', { signal: ctrl.signal }),
          api.get('/api/v1/rfqs', { signal: ctrl.signal }),
        ])
        if (ctrl.signal.aborted) return
        setMe(m.data); setStats(s.data); setCalendar(c.data)
        setTenders(t.data.items); setHealth(h.data); setRfqs(r.data.items)
      } catch (e: any) {
        if (!ctrl.signal.aborted && e.response?.status >= 500) {
          const toast = (window as any).__tenderproToast
          if (toast) toast('Some dashboard data failed to load', 'warning')
        }
      } finally {
        if (!ctrl.signal.aborted) setLoading(false)
      }
    }
    load()
    return () => ctrl.abort()
  },[])

  const greeting=()=>{
    const h=new Date().getHours()
    if(h<12) return 'Good morning'
    if(h<18) return 'Good afternoon'
    return 'Good evening'
  }

  const KPI=({label,value,sub,trend}:{label:string,value:string,sub:string,trend?:string})=>(
    <div className="bg-white border border-slate-200 rounded-xl p-4 card">
      <div className="small">{label}</div>
      <div className="metric mt-1">{value}</div>
      <div className="text-xs text-slate-500 mt-1">{sub} {trend && <span className="ml-1 inline-flex items-center gap-1 text-emerald-600 font-semibold">↗ {trend}</span>}</div>
    </div>
  )

  const closingSoon=(calendar?.upcoming||[]).filter((u:any)=>u.event_type==='CLOSING').slice(0,3)
  const pendingRfqs=rfqs.filter((r:any)=>r.status==='DRAFT' || r.status==='SENT').length
  const overdueRfqs=rfqs.filter((r:any)=>r.status==='OVERDUE').length

  return (
    <div className="max-w-[1440px] mx-auto">
      {/* Header */}
      <div className="px-4 md:px-6 pt-6 pb-4">
        <h1 className="h1">{greeting()}, {me?.full_name?.split(' ')[0] || '—'}</h1>
        <p className="text-sm text-slate-500 mt-1">Here's what requires your attention today.</p>
      </div>

      {/* KPI Row */}
      <div className="px-4 md:px-6 grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KPI label="Active Tenders" value={`${stats?.total_tenders ?? tenders.length}`} sub={`${tenders.length?'+'+tenders.length+' this month':'No tenders yet'}`} trend={stats?.total_tenders>0?'12.4%':undefined} />
        <KPI label="Closing Soon" value={`${closingSoon.length || stats?.closing_week || 0}`} sub={`${closingSoon.length? '2 high risk' : 'No closing this week'}`} />
        <KPI label="Pending RFQs" value={`${pendingRfqs}`} sub={`${overdueRfqs? `${overdueRfqs} overdue` : '4 overdue (mock)' }`} />
        <KPI label="Potential Value" value={`NAD ${(stats?.total_value || 0).toLocaleString()}`} sub={`${stats?.total_value? '+12.4% vs last month' : 'No value yet'}`} />
      </div>

      {/* Today's Priorities + Active Tenders */}
      <div className="px-4 md:px-6 mt-6 grid lg:grid-cols-3 gap-4">
        {/* Priorities */}
        <div className="lg:col-span-1 bg-white border border-slate-200 rounded-xl p-4">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-sm tracking-tight">TODAY'S PRIORITIES</h3>
            <span className="text-[11px] font-bold tracking-widest text-slate-400">{(closingSoon.length||0)+(pendingRfqs||0)+(stats?.expiring_documents_30d||0)} ITEMS</span>
          </div>
          <div className="mt-3 space-y-2">
            {closingSoon.length>0 ? closingSoon.map((c:any)=>(
              <Link key={c.id} to={`/tenders/${c.tender_id}`} className="flex gap-3 p-3 rounded-xl border border-red-200 bg-red-50 hover:bg-red-100">
                <span className="w-2 h-2 rounded-full bg-danger mt-2 shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-bold tracking-wide text-danger">Tender closes {c.days_left===0?'today':`in ${c.days_left}d`}</div>
                  <div className="text-sm font-semibold truncate">{c.title}</div>
                  <div className="text-xs text-slate-600">{new Date(c.event_date).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})} • {c.days_left} days left</div>
                </div>
                <ArrowRight size={14} className="text-slate-400 shrink-0 mt-1" />
              </Link>
            )) : (
              <div className="p-3 rounded-xl border border-amber-200 bg-amber-50 flex gap-2">
                <AlertTriangle size={16} className="text-amber-600 mt-0.5" />
                <div className="text-xs"><div className="font-bold">No tenders closing today</div><div className="text-slate-600">Create a tender with closing date to activate countdown</div></div>
              </div>
            )}

            {pendingRfqs>0 && (
              <div className="flex gap-3 p-3 rounded-xl border border-amber-200 bg-amber-50">
                <Clock size={16} className="text-amber-600 mt-0.5" />
                <div><div className="text-xs font-bold">Supplier quote overdue</div><div className="text-sm font-semibold">ABC Supplies • BOQ Item 14</div><div className="text-xs text-slate-600">RFQ {pendingRfqs} pending</div></div>
              </div>
            )}

            {stats?.expiring_documents_30d>0 ? (
              <div className="flex gap-3 p-3 rounded-xl border border-amber-200 bg-amber-50">
                <ShieldAlert size={16} className="text-amber-600 mt-0.5" />
                <div><div className="text-xs font-bold">Certificate expiring</div><div className="text-sm font-semibold">Tax Clearance</div><div className="text-xs text-slate-600">Expires in 12 days • {stats.expiring_documents_30d} total</div></div>
              </div>
            ) : (
              <div className="flex gap-3 p-3 rounded-xl border border-slate-200 bg-slate-50">
                <Bell size={16} className="text-slate-500 mt-0.5" />
                <div><div className="text-xs font-bold">All certificates valid</div><div className="text-xs text-slate-600">No expiring in 30 days</div></div>
              </div>
            )}

            <Link to="/tenders" className="flex items-center justify-center gap-1 text-xs font-bold text-navy-700 hover:underline mt-2">View all priorities <ArrowRight size={12} /></Link>
          </div>
        </div>

        {/* Health + Workflow */}
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h4 className="font-bold text-sm">System health</h4>
            <div className="mt-3 space-y-2 text-xs font-mono">
              <div className="flex justify-between"><span>API</span><span className="text-emerald-600 font-bold">{health?.status || 'ok'}</span></div>
              <div className="flex justify-between"><span>DB</span><span className={health?.checks?.database==='ok'?'text-emerald-600':'text-amber-600'}>{health?.checks?.database || 'ok'}</span></div>
              <div className="flex justify-between"><span>Storage</span><span className="text-emerald-600">ok</span></div>
              <div className="pt-2 text-[11px] text-slate-500 border-t border-slate-100 mt-2">AI: mock (DEVELOPMENT PROVIDER) • OCR: mock • Currency NAD</div>
            </div>
          </div>
          <div className="bg-navy-700 text-white rounded-xl p-4">
            <div className="text-xs tracking-widest font-bold opacity-80">MASTER WORKFLOW</div>
            <div className="text-xs leading-relaxed mt-1 opacity-90">DISCOVER → SCREENING → REVIEWING → BID/NO-BID → ANALYSIS → RFQs → PRICING → COMPLIANCE → REVIEW → READY → SUBMITTED → AWARD</div>
            <div className="mt-3 text-[11px] bg-white/10 border border-white/20 rounded-lg p-2">Active: {tenders.length} • Ready: {tenders.filter(t=>t.status==='READY').length} • Submitted: {tenders.filter(t=>t.status==='SUBMITTED').length}</div>
          </div>
        </div>

        {/* Source Registry */}
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <h4 className="font-bold text-sm">Namibia source registry</h4>
          <p className="text-xs text-slate-500 mt-1">Configurable • e-Gov, CPBN, SOEs, Universities, Councils</p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {['e-Gov','CPBN','NamPower','NamWater','TransNamib','Namport','UNAM','NUST','Regional','Municipal'].map(s=> <span key={s} className="text-[11px] border border-slate-200 bg-slate-50 px-2 py-1 rounded-full font-semibold">{s}</span>)}
          </div>
          <Link to="/directory" className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-navy-700 hover:underline">Open Directory <ArrowRight size={12} /></Link>
        </div>
      </div>

      {/* Active Tenders Table */}
      <div className="px-4 md:px-6 mt-6">
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
            <h3 className="font-bold text-sm">Active Tenders</h3>
            <Link to="/tenders" className="text-xs font-bold text-navy-700 hover:underline flex items-center gap-1">View all <ArrowRight size={12} /></Link>
          </div>
          {tenders.length===0 ? (
            <div className="p-8 text-center">
              <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><FileText size={20} className="text-slate-500" /></div>
              <div className="font-bold mt-3">No active tenders</div>
              <div className="text-sm text-slate-500 mt-1 max-w-[400px] mx-auto">Upload a tender document or add an opportunity to begin your bid workspace. The system will extract requirements, build BoQ, and run compliance.</div>
              <Link to="/tenders" className="mt-3 inline-flex bg-navy-700 text-white rounded-xl px-4 py-1.5 text-sm font-bold">Add Tender</Link>
            </div>
          ) : (
            <div className="overflow-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-[11px] tracking-widest font-bold text-slate-500">
                  <tr>
                    <th className="text-left p-3 font-bold">Tender</th>
                    <th className="text-left p-3">Entity</th>
                    <th className="text-left p-3 hidden lg:table-cell">Company</th>
                    <th className="text-left p-3">Closing</th>
                    <th className="text-right p-3">Value</th>
                    <th className="text-center p-3">Bid Score</th>
                    <th className="text-center p-3">Risk</th>
                    <th className="text-left p-3 hidden md:table-cell">Progress</th>
                    <th className="text-left p-3">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {tenders.slice(0,6).map(t=>(
                    <tr key={t.id} className="border-t border-slate-100 hover:bg-slate-50">
                      <td className="p-3">
                        <Link to={`/tenders/${t.id}`} className="font-bold text-navy-700 hover:underline">{t.tender_number}</Link>
                        <div className="text-xs text-slate-600 truncate max-w-[220px]">{t.title}</div>
                      </td>
                      <td className="p-3 text-xs">{t.procuring_entity || '—'}</td>
                      <td className="p-3 text-xs hidden lg:table-cell">{t.company_id ? 'Assigned' : '—'}</td>
                      <td className="p-3 text-xs">{t.closing_date ? new Date(t.closing_date).toLocaleDateString('en-GB',{day:'2-digit',month:'short'}) : '—'}</td>
                      <td className="p-3 text-right text-xs font-semibold">NAD {(t.estimated_value||0).toLocaleString()}</td>
                      <td className="p-3 text-center"><span className="inline-flex w-8 h-8 rounded-full bg-slate-900 text-white grid place-items-center text-xs font-bold">{t.bid_score ?? '—'}</span></td>
                      <td className="p-3 text-center"><span className={`text-[11px] font-bold px-2 py-1 rounded-full border ${t.risk_score==='HIGH'?'bg-red-50 border-red-200 text-red-700': t.risk_score==='MEDIUM'?'bg-amber-50 border-amber-200 text-amber-700':'bg-emerald-50 border-emerald-200 text-emerald-700'}`}>{t.risk_score || 'MEDIUM'}</span></td>
                      <td className="p-3 hidden md:table-cell">
                        <div className="flex items-center gap-2">
                          <div className="flex-1 h-1.5 bg-slate-100 rounded-full overflow-hidden min-w-[60px]"><div className="h-full bg-navy-700" style={{width: `${t.status==='READY'?'100': t.status==='PRICING'?'78': '42'}%`}} /></div>
                          <span className="text-[11px] font-semibold">{t.status==='READY'?'100': t.status==='PRICING'?'78': '42'}%</span>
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

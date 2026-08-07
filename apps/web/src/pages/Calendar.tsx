import { useEffect, useState } from 'react'
import api from '../lib/api'

export default function Calendar(){
  const [data,setData]=useState<any>(null)
  const [loading,setLoading]=useState(true)
  const load=()=>{ api.get('/api/v1/calendar').then(r=>setData(r.data)).finally(()=>setLoading(false)) }
  useEffect(()=>{load()},[])
  if(loading) return <div className="p-6">Loading calendar…</div>
  const chip=(t:string)=>{
    if(t==='CLOSING') return 'bg-red-50 border-red-200 text-red-700'
    if(t==='EXPIRY') return 'bg-amber-50 border-amber-200 text-amber-700'
    return 'bg-slate-50 border-slate-200 text-slate-700'
  }
  return (
    <div className="p-4 md:p-6 max-w-[1000px] mx-auto space-y-6">
      <div><h1 className="text-2xl font-black">Calendar & Deadlines</h1><p className="text-sm text-slate-500">Africa/Windhoek • Countdowns • Site visits • Clarification • Expiry 90/60/30/14/7 (§38)</p></div>
      <div className="bg-white border border-slate-200 rounded-2xl p-5">
        <h3 className="font-bold">Upcoming ({data?.upcoming_total ?? 0}) — next 30 days</h3>
        <div className="mt-3 space-y-2">
          {(data?.upcoming||[]).length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No upcoming deadlines — create a tender with closing date to see countdown</div>}
          {(data?.upcoming||[]).map((e:any)=>(
            <div key={e.id+e.title} className="border border-slate-200 rounded-xl p-3 flex justify-between items-center">
              <div><div className="font-semibold text-sm">{e.title}</div><div className="text-xs text-slate-500">{new Date(e.event_date).toLocaleString('en-GB')} • {e.location || '—'}</div></div>
              <div className="text-right"><span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${chip(e.event_type)}`}>{e.event_type}</span><div className={`text-xs font-bold mt-1 ${e.days_left<=2?'text-red-600': e.days_left<=7?'text-amber-600':'text-slate-600'}`}>{e.days_left===0?'TODAY': e.days_left>0?`${e.days_left} DAYS LEFT`:`${Math.abs(e.days_left)} DAYS AGO`}</div></div>
            </div>
          ))}
        </div>
      </div>
      <div className="bg-white border border-slate-200 rounded-2xl p-5">
        <h3 className="font-bold">All events ({data?.total ?? 0})</h3>
        <div className="mt-3 space-y-2 max-h-[400px] overflow-auto pr-1">
          {(data?.all||[]).map((e:any)=>(
            <div key={e.id+e.title+'all'} className="border border-slate-100 rounded-xl p-3 flex justify-between text-sm">
              <span>{e.title}</span><span className="text-xs text-slate-500">{new Date(e.event_date).toLocaleDateString('en-GB')} • {e.event_type}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

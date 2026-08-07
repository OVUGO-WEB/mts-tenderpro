import { useEffect, useState } from 'react'
import api from '../lib/api'

type View='month'|'week'|'day'
export default function Calendar(){
  const [data,setData]=useState<any>(null)
  const [view,setView]=useState<View>('month')
  const [loading,setLoading]=useState(true)
  const [cursor,setCursor]=useState(new Date())
  const load=()=>{ api.get('/api/v1/calendar').then(r=>setData(r.data)).finally(()=>setLoading(false)) }
  useEffect(()=>{load()},[])
  if(loading) return <div className="p-6">Loading calendar…</div>

  const chip=(t:string)=>{
    if(t==='CLOSING') return 'bg-red-50 border-red-200 text-red-700'
    if(t==='EXPIRY') return 'bg-amber-50 border-amber-200 text-amber-700'
    if(t==='SITE_VISIT') return 'bg-blue-50 border-blue-200 text-blue-700'
    return 'bg-slate-50 border-slate-200 text-slate-700'
  }

  const monthStart=new Date(cursor.getFullYear(), cursor.getMonth(), 1)
  const monthEnd=new Date(cursor.getFullYear(), cursor.getMonth()+1, 0)
  const startDay=monthStart.getDay()
  const daysInMonth=monthEnd.getDate()
  const cells=[]
  for(let i=0;i<startDay;i++) cells.push(null)
  for(let d=1; d<=daysInMonth; d++) cells.push(new Date(cursor.getFullYear(), cursor.getMonth(), d))

  const eventsForDate=(date:Date)=>{
    const iso=date.toISOString().slice(0,10)
    return (data?.all||[]).filter((e:any)=> e.event_date.slice(0,10)===iso)
  }

  return (
    <div className="max-w-[1440px] mx-auto">
      <div className="px-4 md:px-6 pt-6 flex flex-wrap justify-between gap-3">
        <div>
          <h1 className="h1">Calendar</h1>
          <p className="text-sm text-slate-500 mt-1">Procurement calendar — closing, site visits, supplier deadlines, document expiry, submissions (§29)</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex border border-slate-200 rounded-xl overflow-hidden bg-white">
            {(['month','week','day'] as View[]).map(v=> <button key={v} onClick={()=>setView(v)} className={`px-3 py-1.5 text-xs font-bold capitalize ${view===v?'bg-navy-700 text-white':'bg-white hover:bg-slate-50'}`}>{v}</button>)}
          </div>
          <button onClick={()=>setCursor(new Date(cursor.getFullYear(), cursor.getMonth()-1, 1))} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-sm font-semibold">‹</button>
          <span className="text-sm font-bold min-w-[120px] text-center">{cursor.toLocaleDateString('en-GB',{month:'long', year:'numeric'})}</span>
          <button onClick={()=>setCursor(new Date(cursor.getFullYear(), cursor.getMonth()+1, 1))} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-sm font-semibold">›</button>
          <button onClick={()=>setCursor(new Date())} className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold">Today</button>
        </div>
      </div>

      {view==='month' && (
        <div className="px-4 md:px-6 mt-4">
          <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
            <div className="grid grid-cols-7 bg-slate-50 text-[11px] tracking-widest font-bold text-slate-500">
              {['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map(d=> <div key={d} className="p-2 text-center border-b border-slate-100">{d}</div>)}
            </div>
            <div className="grid grid-cols-7">
              {cells.map((date,i)=>{
                if(!date) return <div key={i} className="h-[110px] bg-slate-50/50 border-b border-r border-slate-100" />
                const evs=eventsForDate(date)
                const isToday=date.toDateString()===new Date().toDateString()
                return (
                  <div key={i} className={`h-[110px] border-b border-r border-slate-100 p-1.5 overflow-hidden ${isToday?'bg-navy-50':''}`}>
                    <div className={`text-xs font-bold w-6 h-6 grid place-items-center rounded-full ${isToday?'bg-navy-700 text-white':''}`}>{date.getDate()}</div>
                    <div className="mt-1 space-y-1">
                      {evs.slice(0,3).map((e:any)=>(
                        <div key={e.id+e.title} className={`text-[11px] truncate px-1.5 py-0.5 rounded-full border font-semibold ${chip(e.event_type)}`}>{e.title.slice(0,18)}</div>
                      ))}
                      {evs.length>3 && <div className="text-[11px] text-slate-500">+{evs.length-3} more</div>}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      )}

      {view==='week' && (
        <div className="px-4 md:px-6 mt-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Week view — Upcoming ({data?.upcoming_total ?? 0})</h3>
            <div className="mt-3 space-y-2">
              {(data?.upcoming||[]).slice(0,7).map((e:any)=>(
                <div key={e.id+e.title} className="border border-slate-200 rounded-xl p-3 flex justify-between items-center">
                  <div><div className="font-semibold text-sm">{e.title}</div><div className="text-xs text-slate-500">{new Date(e.event_date).toLocaleString('en-GB')} • {e.location || '—'}</div></div>
                  <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${chip(e.event_type)}`}>{e.event_type}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {view==='day' && (
        <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Today — {new Date().toLocaleDateString('en-GB',{weekday:'long', day:'2-digit', month:'long'})}</h3>
            <div className="mt-3 space-y-2">
              {(data?.upcoming||[]).filter((e:any)=> e.event_date.slice(0,10)===new Date().toISOString().slice(0,10)).map((e:any)=>(
                <div key={e.id} className="border border-slate-200 rounded-xl p-3">
                  <div className="font-semibold text-sm">{e.title}</div>
                  <div className="text-xs text-slate-500">{new Date(e.event_date).toLocaleTimeString('en-GB')} • {e.event_type}</div>
                </div>
              ))}
              {(data?.upcoming||[]).filter((e:any)=> e.event_date.slice(0,10)===new Date().toISOString().slice(0,10)).length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No events today — enjoy</div>}
            </div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h4 className="font-bold text-sm">All events ({data?.total ?? 0})</h4>
            <div className="mt-3 space-y-1 max-h-[400px] overflow-auto">
              {(data?.all||[]).slice(0,20).map((e:any)=>(
                <div key={e.id+e.title+'list'} className="border border-slate-100 rounded-xl p-2 flex justify-between text-xs">
                  <span className="truncate">{e.title}</span><span className="text-slate-500 ml-2 shrink-0">{new Date(e.event_date).toLocaleDateString('en-GB')}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="h-6" />
    </div>
  )
}

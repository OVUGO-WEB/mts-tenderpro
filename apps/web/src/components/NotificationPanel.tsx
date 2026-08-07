import { useEffect, useState } from 'react'
import api from '../lib/api'
import { X, Bell, AlertTriangle, FileText, Users, ShieldAlert } from 'lucide-react'

export default function NotificationPanel({open, onClose}:{open:boolean, onClose:()=>void}){
  const [items,setItems]=useState<any[]>([])
  const [filter,setFilter]=useState('All')
  const load=async()=>{
    const r=await api.get('/api/v1/notifications')
    setItems(r.data.items)
    // also add synthetic from calendar
    try{
      const c=await api.get('/api/v1/calendar')
      const synth=c.data.upcoming.slice(0,3).map((e:any)=>({id:e.id, type:'Tender Deadlines', title:e.title, message: `${e.days_left} days left • ${new Date(e.event_date).toLocaleDateString()}`, is_read:false}))
      setItems((prev:any)=>[...synth, ...prev])
    }catch{}
  }
  useEffect(()=>{ if(open) load()},[open])
  if(!open) return null

  const cats=['All','Critical','Tender Deadlines','Supplier Responses','Compliance','Documents']
  const filtered=filter==='All'? items : items.filter(i=> i.type===filter || (filter==='Critical' && i.type==='Tender Deadlines'))

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-black/20" onClick={onClose} />
      <div className="relative w-[380px] bg-white border-l border-slate-200 shadow-xl flex flex-col">
        <div className="p-4 border-b border-slate-200 flex justify-between items-center">
          <h3 className="font-black">Notifications</h3>
          <button onClick={onClose} className="w-7 h-7 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50"><X size={14} /></button>
        </div>
        <div className="p-3 flex gap-1.5 overflow-auto">
          {cats.map(c=> <button key={c} onClick={()=>setFilter(c)} className={`px-2.5 py-1 rounded-full text-xs font-bold whitespace-nowrap border ${filter===c?'bg-navy-700 text-white border-navy-700':'bg-white border-slate-200'}`}>{c}</button>)}
        </div>
        <div className="flex-1 overflow-auto p-3 space-y-2">
          {filtered.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No notifications — all caught up ✓</div>}
          {filtered.map((n:any)=>(
            <div key={n.id} className="border border-slate-200 rounded-xl p-3 hover:bg-slate-50">
              <div className="flex gap-2">
                <div className={`w-7 h-7 rounded-full grid place-items-center shrink-0 ${n.type==='Tender Deadlines'?'bg-red-50 text-red-600 border border-red-200': n.type==='Compliance'?'bg-amber-50 text-amber-600 border border-amber-200':'bg-slate-50'}`}>
                  {n.type==='Tender Deadlines'? <AlertTriangle size={14} /> : n.type==='Compliance'? <ShieldAlert size={14} /> : <Bell size={14} />}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="font-bold text-sm leading-tight">{n.title}</div>
                  <div className="text-xs text-slate-600 mt-0.5 truncate">{n.message || '—'}</div>
                  <div className="text-[11px] text-slate-400 mt-1">{n.type} • {new Date(n.created_at || Date.now()).toLocaleString('en-GB')}</div>
                </div>
                {!n.is_read && <span className="w-2 h-2 rounded-full bg-navy-700 mt-1 shrink-0" />}
              </div>
              <div className="mt-2 flex gap-2">
                <button className="text-xs font-bold text-navy-700 hover:underline">Open</button>
                <button className="text-xs text-slate-500 hover:underline">Dismiss</button>
              </div>
            </div>
          ))}
        </div>
        <div className="p-3 border-t border-slate-200 flex gap-2">
          <button onClick={async()=>{ for(const n of items) if(!n.is_read) try{ await api.post(`/api/v1/notifications/${n.id}/read`)}catch{}; load()}} className="flex-1 border border-slate-200 bg-white rounded-xl py-2 text-xs font-bold">Mark all read</button>
          <button className="flex-1 bg-navy-700 text-white rounded-xl py-2 text-xs font-bold">Preferences</button>
        </div>
      </div>
    </div>
  )
}

import { useEffect, useState } from 'react'
import api from '../lib/api'
import { X, Bell, AlertTriangle, FileText, Users, ShieldAlert, Search, Zap, TrendingUp } from 'lucide-react'

export default function NotificationPanel({open, onClose}:{open:boolean, onClose:()=>void}){
  const [items,setItems]=useState<any[]>([])
  const [unreadCount,setUnreadCount]=useState(0)
  const [filter,setFilter]=useState('All')
  const [loading,setLoading]=use useState(false)

  const load=async()=>{
    setLoading(true)
    try{
      const r=await api.get('/api/v1/notifications')
      setItems(r.data.items || [])
      setUnreadCount(r.data.unread_count || 0)
    }catch{
      // Fallback to empty
      setItems([])
    }
    setLoading(false)
  }

  useEffect(()=>{ if(open) load()},[open])
  if(!open) return null

  const cats=['All','Discovery','Compliance','System','Critical']
  const filtered=filter==='All'? items :
    filter==='Critical' ? items.filter(i=> i.priority==='urgent' || i.priority==='high') :
    filter==='Discovery' ? items.filter(i=> i.kind==='discovery_match') :
    filter==='Compliance' ? items.filter(i=> i.kind==='compliance') :
    items.filter(i=> i.source==='system' || i.kind==='system')

  const kindIcon = (n:any) => {
    if(n.kind==='discovery_match'){
      const score = n.payload?.score || 0
      if(score >= 0.85) return <Zap size={14} />
      if(n.priority==='urgent') return <TrendingUp size={14} />
      return <Search size={14} />
    }
    if(n.kind==='compliance') return <ShieldAlert size={14} />
    if(n.priority==='urgent' || n.priority==='high') return <AlertTriangle size={14} />
    return <Bell size={14} />
  }

  const kindColor = (n:any) => {
    if(n.kind==='discovery_match'){
      const score = n.payload?.score || 0
      if(score >= 0.85) return 'bg-green-50 text-green-700 border-green-200'
      if(n.priority==='urgent') return 'bg-red-50 text-red-600 border-red-200'
      return 'bg-blue-50 text-blue-600 border-blue-200'
    }
    if(n.kind==='compliance') return 'bg-amber-50 text-amber-600 border-amber-200'
    if(n.priority==='urgent') return 'bg-red-50 text-red-600 border-red-200'
    return 'bg-slate-50 text-slate-600 border-slate-200'
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-black/20" onClick={onClose} />
      <div className="relative w-[400px] bg-white border-l border-slate-200 shadow-xl flex flex-col h-full">
        <div className="p-4 border-b border-slate-200 flex justify-between items-center">
          <div>
            <h3 className="font-black">Notifications</h3>
            {unreadCount > 0 && <span className="text-xs text-slate-500">{unreadCount} unread</span>}
          </div>
          <button onClick={onClose} className="w-7 h-7 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50"><X size={14} /></button>
        </div>
        <div className="p-3 flex gap-1.5 overflow-auto">
          {cats.map(c=> <button key={c} onClick={()=>setFilter(c)} className={`px-2.5 py-1 rounded-full text-xs font-bold whitespace-nowrap border ${filter===c?'bg-navy-700 text-white border-navy-700':'bg-white border-slate-200'}`}>{c}</button>)}
        </div>
        <div className="flex-1 overflow-auto p-3 space-y-2">
          {loading && <div className="text-sm text-slate-500 text-center py-4">Loading...</div>}
          {!loading && filtered.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No notifications — all caught up ✓<br/><span className="text-xs">Discovery runs every 6 hours</span></div>}
          {filtered.map((n:any)=>(
            <div key={n.id} className={`border rounded-xl p-3 hover:bg-slate-50 ${n.is_read?'border-slate-200':'border-navy-700 bg-navy-50/30'}`}>
              <div className="flex gap-2">
                <div className={`w-8 h-8 rounded-full grid place-items-center shrink-0 border ${kindColor(n)}`}>
                  {kindIcon(n)}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="font-bold text-sm leading-tight">{n.title}</div>
                  {n.body && <div className="text-xs text-slate-600 mt-0.5 whitespace-pre-line">{n.body}</div>}
                  <div className="text-[11px] text-slate-400 mt-1 flex gap-2">
                    <span>{n.source}</span>
                    <span>•</span>
                    <span>{n.priority}</span>
                    {n.payload?.score && <><span>•</span><span>{(n.payload.score * 100).toFixed(0)}% match</span></>}
                    <span>•</span>
                    <span>{new Date(n.created_at || Date.now()).toLocaleString('en-GB')}</span>
                  </div>
                </div>
                {!n.is_read && <span className="w-2 h-2 rounded-full bg-navy-700 mt-1 shrink-0" />}
              </div>
              <div className="mt-2 flex gap-2">
                {n.link && <button onClick={()=>{ window.location.href = n.link; onClose() }} className="text-xs font-bold text-navy-700 hover:underline">Open</button>}
                <button onClick={async()=>{ await api.post(`/api/v1/notifications/${n.id}/read`).catch(()=>{}); load()}} className="text-xs text-slate-500 hover:underline">Mark read</button>
                {n.kind==='discovery_match' && n.link && (
                  <button onClick={()=>{ window.location.href = `/discovery?import=${n.payload?.tender_id||''}`; onClose() }} className="text-xs font-bold text-green-600 hover:underline">Import to Pipeline</button>
                )}
              </div>
            </div>
          ))}
        </div>
        <div className="p-3 border-t border-slate-200 flex gap-2">
          <button onClick={async()=>{ await api.post('/api/v1/notifications/read-all').catch(()=>{}); load()}} className="flex-1 border border-slate-200 bg-white rounded-xl py-2 text-xs font-bold">Mark all read</button>
          <button onClick={()=> window.location.href = '/notifications'} className="flex-1 bg-navy-700 text-white rounded-xl py-2 text-xs font-bold">Preferences</button>
        </div>
      </div>
    </div>
  )
}

export function NotificationBadge({ onClick }: { onClick: () => void }) {
  const [count, setCount] = useState(0)
  useEffect(() => {
    const load = async () => {
      try {
        const r = await api.get('/api/v1/notifications/unread-count')
        setCount(r.data.unread_count || 0)
      } catch {}
    }
    load()
    const interval = setInterval(load, 60000)
    return () => clearInterval(interval)
  }, [])
  return (
    <button onClick={onClick} className="relative w-9 h-9 grid place-items-center rounded-xl hover:bg-slate-100">
      <Bell size={18} />
      {count > 0 && (
        <span className="absolute -top-0.5 -right-0.5 w-4 h-4 rounded-full bg-red-500 text-white text-[10px] font-bold grid place-items-center">
          {count > 9 ? '9+' : count}
        </span>
      )}
    </button>
  )
}

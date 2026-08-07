import { useEffect, useState } from 'react'
import { Search, Bell, HelpCircle, Sparkles, ChevronDown, Command, Moon, Sun } from 'lucide-react'
import api from '../lib/api'
import { useNavigate } from 'react-router-dom'
import NotificationPanel from './NotificationPanel'

export default function TopBar(){
  const [q,setQ]=useState('')
  const [companies,setCompanies]=useState<any[]>([])
  const [activeCompany,setActiveCompany]=useState<any>(null)
  const [me,setMe]=useState<any>(null)
  const [notifCount,setNotifCount]=useState(3)
  const [notifOpen,setNotifOpen]=useState(false)
  const [dark,setDark]=useState(false)
  const nav=useNavigate()
  useEffect(()=>{
    const saved=localStorage.getItem('theme')==='dark'
    setDark(saved)
    if(saved) document.documentElement.classList.add('dark')
  },[])

  useEffect(()=>{
    api.get('/api/v1/auth/me').then(r=>setMe(r.data)).catch(()=>{})
    api.get('/api/v1/companies').then(r=>{
      setCompanies(r.data.items)
      const saved=localStorage.getItem('active_company')
      if(saved){
        const found=r.data.items.find((c:any)=>c.id===saved)
        if(found) setActiveCompany(found)
        else if(r.data.items[0]) setActiveCompany(r.data.items[0])
      } else if(r.data.items[0]) setActiveCompany(r.data.items[0])
    }).catch(()=>{})
    // notifications mock — closing + expiring
    api.get('/api/v1/calendar').then(r=>{
      const upcoming=r.data.upcoming?.length||0
      setNotifCount(Math.min(upcoming+2, 9))
    }).catch(()=>{})
  },[])

  const switchCompany=(c:any)=>{
    setActiveCompany(c)
    localStorage.setItem('active_company', c.id)
    window.dispatchEvent(new Event('company-change'))
  }

  const onSearch=(e:React.FormEvent)=>{
    e.preventDefault()
    if(q.trim()) nav(`/search?q=${encodeURIComponent(q)}`)
  }

  useEffect(()=>{
    const h=(e:KeyboardEvent)=>{ if((e.metaKey||e.ctrlKey) && e.key.toLowerCase()==='k'){ e.preventDefault(); document.getElementById('global-search')?.focus() } }
    window.addEventListener('keydown', h); return()=>window.removeEventListener('keydown',h)
  },[])

  return (
    <header className="h-[56px] bg-white border-b border-slate-200 flex items-center gap-4 px-4 sticky top-0 z-30 shadow-topbar">
      <div className="flex items-center gap-3 min-w-[220px]">
        <div className="w-8 h-8 rounded-lg bg-navy-700 grid place-items-center text-white font-black text-[13px]">M</div>
        <div className="hidden lg:block">
          <div className="font-black text-[13px] tracking-tight leading-none">MTS TenderPro</div>
          <div className="text-[10px] tracking-[0.14em] font-bold text-slate-500">NAMIBIA • PRIVATE</div>
        </div>
      </div>

      <form onSubmit={onSearch} className="flex-1 max-w-[640px] hidden md:flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 focus-within:bg-white focus-within:border-slate-300 focus-within:shadow-sm">
        <Search size={16} className="text-slate-400" />
        <input id="global-search" value={q} onChange={e=>setQ(e.target.value)} placeholder="Search tenders, suppliers, documents, BOQ items…" className="flex-1 bg-transparent outline-none text-sm placeholder:text-slate-400" />
        <span className="hidden lg:inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 border border-slate-200 bg-white rounded-md px-1.5 py-0.5"><Command size={12} />K</span>
      </form>

      <div className="flex items-center gap-2 ml-auto">
        {/* Company Selector */}
        <div className="hidden lg:flex items-center gap-2 border border-slate-200 rounded-xl px-3 py-1.5 bg-white">
          <div className="text-left">
            <div className="text-[10px] tracking-widest font-bold text-slate-500 leading-none">ACTIVE COMPANY</div>
            <div className="text-sm font-bold leading-none mt-0.5 max-w-[160px] truncate">{activeCompany?.registered_name || 'Select company'}</div>
          </div>
          <div className="relative">
            <select value={activeCompany?.id || ''} onChange={e=>{ const c=companies.find(x=>x.id===e.target.value); if(c) switchCompany(c)}} className="absolute inset-0 opacity-0 cursor-pointer">
              {companies.map(c=><option key={c.id} value={c.id}>{c.registered_name}</option>)}
            </select>
            <ChevronDown size={16} className="text-slate-400" />
          </div>
        </div>

        <button onClick={()=>nav('/assistant')} className="hidden md:inline-flex items-center gap-1.5 bg-navy-700 text-white rounded-xl px-3 py-1.5 text-sm font-bold hover:bg-navy-800">
          <Sparkles size={14} /> Ask TenderPro AI
        </button>

        <button onClick={()=>{ const next=!dark; setDark(next); localStorage.setItem('theme', next?'dark':'light'); document.documentElement.classList.toggle('dark', next)}} className="w-8 h-8 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50">
          {dark? <Sun size={14} /> : <Moon size={14} />}
        </button>
        <button onClick={()=>setNotifOpen(true)} className="relative w-8 h-8 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50">
          <Bell size={16} className="text-slate-600" />
          {notifCount>0 && <span className="absolute -top-1 -right-1 bg-danger text-white text-[10px] font-bold min-w-[16px] h-4 grid place-items-center rounded-full px-1">{notifCount}</span>}
        </button>

        <button className="w-8 h-8 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50 hidden md:grid">
          <HelpCircle size={16} className="text-slate-600" />
        </button>

        <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
          <div className="hidden md:block text-right">
            <div className="text-xs font-bold leading-none">{me?.full_name || '—'}</div>
            <div className="text-[11px] text-slate-500 leading-none">{me?.role || ''}</div>
          </div>
          <div className="w-8 h-8 rounded-full bg-slate-900 text-white grid place-items-center text-xs font-black">{(me?.full_name || 'M').slice(0,1).toUpperCase()}</div>
        </div>
      </div>
      <NotificationPanel open={notifOpen} onClose={()=>setNotifOpen(false)} />
    </header>
  )
}

import { useEffect, useState } from 'react'
import { Search, HelpCircle, Sparkles, ChevronDown, Command, Moon, Sun, Menu, X } from 'lucide-react'
import api from '../lib/api'
import { useNavigate } from 'react-router-dom'
import NotificationPanel, { NotificationBadge } from './NotificationPanel'
import { openCommandPalette } from './CommandPalette'

export default function TopBar({ onMenuToggle }: { onMenuToggle?: () => void }){
  const [companies,setCompanies]=useState<any[]>([])
  const [activeCompany,setActiveCompany]=useState<any>(null)
  const [me,setMe]=useState<any>(null)
  const [notifOpen,setNotifOpen]=useState(false)
  const [dark,setDark]=useState(false)
  const [showCompanyMenu,setShowCompanyMenu]=useState(false)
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
  },[])

  const switchCompany=(c:any)=>{
    setActiveCompany(c)
    localStorage.setItem('active_company', c.id)
    window.dispatchEvent(new Event('company-change'))
    setShowCompanyMenu(false)
  }

  return (
    <header className="h-[56px] bg-white/95 backdrop-blur-sm border-b border-slate-200 flex items-center gap-3 px-3 md:px-4 sticky top-0 z-30">
      {/* Mobile menu toggle */}
      <button onClick={onMenuToggle} className="lg:hidden w-9 h-9 grid place-items-center rounded-xl hover:bg-slate-100">
        <Menu size={18} />
      </button>

      {/* Logo */}
      <div className="flex items-center gap-2.5 min-w-[180px]">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-navy-700 to-navy-900 grid place-items-center text-white font-black text-[13px] shadow-sm">M</div>
        <div className="hidden sm:block">
          <div className="font-black text-[13px] tracking-tight leading-none">MTS TenderPro</div>
          <div className="text-[10px] tracking-[0.14em] font-bold text-slate-500">NAMIBIA • PRIVATE</div>
        </div>
      </div>

      {/* Search bar */}
      <button id="global-search" type="button" onClick={openCommandPalette} className="flex-1 max-w-[540px] hidden md:flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-left hover:bg-white hover:border-slate-300 hover:shadow-sm transition-all">
        <Search size={16} className="text-slate-400" />
        <span className="flex-1 text-sm text-slate-400">Search tenders, suppliers, documents…</span>
        <span className="hidden lg:inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 border border-slate-200 bg-white rounded-md px-1.5 py-0.5"><Command size={12} />K</span>
      </button>

      {/* Mobile search */}
      <button onClick={openCommandPalette} className="md:hidden w-9 h-9 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50">
        <Search size={16} className="text-slate-600" />
      </button>

      {/* Right side actions */}
      <div className="flex items-center gap-1.5 ml-auto">
        {/* Company Selector - Desktop */}
        <div className="hidden xl:flex items-center gap-2 border border-slate-200 rounded-xl px-2.5 py-1.5 bg-white relative">
          <div className="text-left min-w-[120px]">
            <div className="text-[10px] tracking-widest font-bold text-slate-500 leading-none">ACTIVE COMPANY</div>
            <div className="text-sm font-bold leading-none mt-0.5 truncate max-w-[150px]">{activeCompany?.registered_name || 'Select'}</div>
          </div>
          <div className="relative">
            <select value={activeCompany?.id || ''} onChange={e=>{ const c=companies.find(x=>x.id===e.target.value); if(c) switchCompany(c)}} className="absolute inset-0 opacity-0 cursor-pointer w-full">
              {companies.map(c=><option key={c.id} value={c.id}>{c.registered_name}</option>)}
            </select>
            <ChevronDown size={14} className="text-slate-400" />
          </div>
        </div>

        {/* Mobile company selector */}
        <div className="xl:hidden relative">
          <button onClick={() => setShowCompanyMenu(!showCompanyMenu)} className="w-9 h-9 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50">
            <ChevronDown size={14} />
          </button>
          {showCompanyMenu && (
            <div className="absolute right-0 top-full mt-1 w-64 bg-white border border-slate-200 rounded-xl shadow-lg z-50 p-2">
              <div className="text-[10px] font-bold text-slate-400 px-2 py-1">SELECT COMPANY</div>
              {companies.map(c => (
                <button key={c.id} onClick={() => switchCompany(c)} className={`w-full text-left px-2 py-1.5 rounded-lg text-sm ${c.id === activeCompany?.id ? 'bg-navy-700 text-white' : 'hover:bg-slate-50'}`}>
                  {c.registered_name}
                </button>
              ))}
            </div>
          )}
        </div>

        <button onClick={()=>nav('/assistant')} className="hidden md:inline-flex items-center gap-1.5 bg-gradient-to-r from-navy-700 to-navy-800 text-white rounded-xl px-3 py-1.5 text-sm font-bold hover:shadow-md transition-all">
          <Sparkles size={14} /> Ask AI
        </button>

        <button onClick={()=>{ const next=!dark; setDark(next); localStorage.setItem('theme', next?'dark':'light'); document.documentElement.classList.toggle('dark', next)}} className="w-9 h-9 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50">
          {dark? <Sun size={14} /> : <Moon size={14} />}
        </button>

        <NotificationBadge onClick={()=>setNotifOpen(true)} />

        <button className="w-9 h-9 grid place-items-center border border-slate-200 rounded-xl bg-white hover:bg-slate-50 hidden lg:grid">
          <HelpCircle size={15} className="text-slate-600" />
        </button>

        {/* User avatar */}
        <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
          <div className="hidden lg:block text-right">
            <div className="text-xs font-bold leading-none">{me?.full_name || '—'}</div>
            <div className="text-[11px] text-slate-500 leading-none mt-0.5">{me?.role || ''}</div>
          </div>
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-navy-700 to-slate-900 text-white grid place-items-center text-xs font-black">
            {(me?.full_name || 'M').slice(0,1).toUpperCase()}
          </div>
        </div>
      </div>
      <NotificationPanel open={notifOpen} onClose={()=>setNotifOpen(false)} />
    </header>
  )
}

import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { LayoutDashboard, Building2, FileText, LogOut, ShieldCheck, Users, CalendarDays, BarChart3, Bot, Award, Search, BookOpen } from 'lucide-react'
import { useEffect, useState } from 'react'
import api from '../lib/api'

export default function Layout(){
  const nav = useNavigate()
  const [me, setMe] = useState<any>(null)
  useEffect(()=>{ api.get('/api/v1/auth/me').then(r=>setMe(r.data)).catch(()=>{}) },[])
  const logout = ()=>{ localStorage.removeItem('tenderpro_token'); nav('/login') }
  const link = (to:string, label:string, Icon:any) => (
    <NavLink to={to} className={({isActive})=>`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium ${isActive?'bg-[#0d2a54] text-white':'text-slate-600 hover:bg-slate-100'}`}>
      <Icon size={16} /> {label}
    </NavLink>
  )
  return (
    <div className="min-h-screen flex">
      <aside className="w-[260px] bg-white border-r border-slate-200 hidden md:flex flex-col">
        <div className="p-5 border-b border-slate-100">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[#0d2a54] grid place-items-center text-white font-black">M</div>
            <div>
              <div className="font-bold leading-none">MTS TenderPro</div>
              <div className="text-[11px] tracking-widest text-slate-500 font-semibold">NAMIBIA • NAD</div>
            </div>
          </div>
          <div className="mt-3 inline-flex items-center gap-1.5 text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-1 rounded-full"><ShieldCheck size={12}/> Private Edition</div>
        </div>
        <nav className="p-3 space-y-1 flex-1">
          {link("/", "Dashboard", LayoutDashboard)}
          {link("/tenders", "Tenders", FileText)}
          {link("/companies", "Companies", Building2)}
          {link("/suppliers", "Suppliers", Users)}
          {link("/calendar", "Calendar", CalendarDays)}
          {link("/analytics", "Analytics", BarChart3)}
          {link("/assistant", "Assistant", Bot)}
          {link("/directory", "Directory", BookOpen)}
          {link("/awards", "Awards", Award)}
          {link("/search", "Search", Search)}
        </nav>
        <div className="p-3 border-t border-slate-100">
          <div className="text-xs text-slate-500 truncate">{me?.email || ''}</div>
          <div className="text-xs font-semibold">{me?.full_name || ''} <span className="text-slate-400 font-normal">• {me?.role}</span></div>
          <button onClick={logout} className="mt-2 w-full flex items-center gap-2 text-sm px-3 py-2 rounded-lg hover:bg-slate-100"><LogOut size={16}/> Sign out</button>
          <div className="mt-3 text-[10px] text-slate-400 leading-tight">Africa/Windhoek • Evidence-driven • Audit-ready • Never invent prices</div>
        </div>
      </aside>
      <main className="flex-1 bg-slate-50">
        <div className="md:hidden flex items-center justify-between p-3 bg-white border-b">
          <div className="font-bold">MTS TenderPro</div>
          <button onClick={logout} className="text-sm border px-3 py-1 rounded">Logout</button>
        </div>
        <Outlet />
      </main>
    </div>
  )
}

import { Outlet, useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import TopBar from './TopBar'
import Sidebar from './Sidebar'
import CommandPalette from './CommandPalette'
import ChatWidget from './ChatWidget'
import { LayoutDashboard, FileText, Users, BookOpen, Bell, LogOut, Building2 } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import api from '../lib/api'

export default function Layout(){
  const [collapsed,setCollapsed]=useState(false)
  const [me,setMe]=useState<any>(null)
  const nav=useNavigate()
  useEffect(()=>{ api.get('/api/v1/auth/me').then(r=>setMe(r.data)).catch(()=>{}) },[])
  const logout=()=>{ localStorage.removeItem('tenderpro_token'); nav('/login') }

  const MobileLink=({to,icon:Icon,label}:{to:string,icon:any,label:string})=>(
    <NavLink to={to} className={({isActive})=>`flex flex-col items-center gap-0.5 py-1.5 text-[10px] font-bold tracking-wide ${isActive?'text-navy-700':'text-slate-500'}`}>
      <Icon size={18} />
      <span>{label}</span>
    </NavLink>
  )

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <CommandPalette />
      <TopBar />
      <div className="flex flex-1 min-h-0">
        <Sidebar collapsed={collapsed} onToggle={()=>setCollapsed(!collapsed)} />
        <main className="flex-1 min-w-0 bg-slate-50">
          <Outlet />
        </main>
      </div>

      {/* Mobile bottom nav — Scan prominent */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 bg-white border-t border-slate-200 flex items-center justify-around px-2 py-1 z-20">
        <MobileLink to="/" icon={LayoutDashboard} label="Home" />
        <MobileLink to="/tenders" icon={FileText} label="Tenders" />
        <div className="flex flex-col items-center">
          <button onClick={()=>nav('/scan')} className="w-12 h-12 rounded-full bg-navy-700 text-white grid place-items-center shadow-lg -mt-6 border-4 border-slate-50">
            <FileText size={20} />
          </button>
          <span className="text-[10px] font-bold tracking-wide text-navy-700">Scan</span>
        </div>
        <MobileLink to="/suppliers" icon={Users} label="Suppliers" />
        <MobileLink to="/directory" icon={BookOpen} label="More" />
      </nav>
      <div className="md:hidden h-[72px]" />

      {/* Quick logout for mobile top */}
      <div className="md:hidden fixed top-[56px] right-2 z-10">
        {/* hidden */}
      </div>

      <ChatWidget />
    </div>
  )
}

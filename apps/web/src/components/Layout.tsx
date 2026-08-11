import { Outlet, useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import TopBar from './TopBar'
import Sidebar from './Sidebar'
import QuickActionsBar from './QuickActionsBar'
import CommandPalette from './CommandPalette'
import ChatWidget from './ChatWidget'
import { LayoutDashboard, FileText, Radar, Coins, Search, Bell } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import api from '../lib/api'

export default function Layout(){
  const [collapsed,setCollapsed]=useState(false)
  const [mobileMenuOpen,setMobileMenuOpen]=useState(false)
  const [me,setMe]=useState<any>(null)
  const nav=useNavigate()

  useEffect(()=>{
    api.get('/api/v1/auth/me').then(r=>setMe(r.data)).catch(()=>{})
  },[])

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
      <TopBar onMenuToggle={()=>setMobileMenuOpen(!mobileMenuOpen)} />
      <QuickActionsBar />

      <div className="flex flex-1 min-h-0">
        {/* Desktop Sidebar */}
        <Sidebar collapsed={collapsed} onToggle={()=>setCollapsed(!collapsed)} />

        {/* Mobile Sidebar Overlay */}
        {mobileMenuOpen && (
          <div className="lg:hidden fixed inset-0 z-40 flex">
            <div className="absolute inset-0 bg-black/30" onClick={()=>setMobileMenuOpen(false)} />
            <div className="relative w-[280px] bg-white shadow-xl animate-slide-in">
              <div className="p-3 border-b border-slate-100 flex justify-between items-center">
                <div className="font-black text-sm">MTS TenderPro</div>
                <button onClick={()=>setMobileMenuOpen(false)} className="w-8 h-8 grid place-items-center rounded-lg hover:bg-slate-100">&times;</button>
              </div>
              <Sidebar collapsed={false} onToggle={()=>setMobileMenuOpen(false)} />
            </div>
          </div>
        )}

        <main className="flex-1 min-w-0 bg-slate-50 overflow-auto" role="main" aria-label="Main content">
          <Outlet />
        </main>
      </div>

      {/* Mobile bottom nav */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 bg-white border-t border-slate-200 flex items-center justify-around px-2 py-1 z-20" aria-label="Mobile navigation">
        <MobileLink to="/dashboard" icon={LayoutDashboard} label="Home" />
        <MobileLink to="/tenders" icon={FileText} label="Tenders" />
        <div className="flex flex-col items-center">
          <button onClick={()=>nav('/scan')} className="w-12 h-12 rounded-full bg-navy-700 text-white grid place-items-center shadow-lg -mt-6 border-4 border-slate-50">
            <FileText size={20} />
          </button>
          <span className="text-[10px] font-bold tracking-wide text-navy-700">Scan</span>
        </div>
        <MobileLink to="/discovery" icon={Radar} label="Discover" />
        <MobileLink to="/assistant" icon={Search} label="AI" />
      </nav>
      <div className="lg:hidden h-[72px]" />

      <ChatWidget />
    </div>
  )
}

import { NavLink } from 'react-router-dom'
import { LayoutDashboard, FileText, Search, CalendarDays, Users, FileStack, ClipboardCheck, Award, BarChart3, Bot, Building2, Settings, BookOpen, Bell, FileUp, ShieldCheck, Truck, Calculator, Radar, Cpu, CreditCard, Coins } from 'lucide-react'
import { useEffect, useState } from 'react'
import api from '../lib/api'

export default function Sidebar({collapsed, onToggle}:{collapsed:boolean, onToggle:()=>void}){
  const [stats,setStats]=useState<any>(null)
  useEffect(()=>{
    api.get('/api/v1/dashboard/stats').then(r=>setStats(r.data)).catch(()=>{})
    api.get('/api/v1/calendar').then(r=>{
      const c=r.data.upcoming_total
      setStats((s:any)=>({...s, calendar: c}))
    }).catch(()=>{})
  },[])

  const Link = ({to, label, icon:Icon, badge}:{to:string, label:string, icon:any, badge?:number})=>(
    <NavLink to={to} className={({isActive})=>`flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[13px] font-medium ${isActive?'bg-navy-700 text-white shadow-sm':'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`}>
      <Icon size={16} className="shrink-0" />
      {!collapsed && <span className="flex-1 truncate">{label}</span>}
      {!collapsed && badge!=null && badge>0 && <span className={`text-[11px] font-bold px-1.5 py-0.5 rounded-full ${badge>2?'bg-danger text-white':'bg-slate-900 text-white'}`}>{badge}</span>}
    </NavLink>
  )

  const Section = ({title, children}:{title:string, children:React.ReactNode})=>(
    <div className="space-y-1">
      {!collapsed && <div className="px-2.5 pt-3 pb-1 text-[10px] tracking-[0.12em] font-bold text-slate-400">{title}</div>}
      {children}
    </div>
  )

  return (
    <aside className={`${collapsed?'w-[64px]':'w-[256px]'} bg-white border-r border-slate-200 hidden md:flex flex-col shrink-0 transition-all duration-200`}>
      <div className="p-3 border-b border-slate-100 flex items-center gap-2">
        <button onClick={onToggle} className="w-7 h-7 grid place-items-center border border-slate-200 rounded-lg hover:bg-slate-50">
          <span className="text-[11px] font-bold">{collapsed?'»':'«'}</span>
        </button>
        {!collapsed && <div className="flex-1"><div className="inline-flex items-center gap-1.5 text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-1 rounded-full"><ShieldCheck size={12}/> Private Edition</div></div>}
      </div>

      <nav className="flex-1 overflow-auto p-2 space-y-3">
        <Section title="WORKSPACE">
          <Link to="/dashboard" label="Dashboard" icon={LayoutDashboard} />
          <Link to="/tenders" label="My Tenders" icon={FileText} badge={stats?.total_tenders} />
          <Link to="/discovery" label="Discovery" icon={Radar} />
          <Link to="/search" label="Opportunities" icon={Search} />
          <Link to="/calendar" label="Calendar" icon={CalendarDays} badge={stats?.calendar} />
        </Section>

        <Section title="PROCUREMENT">
          <Link to="/suppliers" label="Suppliers" icon={Users} />
          <Link to="/directory" label="Directory" icon={BookOpen} />
          <Link to="/tenders" label="BOQs" icon={FileStack} />
          <Link to="/logistics" label="Logistics" icon={Truck} />
          <Link to="/logistics" label="Costing" icon={Calculator} />
          <Link to="/prices" label="Price Memory" icon={Coins} />
          <Link to="/suppliers" label="Quotations" icon={FileUp} />
        </Section>

        <Section title="DOCUMENTS">
          <Link to="/vault" label="Document Vault" icon={FileStack} />
          <Link to="/companies" label="Company Docs" icon={Building2} />
          <Link to="/vault" label="Tender Docs" icon={FileText} />
        </Section>

        <Section title="BID MANAGEMENT">
          <Link to="/tenders" label="Compliance" icon={ClipboardCheck} badge={stats?.expiring_documents_30d} />
          <Link to="/tenders" label="Submissions" icon={FileUp} />
          <Link to="/awards" label="Awards" icon={Award} />
        </Section>

        <Section title="INTELLIGENCE">
          <Link to="/assistant" label="AI Assistant" icon={Bot} />
          <Link to="/analytics" label="Analytics" icon={BarChart3} />
          <Link to="/prices" label="Price Intelligence" icon={BarChart3} />
        </Section>

        <Section title="ADMINISTRATION">
          <Link to="/companies" label="Companies" icon={Building2} />
          <Link to="/providers" label="AI Providers" icon={Cpu} />
          <Link to="/billing" label="Billing" icon={CreditCard} />
          <Link to="/search" label="Audit Log" icon={Bell} />
          <Link to="/companies" label="Settings" icon={Settings} />
        </Section>
      </nav>

      {!collapsed && (
        <div className="p-3 border-t border-slate-100">
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3">
            <div className="text-xs font-bold">NAD • Africa/Windhoek</div>
            <div className="text-[11px] text-slate-500 leading-tight mt-1">Evidence-driven • Audit-ready • Never invent prices</div>
            <div className="text-[11px] font-mono text-slate-400 mt-1">v0.2 • Phase 7</div>
          </div>
        </div>
      )}
    </aside>
  )
}

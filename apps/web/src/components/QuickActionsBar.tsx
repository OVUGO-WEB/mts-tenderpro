import { useState, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import {
  Plus, FileText, Upload, ScanLine, Search, CalendarDays, Users, Bot,
  Radar, BarChart3, Calculator, Bell, Zap, Target, Clock, Star, ArrowRight,
  TrendingUp, ShieldCheck, FileStack, BookOpen
} from 'lucide-react'
import api from '../lib/api'

type QuickStat = {
  label: string
  value: string | number
  icon: any
  color: string
  trend?: string
}

export default function QuickActionsBar() {
  const nav = useNavigate()
  const location = useLocation()
  const [upcoming, setUpcoming] = useState<any[]>([])
  const [overdueCount, setOverdueCount] = useState(0)

  useEffect(() => {
    api.get('/api/v1/calendar').then(r => {
      setUpcoming(r.data.upcoming?.slice(0, 3) || [])
      setOverdueCount(r.data.overdue || 0)
    }).catch(() => {})
  }, [])

  const currentPage = location.pathname

  const getContextActions = () => {
    if (currentPage.startsWith('/discovery')) return [
      { label: 'Discover', icon: Radar, action: () => nav('/discovery'), primary: false },
      { label: 'Run All', icon: Zap, action: () => nav('/discovery'), primary: true },
      { label: 'AI Assistant', icon: Bot, action: () => nav('/assistant') },
    ]
    if (currentPage.startsWith('/tenders')) return [
      { label: 'New Tender', icon: Plus, action: () => nav('/tenders/new'), primary: true },
      { label: 'Scan Document', icon: ScanLine, action: () => nav('/scan') },
      { label: 'Suppliers', icon: Users, action: () => nav('/suppliers') },
      { label: 'Compliance', icon: ShieldCheck, action: () => nav('/tenders') },
    ]
    if (currentPage.startsWith('/assistant')) return [
      { label: 'New Question', icon: Plus, action: () => nav('/assistant'), primary: true },
      { label: 'Analytics', icon: BarChart3, action: () => nav('/analytics') },
      { label: 'Price Intel', icon: Calculator, action: () => nav('/prices') },
    ]
    if (currentPage.startsWith('/companies')) return [
      { label: 'Companies', icon: Users, action: () => nav('/companies'), primary: false },
      { label: 'New Co.', icon: Plus, action: () => nav('/companies'), primary: true },
      { label: 'Directory', icon: BookOpen, action: () => nav('/directory') },
    ]
    return [
      { label: 'New Tender', icon: Plus, action: () => nav('/tenders/new'), primary: true },
      { label: 'Scan', icon: ScanLine, action: () => nav('/scan') },
      { label: 'AI Assistant', icon: Bot, action: () => nav('/assistant') },
      { label: 'Discover', icon: Radar, action: () => nav('/discovery') },
    ]
  }

  const actions = getContextActions()

  const quickStats: QuickStat[] = [
    { label: 'Active', value: '0', icon: Target, color: 'text-blue-600' },
    { label: 'Closing Soon', value: overdueCount, icon: Clock, color: 'text-amber-600' },
    { label: 'AI Provider', value: 'On', icon: Zap, color: 'text-emerald-600' },
  ]

  return (
    <div className="bg-white border-b border-slate-100 px-4 py-2 hidden lg:block">
      <div className="flex items-center gap-4">
        {/* Context-aware quick actions */}
        <div className="flex items-center gap-1.5">
          {actions.map((a, i) => (
            <button
              key={i}
              onClick={a.action}
              {...(a.primary ? {'data-primary-action': 'true'} : {})}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                a.primary
                  ? 'bg-navy-700 text-white hover:bg-navy-800 shadow-sm'
                  : 'bg-slate-50 text-slate-600 hover:bg-slate-100 border border-slate-200'
              }`}
            >
              <a.icon size={13} />
              {a.label}
            </button>
          ))}
        </div>

        <div className="w-px h-5 bg-slate-200" />

        {/* Quick stats */}
        <div className="flex items-center gap-3">
          {quickStats.map((s, i) => (
            <div key={i} className="flex items-center gap-1.5 text-xs">
              <s.icon size={12} className={s.color} />
              <span className="text-slate-500">{s.label}:</span>
              <span className="font-bold text-slate-700">{s.value}</span>
            </div>
          ))}
        </div>

        <div className="flex-1" />

        {/* Upcoming deadlines */}
        {upcoming.length > 0 && (
          <div className="flex items-center gap-2 text-xs">
            <Clock size={12} className="text-amber-500" />
            <span className="text-slate-500">Next:</span>
            {upcoming.slice(0, 2).map((e: any, i) => (
              <button
                key={i}
                onClick={() => nav('/calendar')}
                className="font-semibold text-slate-700 hover:text-navy-700 truncate max-w-[140px]"
              >
                {e.title} ({e.days_left}d)
              </button>
            ))}
          </div>
        )}

        {/* Recent tender indicator */}
        <button
          onClick={() => nav('/tenders')}
          className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-navy-700"
        >
          <FileStack size={12} />
          <span>Tenders</span>
          <ArrowRight size={10} />
        </button>
      </div>
    </div>
  )
}

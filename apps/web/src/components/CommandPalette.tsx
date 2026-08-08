import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../lib/api'
import {
  Search, FileText, Users, Building2, LayoutDashboard, CalendarDays, BarChart3, Bot, Award,
  BookOpen, FileStack, Truck, Calculator, ScanLine, History, CornerDownLeft, Command as CommandIcon,
  Loader2, Plus, LogOut, Sparkles, ShieldCheck, ArrowRight
} from 'lucide-react'

export const COMMAND_PALETTE_EVENT = 'tenderpro:command-palette'

export function openCommandPalette(){
  window.dispatchEvent(new Event(COMMAND_PALETTE_EVENT))
}

type CmdKind = 'nav' | 'action' | 'tender' | 'supplier' | 'company' | 'boq'

type RecentItem = { id: string; kind: CmdKind; label: string; sublabel?: string; path: string }

type Cmd = {
  id: string
  kind: CmdKind
  group: string
  label: string
  sublabel?: string
  keywords?: string
  path?: string
  run?: () => void
}

const RECENT_KEY = 'tenderpro_recent_commands'
const RECENT_MAX = 6

const KIND_ICON: Record<CmdKind, any> = {
  nav: ArrowRight,
  action: Sparkles,
  tender: FileText,
  supplier: Users,
  company: Building2,
  boq: FileStack,
}

function fuzzyScore(query: string, target: string): number {
  if (!query) return 0
  if (!target) return -1
  const q = query.toLowerCase()
  const t = target.toLowerCase()
  if (t === q) return 1000
  const direct = t.indexOf(q)
  if (direct === 0) return 820 - Math.min(t.length - q.length, 40) * 0.5
  if (direct > 0) return 660 - Math.min(direct, 40)
  let qi = 0
  let score = 0
  let prev = -2
  for (let ti = 0; ti < t.length && qi < q.length; ti++) {
    if (t[ti] === q[qi]) {
      score += 10
      if (ti === prev + 1) score += 12
      if (ti === 0 || ' -_/.,#'.includes(t[ti - 1])) score += 8
      prev = ti
      qi++
    }
  }
  if (qi < q.length) return -1
  return score - Math.max(0, t.length - q.length) * 0.2
}

function scoreCmd(query: string, c: Cmd): number {
  if (!query) return 0
  return Math.max(
    fuzzyScore(query, c.label),
    fuzzyScore(query, c.sublabel || '') - 40,
    fuzzyScore(query, c.keywords || '') - 60,
  )
}

function loadRecents(): RecentItem[] {
  try {
    const raw = localStorage.getItem(RECENT_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? (parsed as RecentItem[]).slice(0, RECENT_MAX) : []
  } catch { return [] }
}

function pushRecent(item: RecentItem){
  try {
    const next = [item, ...loadRecents().filter(r => r.id !== item.id)].slice(0, RECENT_MAX)
    localStorage.setItem(RECENT_KEY, JSON.stringify(next))
  } catch { /* storage unavailable — recents are best-effort */ }
}

const NAV_COMMANDS: Cmd[] = [
  { id: 'nav:dashboard', kind: 'nav', group: 'Navigation', label: 'Dashboard', sublabel: 'Overview, KPIs, today\u2019s priorities', keywords: 'home overview kpi start', path: '/' },
  { id: 'nav:tenders', kind: 'nav', group: 'Navigation', label: 'My Tenders', sublabel: 'All tenders and workflow states', keywords: 'bids opportunities pipeline', path: '/tenders' },
  { id: 'nav:companies', kind: 'nav', group: 'Navigation', label: 'Companies', sublabel: 'Company profiles and banking', keywords: 'entities cc profile bipa', path: '/companies' },
  { id: 'nav:suppliers', kind: 'nav', group: 'Navigation', label: 'Suppliers', sublabel: 'Supplier registry and quotes', keywords: 'vendors quotes rfq pricing', path: '/suppliers' },
  { id: 'nav:directory', kind: 'nav', group: 'Navigation', label: 'Directory', sublabel: 'Namibian supplier directory', keywords: 'lookup namibia contacts', path: '/directory' },
  { id: 'nav:logistics', kind: 'nav', group: 'Navigation', label: 'Logistics & Costing', sublabel: 'Landed cost and commercial risk', keywords: 'freight landed cost margin overheads', path: '/logistics' },
  { id: 'nav:vault', kind: 'nav', group: 'Navigation', label: 'Document Vault', sublabel: 'Company and tender documents', keywords: 'files documents certificates uploads', path: '/vault' },
  { id: 'nav:calendar', kind: 'nav', group: 'Navigation', label: 'Calendar', sublabel: 'Deadlines, briefings, closings', keywords: 'deadlines dates schedule', path: '/calendar' },
  { id: 'nav:analytics', kind: 'nav', group: 'Navigation', label: 'Analytics', sublabel: 'Win rate, pipeline, performance', keywords: 'reports stats win rate charts', path: '/analytics' },
  { id: 'nav:assistant', kind: 'nav', group: 'Navigation', label: 'AI Assistant', sublabel: 'Ask TenderPro AI', keywords: 'ai chat ask copilot', path: '/assistant' },
  { id: 'nav:awards', kind: 'nav', group: 'Navigation', label: 'Awards', sublabel: 'Awarded and lost tenders', keywords: 'won lost outcome results', path: '/awards' },
  { id: 'nav:search', kind: 'nav', group: 'Navigation', label: 'Global Search', sublabel: 'Grouped search across everything', keywords: 'find lookup full text', path: '/search' },
]

const NAV_ICON: Record<string, any> = {
  'nav:dashboard': LayoutDashboard,
  'nav:tenders': FileText,
  'nav:companies': Building2,
  'nav:suppliers': Users,
  'nav:directory': BookOpen,
  'nav:logistics': Truck,
  'nav:vault': FileStack,
  'nav:calendar': CalendarDays,
  'nav:analytics': BarChart3,
  'nav:assistant': Bot,
  'nav:awards': Award,
  'nav:search': Search,
  'action:scan': ScanLine,
  'action:new-tender': Plus,
  'action:new-supplier': Plus,
  'action:costing': Calculator,
  'action:compliance': ShieldCheck,
  'action:logout': LogOut,
}

export default function CommandPalette(){
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const [loading, setLoading] = useState(false)
  const [recents, setRecents] = useState<RecentItem[]>([])
  const [tenders, setTenders] = useState<Cmd[]>([])
  const [companies, setCompanies] = useState<Cmd[]>([])
  const [suppliers, setSuppliers] = useState<Cmd[]>([])
  const [remote, setRemote] = useState<Cmd[]>([])

  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const itemRefs = useRef<Record<number, HTMLButtonElement | null>>({})
  const loadedRef = useRef(false)

  const close = useCallback(() => {
    setOpen(false)
    setQuery('')
    setActive(0)
    setRemote([])
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen(o => !o)
      }
    }
    const onOpen = () => setOpen(true)
    window.addEventListener('keydown', onKey)
    window.addEventListener(COMMAND_PALETTE_EVENT, onOpen)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener(COMMAND_PALETTE_EVENT, onOpen)
    }
  }, [])

  // Load local index once per session — instant fuzzy without waiting for the server
  useEffect(() => {
    if (!open || loadedRef.current) return
    loadedRef.current = true
    api.get('/api/v1/tenders', { params: { limit: 50 } })
      .then(r => setTenders((r.data.items || []).map((t: any): Cmd => ({
        id: `tender:${t.id}`,
        kind: 'tender',
        group: 'Tenders',
        label: t.title,
        sublabel: `${t.tender_number} \u2022 ${t.procuring_entity || 'Unknown entity'} \u2022 ${t.status}`,
        keywords: `${t.tender_number} ${t.procuring_entity || ''} ${t.status}`,
        path: `/tenders/${t.id}`,
      })))).catch(() => {})
    api.get('/api/v1/companies')
      .then(r => setCompanies((r.data.items || []).map((c: any): Cmd => ({
        id: `company:${c.id}`,
        kind: 'company',
        group: 'Companies',
        label: c.registered_name,
        sublabel: [c.trading_name, c.registration_number].filter(Boolean).join(' \u2022 ') || 'Company profile',
        keywords: `${c.trading_name || ''} ${c.registration_number || ''} ${c.vat_number || ''}`,
        path: '/companies',
      })))).catch(() => {})
    api.get('/api/v1/suppliers')
      .then(r => setSuppliers((r.data.items || []).map((s: any): Cmd => ({
        id: `supplier:${s.id}`,
        kind: 'supplier',
        group: 'Suppliers',
        label: s.company_name,
        sublabel: [s.location, s.product_categories].filter(Boolean).join(' \u2022 ') || 'Supplier',
        keywords: `${s.location || ''} ${s.product_categories || ''} ${s.contact_person || ''}`,
        path: '/suppliers',
      })))).catch(() => {})
  }, [open])

  useEffect(() => {
    if (open) {
      setRecents(loadRecents())
      const t = window.setTimeout(() => inputRef.current?.focus(), 10)
      const prev = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      return () => { window.clearTimeout(t); document.body.style.overflow = prev }
    }
    return
  }, [open])

  // Debounced server search — reaches BOQ items and records outside the local index
  useEffect(() => {
    if (!open) return
    const q = query.trim()
    if (q.length < 2) { setRemote([]); setLoading(false); return }
    setLoading(true)
    const handle = window.setTimeout(() => {
      api.get('/api/v1/search', { params: { q } })
        .then(r => {
          const d = r.data || {}
          const items: Cmd[] = [
            ...(d.tenders || []).map((t: any): Cmd => ({
              id: `tender:${t.id}`, kind: 'tender', group: 'Tenders', label: t.title,
              sublabel: `${t.tender_number} \u2022 ${t.entity || 'Unknown entity'} \u2022 ${t.status}`,
              keywords: `${t.tender_number} ${t.entity || ''}`, path: `/tenders/${t.id}`,
            })),
            ...(d.suppliers || []).map((s: any): Cmd => ({
              id: `supplier:${s.id}`, kind: 'supplier', group: 'Suppliers', label: s.company,
              sublabel: s.location || 'Supplier', path: '/suppliers',
            })),
            ...(d.boq || []).map((b: any): Cmd => ({
              id: `boq:${b.id}`, kind: 'boq', group: 'BOQ Items', label: b.description,
              sublabel: `Qty ${b.quantity ?? '\u2014'} \u2022 NAD ${b.price ?? '\u2014'}`,
              path: `/tenders/${b.tender_id}`,
            })),
          ]
          setRemote(items)
        })
        .catch(() => setRemote([]))
        .finally(() => setLoading(false))
    }, 220)
    return () => window.clearTimeout(handle)
  }, [query, open])

  const actionCommands = useMemo<Cmd[]>(() => [
    { id: 'action:scan', kind: 'action', group: 'Actions', label: 'Scan a tender document', sublabel: 'Capture \u2192 OCR \u2192 extract evidence', keywords: 'ocr upload camera capture', path: '/scan' },
    { id: 'action:new-tender', kind: 'action', group: 'Actions', label: 'New tender', sublabel: 'Register a tender opportunity', keywords: 'create add register', path: '/tenders?new=1' },
    { id: 'action:new-supplier', kind: 'action', group: 'Actions', label: 'New supplier', sublabel: 'Add a supplier to the registry', keywords: 'create add vendor', path: '/suppliers?new=1' },
    { id: 'action:costing', kind: 'action', group: 'Actions', label: 'Open landed cost calculator', sublabel: 'Supplier cost \u2192 landed \u2192 margin \u2192 VAT', keywords: 'pricing margin freight vat', path: '/logistics' },
    { id: 'action:compliance', kind: 'action', group: 'Actions', label: 'Check compliance status', sublabel: 'Tax, VAT, BIPA, SSC, bank, declaration', keywords: 'expiry certificates requirements', path: '/tenders' },
    { id: 'action:logout', kind: 'action', group: 'Actions', label: 'Sign out', sublabel: 'End this session', keywords: 'logout exit quit', run: () => { localStorage.removeItem('tenderpro_token'); nav('/login') } },
  ], [nav])

  const groups = useMemo(() => {
    const q = query.trim()
    const pool: Cmd[] = []
    const seen = new Set<string>()
    const add = (c: Cmd) => { if (!seen.has(c.id)) { seen.add(c.id); pool.push(c) } }
    NAV_COMMANDS.forEach(add)
    actionCommands.forEach(add)
    tenders.forEach(add)
    companies.forEach(add)
    suppliers.forEach(add)
    remote.forEach(add)

    if (!q) {
      const recentCmds: Cmd[] = recents.map(r => ({
        id: `recent:${r.id}`, kind: r.kind, group: 'Recent', label: r.label, sublabel: r.sublabel, path: r.path,
      }))
      const out: { group: string; items: Cmd[] }[] = []
      if (recentCmds.length) out.push({ group: 'Recent', items: recentCmds })
      out.push({ group: 'Navigation', items: NAV_COMMANDS })
      out.push({ group: 'Actions', items: actionCommands })
      return out
    }

    const ranked = pool
      .map(c => ({ c, s: scoreCmd(q, c) }))
      .filter(x => x.s > 0)
      .sort((a, b) => b.s - a.s)
      .slice(0, 24)
      .map(x => x.c)

    const order = ['Tenders', 'Suppliers', 'Companies', 'BOQ Items', 'Navigation', 'Actions']
    const out: { group: string; items: Cmd[] }[] = []
    for (const g of order) {
      const items = ranked.filter(c => c.group === g)
      if (items.length) out.push({ group: g, items })
    }
    out.push({ group: 'Search', items: [{
      id: 'search:everywhere', kind: 'action', group: 'Search',
      label: `Search everywhere for \u201c${q}\u201d`,
      sublabel: 'Open grouped results \u2014 tenders, BOQ, suppliers, price history',
      path: `/search?q=${encodeURIComponent(q)}`,
    }] })
    return out
  }, [query, recents, tenders, companies, suppliers, remote, actionCommands])

  const flat = useMemo(() => groups.flatMap(g => g.items), [groups])

  useEffect(() => { setActive(0) }, [query])

  useEffect(() => {
    if (active >= flat.length) setActive(flat.length ? flat.length - 1 : 0)
  }, [flat.length, active])

  useEffect(() => {
    itemRefs.current[active]?.scrollIntoView({ block: 'nearest' })
  }, [active, flat.length])

  const execute = useCallback((cmd: Cmd) => {
    if (cmd.id !== 'search:everywhere' && !cmd.id.startsWith('recent:') && cmd.path) {
      pushRecent({ id: cmd.id, kind: cmd.kind, label: cmd.label, sublabel: cmd.sublabel, path: cmd.path })
    }
    close()
    if (cmd.run) cmd.run()
    else if (cmd.path) nav(cmd.path)
  }, [close, nav])

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { e.preventDefault(); close(); return }
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive(i => flat.length ? (i + 1) % flat.length : 0); return }
    if (e.key === 'ArrowUp') { e.preventDefault(); setActive(i => flat.length ? (i - 1 + flat.length) % flat.length : 0); return }
    if (e.key === 'Home') { e.preventDefault(); setActive(0); return }
    if (e.key === 'End') { e.preventDefault(); setActive(Math.max(0, flat.length - 1)); return }
    if (e.key === 'Enter') {
      e.preventDefault()
      const cmd = flat[active]
      if (cmd) execute(cmd)
    }
  }

  if (!open) return null

  let cursor = -1

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center p-4 pt-[10vh]" role="dialog" aria-modal="true" aria-label="Command palette">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-[2px]" onClick={close} />
      <div className="relative w-full max-w-[640px] bg-white border border-slate-200 rounded-2xl shadow-card-hover overflow-hidden flex flex-col max-h-[70vh]">
        <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-200">
          {loading ? <Loader2 size={18} className="text-slate-400 animate-spin shrink-0" /> : <Search size={18} className="text-slate-400 shrink-0" />}
          <input
            ref={inputRef}
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder={'Search tenders, companies, suppliers, BOQ items \u2014 or jump to a section\u2026'}
            aria-label="Search commands"
            className="flex-1 bg-transparent outline-none text-sm placeholder:text-slate-400"
          />
          <span className="hidden sm:inline-flex items-center gap-1 text-[11px] font-bold text-slate-500 border border-slate-200 bg-slate-50 rounded-md px-1.5 py-0.5">ESC</span>
        </div>

        <div ref={listRef} className="flex-1 overflow-auto p-2">
          {flat.length === 0 && (
            <div className="px-4 py-10 text-center">
              <div className="w-10 h-10 rounded-full bg-slate-100 grid place-items-center mx-auto"><Search size={18} className="text-slate-500" /></div>
              <div className="font-bold text-sm mt-3">No matches</div>
              <div className="text-xs text-slate-500 mt-1">Try a tender number, supplier name, or section name</div>
            </div>
          )}

          {groups.map(group => (
            <div key={group.group} className="mb-1">
              <div className="px-2.5 pt-2 pb-1 text-[10px] tracking-[0.12em] font-bold text-slate-400 flex items-center gap-1.5">
                {group.group === 'Recent' && <History size={11} />}
                {group.group.toUpperCase()}
              </div>
              {group.items.map(cmd => {
                cursor += 1
                const index = cursor
                const Icon = NAV_ICON[cmd.id] || KIND_ICON[cmd.kind]
                const isActive = index === active
                return (
                  <button
                    key={cmd.id}
                    ref={el => { itemRefs.current[index] = el }}
                    onClick={() => execute(cmd)}
                    onMouseMove={() => setActive(index)}
                    className={`w-full text-left flex items-center gap-3 px-2.5 py-2 rounded-lg ${isActive ? 'bg-navy-700 text-white' : 'text-slate-700 hover:bg-slate-50'}`}
                  >
                    <div className={`w-7 h-7 rounded-lg grid place-items-center shrink-0 ${isActive ? 'bg-white/15 text-white' : 'bg-slate-100 text-slate-600'}`}>
                      <Icon size={14} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="text-[13px] font-bold leading-tight truncate">{cmd.label}</div>
                      {cmd.sublabel && <div className={`text-[11px] leading-tight truncate mt-0.5 ${isActive ? 'text-white/70' : 'text-slate-500'}`}>{cmd.sublabel}</div>}
                    </div>
                    {isActive && <CornerDownLeft size={14} className="shrink-0 opacity-70" />}
                  </button>
                )
              })}
            </div>
          ))}
        </div>

        <div className="px-4 py-2 border-t border-slate-200 bg-slate-50 flex items-center gap-4 text-[11px] font-semibold text-slate-500">
          <span className="inline-flex items-center gap-1"><kbd className="border border-slate-200 bg-white rounded px-1">&uarr;</kbd><kbd className="border border-slate-200 bg-white rounded px-1">&darr;</kbd> navigate</span>
          <span className="inline-flex items-center gap-1"><kbd className="border border-slate-200 bg-white rounded px-1">&crarr;</kbd> open</span>
          <span className="inline-flex items-center gap-1"><kbd className="border border-slate-200 bg-white rounded px-1">esc</kbd> close</span>
          <span className="ml-auto inline-flex items-center gap-1"><CommandIcon size={11} />K</span>
        </div>
      </div>
    </div>
  )
}

import { useEffect, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'
import { Cpu, Plus, X, ShieldCheck, Zap, Trash2, Star, CheckCircle2, XCircle, AlertCircle, KeyRound, MessageSquare } from 'lucide-react'

type Provider = {
  id: string
  name: string
  kind: string
  label: string
  base_url: string | null
  model: string | null
  is_default: boolean
  is_active: boolean
  has_key: boolean
  last_test_result: string | null
  last_test_at: string | null
  created_at: string
}

type Prompt = {
  id: string
  name: string
  scope: string
  content: string
  is_default: boolean
  created_at: string
}

type Inspection = {
  provider: string
  confidence: number
  masked: string
  needs_base_url: boolean
  label: string
  base_url?: string | null
  models?: string[]
}

function testStyle(r?: string | null) {
  switch ((r || '').toLowerCase()) {
    case 'pass': return 'bg-emerald-50 border-emerald-200 text-emerald-700'
    case 'fail': case 'error': return 'bg-red-50 border-red-200 text-red-700'
    case 'skipped': return 'bg-amber-50 border-amber-200 text-amber-700'
    default: return 'bg-slate-50 border-slate-200 text-slate-500'
  }
}

export default function Providers() {
  const [providers, setProviders] = useState<Provider[]>([])
  const [prompts, setPrompts] = useState<Prompt[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [showPrompt, setShowPrompt] = useState(false)
  const [testing, setTesting] = useState<string | null>(null)

  const [keyValue, setKeyValue] = useState('')
  const [inspection, setInspection] = useState<Inspection | null>(null)
  const [inspecting, setInspecting] = useState(false)

  const { register, handleSubmit, reset, setValue, formState: { isSubmitting } } = useForm<any>({
    defaultValues: { name: '', kind: '', base_url: '', model: '' },
  })
  const promptForm = useForm<any>({ defaultValues: { name: '', content: '', is_default: false } })

  const load = async () => {
    setLoading(true); setError(null)
    try {
      const [p, pr] = await Promise.all([
        api.get('/api/v1/providers'),
        api.get('/api/v1/providers/prompts').catch(() => ({ data: { prompts: [] } })),
      ])
      setProviders(p.data.providers || [])
      setPrompts(pr.data.prompts || [])
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  const inspect = async (value: string) => {
    setKeyValue(value)
    if (!value.trim()) { setInspection(null); return }
    setInspecting(true)
    try {
      const r = await api.post('/api/v1/providers/inspect-key', { key: value })
      const res: Inspection = r.data
      setInspection(res)
      if (res.provider && res.provider !== 'unknown') {
        setValue('kind', res.provider)
        if (res.base_url) setValue('base_url', res.base_url)
        if (res.models?.length) setValue('model', res.models[0])
      }
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setInspecting(false) }
  }

  const onCreate = async (data: any) => {
    setError(null)
    try {
      await api.post('/api/v1/providers', {
        name: data.name,
        kind: data.kind || inspection?.provider || 'unknown',
        key: keyValue || null,
        base_url: data.base_url || null,
        model: data.model || null,
        scope: 'system',
      })
      setShowAdd(false); setKeyValue(''); setInspection(null); reset()
      setNotice('Provider added — key stored encrypted')
      await load()
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    }
  }

  const testProvider = async (p: Provider) => {
    setTesting(p.id); setError(null); setNotice(null)
    try {
      const r = await api.post(`/api/v1/providers/${p.id}/test`)
      setNotice(`${p.name}: ${r.data.message || r.data.status}`)
      await load()
    } catch (e: any) {
      setError(e.response?.data?.detail || e.message)
    } finally { setTesting(null) }
  }

  const setDefault = async (p: Provider) => {
    setError(null)
    try {
      await api.put(`/api/v1/providers/${p.id}`, { is_default: true })
      await load()
    } catch (e: any) { setError(e.response?.data?.detail || e.message) }
  }

  const toggleActive = async (p: Provider) => {
    setError(null)
    try {
      await api.put(`/api/v1/providers/${p.id}`, { is_active: !p.is_active })
      await load()
    } catch (e: any) { setError(e.response?.data?.detail || e.message) }
  }

  const removeProvider = async (p: Provider) => {
    if (!confirm(`Delete provider "${p.name}"? Its stored key will be destroyed.`)) return
    setError(null)
    try {
      await api.delete(`/api/v1/providers/${p.id}`)
      setNotice(`Provider "${p.name}" deleted`)
      await load()
    } catch (e: any) { setError(e.response?.data?.detail || e.message) }
  }

  const savePrompt = async (data: any) => {
    setError(null)
    try {
      await api.post('/api/v1/providers/prompts', { name: data.name, content: data.content, scope: 'system', is_default: !!data.is_default })
      setShowPrompt(false); promptForm.reset()
      await load()
    } catch (e: any) { setError(e.response?.data?.detail || e.message) }
  }

  return (
    <div className="max-w-[1440px] mx-auto pb-10">
      <div className="px-4 md:px-6 pt-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="h1">AI Providers</h1>
          <p className="text-sm text-slate-500 mt-1">Bring your own key. Keys are sealed with envelope encryption and never returned by the API.</p>
        </div>
        <button onClick={() => { setShowAdd(true); setKeyValue(''); setInspection(null); reset() }} className="inline-flex items-center gap-2 bg-navy-700 text-white rounded-xl px-3 py-2 text-sm font-bold hover:bg-navy-800">
          <Plus size={15} /> Add Provider
        </button>
      </div>

      {notice && (
        <div className="px-4 md:px-6 mt-3">
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl px-3 py-2 text-sm flex items-center justify-between">
            <span>{notice}</span><button onClick={() => setNotice(null)}><X size={14} /></button>
          </div>
        </div>
      )}
      {error && (
        <div className="px-4 md:px-6 mt-3">
          <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl px-3 py-2 text-sm flex items-center gap-2"><AlertCircle size={14} /> {error}</div>
        </div>
      )}

      {/* Providers */}
      <div className="px-4 md:px-6 mt-4">
        {loading ? (
          <div className="grid md:grid-cols-2 gap-3">{[0, 1, 2, 3].map((i) => <div key={i} className="h-32 bg-white border border-slate-200 rounded-xl animate-pulse" />)}</div>
        ) : providers.length === 0 ? (
          <div className="bg-white border border-dashed border-slate-300 rounded-xl p-10 text-center">
            <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><Cpu size={20} className="text-slate-400" /></div>
            <div className="font-bold mt-3 text-sm">No providers configured</div>
            <p className="text-sm text-slate-500 mt-1">Paste an API key — the provider is auto-detected from its key format.</p>
            <button onClick={() => setShowAdd(true)} className="mt-4 bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold">Add your first provider</button>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-3">
            {providers.map((p) => (
              <div key={p.id} className="bg-white border border-slate-200 rounded-xl p-4 shadow-card card">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="w-8 h-8 rounded-lg bg-navy-50 border border-blue-100 grid place-items-center shrink-0"><Cpu size={15} className="text-navy-700" /></span>
                      <div className="min-w-0">
                        <div className="font-bold text-sm truncate">{p.name}</div>
                        <div className="text-xs text-slate-500 truncate">{p.label} {p.model ? `• ${p.model}` : ''}</div>
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    {p.is_default && <span className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-1 rounded-full bg-navy-700 text-white"><Star size={10} /> DEFAULT</span>}
                    <span className={`text-[10px] font-bold px-2 py-1 rounded-full border ${p.is_active ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>
                      {p.is_active ? 'ACTIVE' : 'DISABLED'}
                    </span>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
                  <span className={`inline-flex items-center gap-1 px-2 py-1 rounded-full border ${p.has_key ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-amber-50 border-amber-200 text-amber-700'}`}>
                    <KeyRound size={10} /> {p.has_key ? 'Key stored' : 'No key'}
                  </span>
                  <span className={`inline-flex items-center gap-1 px-2 py-1 rounded-full border font-bold ${testStyle(p.last_test_result)}`}>
                    {p.last_test_result === 'pass' ? <CheckCircle2 size={10} /> : p.last_test_result ? <XCircle size={10} /> : <AlertCircle size={10} />}
                    {(p.last_test_result || 'untested').toUpperCase()}
                  </span>
                  {p.base_url && <span className="px-2 py-1 rounded-full border border-slate-200 bg-slate-50 text-slate-500 font-mono truncate max-w-[200px]">{p.base_url}</span>}
                </div>

                <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap gap-2">
                  <button onClick={() => testProvider(p)} disabled={testing === p.id} className="inline-flex items-center gap-1.5 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs font-semibold hover:border-slate-300 disabled:opacity-50">
                    <Zap size={12} /> {testing === p.id ? 'Testing…' : 'Test'}
                  </button>
                  <button onClick={() => setDefault(p)} disabled={p.is_default} className="inline-flex items-center gap-1.5 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs font-semibold hover:border-slate-300 disabled:opacity-40">
                    <Star size={12} /> Set default
                  </button>
                  <button onClick={() => toggleActive(p)} className="inline-flex items-center gap-1.5 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs font-semibold hover:border-slate-300">
                    {p.is_active ? 'Disable' : 'Enable'}
                  </button>
                  <button onClick={() => removeProvider(p)} className="inline-flex items-center gap-1.5 border border-red-200 text-red-600 rounded-lg px-2.5 py-1.5 text-xs font-semibold hover:bg-red-50 ml-auto">
                    <Trash2 size={12} /> Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* System prompts */}
      <div className="px-4 md:px-6 mt-6">
        <div className="bg-white border border-slate-200 rounded-xl shadow-card overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <MessageSquare size={15} className="text-slate-400" />
              <h3 className="h3">System Prompts</h3>
            </div>
            <button onClick={() => setShowPrompt(true)} className="inline-flex items-center gap-1.5 text-[11px] font-bold text-navy-700 hover:underline"><Plus size={12} /> New prompt</button>
          </div>
          {prompts.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">No system prompts defined — add one to steer AI behaviour across the platform.</div>
          ) : (
            <div className="divide-y divide-slate-100">
              {prompts.map((pr) => (
                <div key={pr.id} className="p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="font-bold text-sm">{pr.name}</div>
                    <div className="flex gap-1.5">
                      <span className="text-[10px] font-bold px-2 py-1 rounded-full border border-slate-200 bg-slate-50 text-slate-500">{pr.scope}</span>
                      {pr.is_default && <span className="text-[10px] font-bold px-2 py-1 rounded-full bg-navy-700 text-white">DEFAULT</span>}
                    </div>
                  </div>
                  <p className="text-xs text-slate-600 mt-1.5 whitespace-pre-wrap line-clamp-3">{pr.content}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Add provider modal */}
      {showAdd && (
        <div className="fixed inset-0 z-40 bg-slate-900/40 grid place-items-center p-4" onClick={() => setShowAdd(false)}>
          <div className="bg-white rounded-2xl w-full max-w-lg shadow-lg slide-up" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
              <h3 className="h3">Add AI provider</h3>
              <button onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-slate-700"><X size={18} /></button>
            </div>
            <form onSubmit={handleSubmit(onCreate)} className="p-5 grid gap-3">
              <div>
                <label className="small">API key</label>
                <input
                  type="password"
                  value={keyValue}
                  onChange={(e) => inspect(e.target.value)}
                  className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm font-mono"
                  placeholder="Paste key — provider is auto-detected"
                  autoComplete="off"
                />
                <p className="text-[11px] text-slate-500 mt-1 inline-flex items-center gap-1"><ShieldCheck size={11} /> Encrypted at rest. Never returned in plaintext.</p>
              </div>

              {inspecting && <div className="text-xs text-slate-500">Detecting provider…</div>}

              {inspection && (
                <div className={`rounded-xl border p-3 ${inspection.provider === 'unknown' ? 'bg-amber-50 border-amber-200' : 'bg-emerald-50 border-emerald-200'}`}>
                  <div className="flex items-center justify-between">
                    <div className="text-sm font-bold">{inspection.label}</div>
                    <span className="text-[11px] font-bold">{Math.round((inspection.confidence || 0) * 100)}% confidence</span>
                  </div>
                  <div className="text-[11px] text-slate-600 mt-0.5 font-mono">{inspection.masked}</div>
                  {inspection.needs_base_url && <div className="text-[11px] text-amber-800 mt-1 font-semibold">Base URL required for this provider.</div>}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="small">Display name *</label>
                  <input {...register('name', { required: true })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="Primary OpenAI" />
                </div>
                <div>
                  <label className="small">Kind *</label>
                  <input {...register('kind', { required: true })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm font-mono" placeholder="openai" />
                </div>
              </div>

              <div>
                <label className="small">Base URL {inspection?.needs_base_url ? '*' : ''}</label>
                <input {...register('base_url', { required: !!inspection?.needs_base_url })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm font-mono" placeholder="https://api.openai.com/v1" />
              </div>

              <div>
                <label className="small">Model</label>
                {inspection?.models?.length ? (
                  <select {...register('model')} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm bg-white">
                    {inspection.models.map((m) => <option key={m} value={m}>{m}</option>)}
                  </select>
                ) : (
                  <input {...register('model')} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm font-mono" placeholder="gpt-4o-mini" />
                )}
              </div>

              <div className="flex gap-2 justify-end pt-1">
                <button type="button" onClick={() => setShowAdd(false)} className="border border-slate-200 rounded-xl px-4 py-2 text-sm font-semibold">Cancel</button>
                <button disabled={isSubmitting} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">{isSubmitting ? 'Saving…' : 'Add provider'}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Prompt modal */}
      {showPrompt && (
        <div className="fixed inset-0 z-40 bg-slate-900/40 grid place-items-center p-4" onClick={() => setShowPrompt(false)}>
          <div className="bg-white rounded-2xl w-full max-w-lg shadow-lg slide-up" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
              <h3 className="h3">New system prompt</h3>
              <button onClick={() => setShowPrompt(false)} className="text-slate-400 hover:text-slate-700"><X size={18} /></button>
            </div>
            <form onSubmit={promptForm.handleSubmit(savePrompt)} className="p-5 grid gap-3">
              <div>
                <label className="small">Name *</label>
                <input {...promptForm.register('name', { required: true })} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="Tender analyst" />
              </div>
              <div>
                <label className="small">Content *</label>
                <textarea {...promptForm.register('content', { required: true })} rows={6} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2 text-sm" placeholder="You are a Namibian procurement analyst…" />
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" {...promptForm.register('is_default')} className="rounded border-slate-300" /> Set as default prompt
              </label>
              <div className="flex gap-2 justify-end pt-1">
                <button type="button" onClick={() => setShowPrompt(false)} className="border border-slate-200 rounded-xl px-4 py-2 text-sm font-semibold">Cancel</button>
                <button disabled={promptForm.formState.isSubmitting} className="bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">Save prompt</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

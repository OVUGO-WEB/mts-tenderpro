import { useEffect, useState } from 'react'
import { AlertTriangle, Layers, ScanLine } from 'lucide-react'
import MobileScanner, { type CapturedPage } from '../components/MobileScanner'
import api from '../lib/api'

interface TenderRef { id: string; tender_number: string; title: string }

export default function Scan() {
  const [tenders, setTenders] = useState<TenderRef[]>([])
  const [tenderId, setTenderId] = useState('')
  const [uploaded, setUploaded] = useState<CapturedPage[]>([])
  const [formats, setFormats] = useState<any>(null)
  const [ocrRunning, setOcrRunning] = useState(false)
  const [ocrMessage, setOcrMessage] = useState<string | null>(null)

  useEffect(() => {
    api.get('/api/v1/tenders', { params: { limit: 100 } })
      .then(r => {
        const items: TenderRef[] = r.data?.items ?? []
        setTenders(items)
        if (items.length) setTenderId(prev => prev || items[0].id)
      })
      .catch(() => setTenders([]))
    api.get('/api/v1/scanner/supported-formats').then(r => setFormats(r.data)).catch(() => setFormats(null))
  }, [])

  const queueOcr = async () => {
    if (!tenderId) return
    setOcrRunning(true)
    setOcrMessage(null)
    try {
      const { data } = await api.post(`/api/v1/tenders/${tenderId}/ocr`)
      setOcrMessage(`OCR complete — ${data.documents?.length ?? 0} document(s) processed by ${data.ocr_provider}`)
    } catch (e: any) {
      setOcrMessage(e?.response?.data?.detail || 'OCR failed')
    } finally {
      setOcrRunning(false)
    }
  }

  const avgQuality = uploaded.length
    ? Math.round(uploaded.reduce((s, p) => s + (p.serverQuality?.score ?? p.quality.score), 0) / uploaded.length)
    : 0
  const lowQuality = uploaded.filter(p => (p.serverQuality?.score ?? p.quality.score) < 50).length

  return (
    <div className="max-w-[1200px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Camera Scanner</h1>
        <p className="text-sm text-slate-500 mt-1">
          Professional document capture — live edge detection, perspective correction, deskew, batch (§35)
        </p>
      </div>

      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl p-3 flex flex-wrap items-center gap-3">
          <label className="text-xs font-bold text-slate-600">Attach captures to tender</label>
          <select value={tenderId} onChange={e => setTenderId(e.target.value)}
            className="border border-slate-200 rounded-xl px-3 py-1.5 text-sm min-w-[260px]">
            <option value="">— Select a tender —</option>
            {tenders.map(t => (
              <option key={t.id} value={t.id}>{t.tender_number} — {t.title}</option>
            ))}
          </select>
          {formats && (
            <span className="text-xs text-slate-500 ml-auto">
              Engine: {formats.engine} · {formats.settings?.ocr_dpi} DPI · {formats.settings?.ocr_lang} ·
              {formats.settings?.ocr_auto_deskew ? ' auto-deskew on' : ' auto-deskew off'}
            </span>
          )}
        </div>
      </div>

      <div className="px-4 md:px-6 mt-4">
        <MobileScanner tenderId={tenderId || undefined} onUploaded={p => setUploaded(u => [...u, ...p])} />
      </div>

      <div className="px-4 md:px-6 mt-4 grid md:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <h3 className="font-bold text-sm flex items-center gap-1.5"><Layers size={14} /> Uploaded this session</h3>
          {uploaded.length === 0 ? (
            <p className="text-xs text-slate-500 mt-2">Nothing uploaded yet.</p>
          ) : (
            <div className="mt-2 text-xs space-y-1">
              {uploaded.map((p, i) => (
                <div key={p.id} className="flex justify-between border-b border-slate-100 py-1">
                  <span>Page {i + 1} · {p.documentId?.slice(0, 8)}</span>
                  <b className={(p.serverQuality?.score ?? 0) < 50 ? 'text-amber-600' : 'text-emerald-600'}>
                    {p.serverQuality?.grade ?? p.quality.grade} · {p.serverQuality?.score ?? p.quality.score}
                  </b>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <h4 className="font-bold text-sm flex items-center gap-1.5">
            <AlertTriangle size={14} className="text-amber-600" /> Quality report
          </h4>
          <div className="mt-2 text-xs space-y-1">
            <div className="flex justify-between"><span>Pages captured</span><b>{uploaded.length}</b></div>
            <div className="flex justify-between"><span>Average quality</span><b>{avgQuality || '—'}</b></div>
            <div className="flex justify-between">
              <span>Low quality</span><b className={lowQuality ? 'text-amber-600' : 'text-emerald-600'}>{lowQuality}</b>
            </div>
          </div>
          <button onClick={queueOcr} disabled={!tenderId || ocrRunning}
            className="mt-3 w-full bg-navy-700 text-white rounded-xl py-2 text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-40">
            <ScanLine size={14} /> {ocrRunning ? 'Running OCR…' : 'Queue for OCR → Worker'}
          </button>
          {ocrMessage && <p className="text-xs text-slate-600 mt-1.5">{ocrMessage}</p>}
          <p className="text-xs text-slate-500 mt-1">
            Offline: queued when no signal, syncs when online without overwrites (§47)
          </p>
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

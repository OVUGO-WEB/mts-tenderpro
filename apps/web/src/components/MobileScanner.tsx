import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Camera, CameraOff, Check, Crop, Loader2, RefreshCw, RotateCw,
  SwitchCamera, Trash2, Upload, X, Zap, ZapOff, AlertTriangle, Sun, Contrast,
} from 'lucide-react'
import api from '../lib/api'

export interface CapturedPage {
  id: string
  dataUrl: string
  blob: Blob
  width: number
  height: number
  quality: LocalQuality
  uploaded: boolean
  documentId?: string
  serverQuality?: any
  error?: string
}

export interface MobileScannerProps {
  tenderId?: string
  open?: boolean
  onClose?: () => void
  onUploaded?: (pages: CapturedPage[]) => void
  autoCaptureDefault?: boolean
}

interface LocalQuality {
  sharpness: number
  brightness: number
  contrast: number
  coverage: number
  detected: boolean
  score: number
  grade: 'EXCELLENT' | 'GOOD' | 'FAIR' | 'POOR'
  hint: string
  edges: { x: number; y: number; w: number; h: number } | null
}

type Stage = 'camera' | 'preview'

const ANALYSIS_W = 160
const BLUR_THRESHOLD = 60          // client-side Laplacian variance on downscaled frame
const AUTO_CAPTURE_STABLE_FRAMES = 6

const EMPTY_QUALITY: LocalQuality = {
  sharpness: 0, brightness: 0, contrast: 0, coverage: 0,
  detected: false, score: 0, grade: 'POOR', hint: 'Starting camera…', edges: null,
}

/** Downscale a frame and compute sharpness / exposure / document bounds in one pass. */
function analyseFrame(ctx: CanvasRenderingContext2D, w: number, h: number): LocalQuality {
  let img: ImageData
  try {
    img = ctx.getImageData(0, 0, w, h)
  } catch {
    return { ...EMPTY_QUALITY, hint: 'Frame unavailable' }
  }
  const px = img.data
  const n = w * h
  const gray = new Float32Array(n)
  let sum = 0
  for (let i = 0; i < n; i++) {
    const o = i * 4
    const g = 0.299 * px[o] + 0.587 * px[o + 1] + 0.114 * px[o + 2]
    gray[i] = g
    sum += g
  }
  const brightness = sum / n
  let varSum = 0
  for (let i = 0; i < n; i++) varSum += (gray[i] - brightness) ** 2
  const contrast = Math.sqrt(varSum / n)

  // Laplacian variance (sharpness) + edge magnitude profiles (document bounds)
  const cols = new Float32Array(w)
  const rows = new Float32Array(h)
  let lapSum = 0
  let lapSqSum = 0
  let count = 0
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const i = y * w + x
      const lap = gray[i - 1] + gray[i + 1] + gray[i - w] + gray[i + w] - 4 * gray[i]
      lapSum += lap
      lapSqSum += lap * lap
      count++
      const mag = Math.abs(lap)
      if (mag > 18) { cols[x] += mag; rows[y] += mag }
    }
  }
  const lapMean = count ? lapSum / count : 0
  const sharpness = count ? lapSqSum / count - lapMean * lapMean : 0

  const bounds = (profile: Float32Array) => {
    let peak = 0
    for (let i = 0; i < profile.length; i++) if (profile[i] > peak) peak = profile[i]
    if (peak <= 0) return null
    const cut = peak * 0.14
    let lo = 0
    let hi = profile.length - 1
    while (lo < profile.length && profile[lo] < cut) lo++
    while (hi > lo && profile[hi] < cut) hi--
    return hi > lo ? { lo, hi } : null
  }
  const bx = bounds(cols)
  const by = bounds(rows)

  let edges: LocalQuality['edges'] = null
  let coverage = 0
  if (bx && by) {
    edges = { x: bx.lo / w, y: by.lo / h, w: (bx.hi - bx.lo) / w, h: (by.hi - by.lo) / h }
    coverage = edges.w * edges.h
  }
  const detected = coverage > 0.18 && coverage < 0.995

  const sharpScore = Math.max(0, Math.min(100, (sharpness / BLUR_THRESHOLD) * 70))
  const expScore = brightness < 55 ? (brightness / 55) * 60
    : brightness > 215 ? ((255 - brightness) / 40) * 60 : 100
  const contScore = contrast < 28 ? (contrast / 28) * 60 : Math.min(100, 60 + contrast)
  const covScore = detected ? Math.min(100, (coverage / 0.55) * 100) : 40
  const score = Math.round(
    Math.max(0, Math.min(100, sharpScore * 0.4 + expScore * 0.2 + contScore * 0.2 + covScore * 0.2))
  )
  const grade: LocalQuality['grade'] =
    score >= 85 ? 'EXCELLENT' : score >= 70 ? 'GOOD' : score >= 50 ? 'FAIR' : 'POOR'

  let hint = 'Ready — hold steady'
  if (sharpness < BLUR_THRESHOLD) hint = 'Blurry — hold the device steady'
  else if (brightness < 55) hint = 'Too dark — add light or use the torch'
  else if (brightness > 215) hint = 'Too bright — reduce glare'
  else if (!detected) hint = 'Fit the whole page inside the frame'
  else if (coverage < 0.35) hint = 'Move closer to the document'

  return { sharpness, brightness, contrast, coverage, detected, score, grade, hint, edges }
}

function gradeColor(grade: LocalQuality['grade']) {
  if (grade === 'EXCELLENT' || grade === 'GOOD') return 'text-emerald-600'
  if (grade === 'FAIR') return 'text-amber-600'
  return 'text-red-600'
}

export default function MobileScanner({
  tenderId, open = true, onClose, onUploaded, autoCaptureDefault = false,
}: MobileScannerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const analysisCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const rafRef = useRef<number | null>(null)
  const stableRef = useRef(0)
  const busyRef = useRef(false)

  const [stage, setStage] = useState<Stage>('camera')
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [deviceId, setDeviceId] = useState<string>('')
  const [facing, setFacing] = useState<'environment' | 'user'>('environment')
  const [torchOn, setTorchOn] = useState(false)
  const [torchSupported, setTorchSupported] = useState(false)
  const [cameraError, setCameraError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [live, setLive] = useState<LocalQuality>(EMPTY_QUALITY)
  const [autoCapture, setAutoCapture] = useState(autoCaptureDefault)

  const [pages, setPages] = useState<CapturedPage[]>([])
  const [current, setCurrent] = useState<CapturedPage | null>(null)
  const [rotation, setRotation] = useState(0)
  const [brightness, setBrightness] = useState(100)
  const [contrast, setContrast] = useState(100)
  const [cropTight, setCropTight] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)

  const secureOk = typeof window !== 'undefined'
    && (window.isSecureContext || window.location.hostname === 'localhost')

  // ---------------------------------------------------------------- camera
  const stopCamera = useCallback(() => {
    if (rafRef.current !== null) { cancelAnimationFrame(rafRef.current); rafRef.current = null }
    streamRef.current?.getTracks().forEach(t => t.stop())
    streamRef.current = null
    setTorchOn(false)
    setTorchSupported(false)
  }, [])

  const startCamera = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError('Camera API not available in this browser')
      return
    }
    if (!secureOk) {
      setCameraError('Camera requires HTTPS (or localhost). Use file upload instead.')
      return
    }
    setStarting(true)
    setCameraError(null)
    stopCamera()
    try {
      const constraints: MediaStreamConstraints = {
        video: deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 2560 }, height: { ideal: 1440 } }
          : { facingMode: { ideal: facing }, width: { ideal: 2560 }, height: { ideal: 1440 } },
        audio: false,
      }
      const stream = await navigator.mediaDevices.getUserMedia(constraints)
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play().catch(() => undefined)
      }
      const track = stream.getVideoTracks()[0]
      const caps = (track?.getCapabilities?.() ?? {}) as any
      setTorchSupported(Boolean(caps.torch))
      if (caps.focusMode && Array.isArray(caps.focusMode) && caps.focusMode.includes('continuous')) {
        try { await track.applyConstraints({ advanced: [{ focusMode: 'continuous' } as any] }) } catch { /* optional */ }
      }
      const list = await navigator.mediaDevices.enumerateDevices()
      setDevices(list.filter(d => d.kind === 'videoinput'))
    } catch (e: any) {
      const name = e?.name || ''
      setCameraError(
        name === 'NotAllowedError' ? 'Camera permission denied — allow access or upload a file instead'
          : name === 'NotFoundError' ? 'No camera found on this device'
            : `Camera failed to start: ${e?.message || name || 'unknown error'}`
      )
    } finally {
      setStarting(false)
    }
  }, [deviceId, facing, secureOk, stopCamera])

  useEffect(() => {
    if (!open || stage !== 'camera') return
    startCamera()
    return stopCamera
  }, [open, stage, startCamera, stopCamera])

  useEffect(() => () => stopCamera(), [stopCamera])

  const toggleTorch = useCallback(async () => {
    const track = streamRef.current?.getVideoTracks()[0]
    if (!track) return
    try {
      await track.applyConstraints({ advanced: [{ torch: !torchOn } as any] })
      setTorchOn(v => !v)
    } catch {
      setTorchSupported(false)
    }
  }, [torchOn])

  // ------------------------------------------------------------ capture
  const capture = useCallback((quality: LocalQuality) => {
    const video = videoRef.current
    const canvas = captureCanvasRef.current
    if (!video || !canvas || !video.videoWidth) return
    const vw = video.videoWidth
    const vh = video.videoHeight

    let sx = 0, sy = 0, sw = vw, sh = vh
    if (cropTight && quality.edges && quality.detected) {
      const pad = 0.02
      sx = Math.max(0, Math.round((quality.edges.x - pad) * vw))
      sy = Math.max(0, Math.round((quality.edges.y - pad) * vh))
      sw = Math.min(vw - sx, Math.round((quality.edges.w + pad * 2) * vw))
      sh = Math.min(vh - sy, Math.round((quality.edges.h + pad * 2) * vh))
      if (sw < 64 || sh < 64) { sx = 0; sy = 0; sw = vw; sh = vh }
    }
    canvas.width = sw
    canvas.height = sh
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, sx, sy, sw, sh, 0, 0, sw, sh)
    canvas.toBlob(blob => {
      if (!blob) return
      const page: CapturedPage = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        dataUrl: canvas.toDataURL('image/png'),
        blob, width: sw, height: sh, quality, uploaded: false,
      }
      setCurrent(page)
      setRotation(0); setBrightness(100); setContrast(100)
      setStage('preview')
      stopCamera()
    }, 'image/png')
  }, [cropTight, stopCamera])

  // ------------------------------------------------------- analysis loop
  useEffect(() => {
    if (!open || stage !== 'camera') return
    let cancelled = false

    const tick = () => {
      if (cancelled) return
      const video = videoRef.current
      const canvas = analysisCanvasRef.current
      if (video && canvas && video.videoWidth && video.readyState >= 2) {
        const ratio = video.videoHeight / video.videoWidth
        const w = ANALYSIS_W
        const h = Math.max(1, Math.round(w * ratio))
        canvas.width = w; canvas.height = h
        const ctx = canvas.getContext('2d', { willReadFrequently: true })
        if (ctx) {
          ctx.drawImage(video, 0, 0, w, h)
          const q = analyseFrame(ctx, w, h)
          setLive(q)
          if (autoCapture && !busyRef.current && q.detected && q.score >= 70) {
            stableRef.current += 1
            if (stableRef.current >= AUTO_CAPTURE_STABLE_FRAMES) {
              stableRef.current = 0
              busyRef.current = true
              capture(q)
              setTimeout(() => { busyRef.current = false }, 1200)
            }
          } else {
            stableRef.current = 0
          }
        }
      }
      rafRef.current = requestAnimationFrame(tick)
    }
    rafRef.current = requestAnimationFrame(tick)
    return () => { cancelled = true; if (rafRef.current !== null) cancelAnimationFrame(rafRef.current) }
  }, [open, stage, autoCapture, capture])

  // ------------------------------------------------------------ editing
  const applyEdits = useCallback(async (page: CapturedPage): Promise<CapturedPage> => {
    if (rotation === 0 && brightness === 100 && contrast === 100) return page
    const img = new Image()
    img.src = page.dataUrl
    await new Promise<void>((res, rej) => { img.onload = () => res(); img.onerror = () => rej(new Error('decode failed')) })
    const canvas = document.createElement('canvas')
    const swap = rotation % 180 !== 0
    canvas.width = swap ? img.height : img.width
    canvas.height = swap ? img.width : img.height
    const ctx = canvas.getContext('2d')
    if (!ctx) return page
    ctx.filter = `brightness(${brightness}%) contrast(${contrast}%)`
    ctx.translate(canvas.width / 2, canvas.height / 2)
    ctx.rotate((rotation * Math.PI) / 180)
    ctx.drawImage(img, -img.width / 2, -img.height / 2)
    const blob = await new Promise<Blob | null>(res => canvas.toBlob(res, 'image/png'))
    if (!blob) return page
    return { ...page, blob, dataUrl: canvas.toDataURL('image/png'), width: canvas.width, height: canvas.height }
  }, [rotation, brightness, contrast])

  const retake = useCallback(() => {
    setCurrent(null); setUploadError(null); setStage('camera')
  }, [])

  const keepPage = useCallback(async () => {
    if (!current) return
    const edited = await applyEdits(current)
    setPages(p => [...p, edited])
    setCurrent(null)
    setStage('camera')
  }, [current, applyEdits])

  const removePage = useCallback((id: string) => {
    setPages(p => p.filter(x => x.id !== id))
  }, [])

  // ------------------------------------------------------------- upload
  const uploadAll = useCallback(async () => {
    if (!tenderId) { setUploadError('Select a tender before uploading'); return }
    const pending = pages.filter(p => !p.uploaded)
    if (!pending.length) { setUploadError('Nothing to upload'); return }
    setUploading(true); setUploadError(null)
    const done: CapturedPage[] = []
    try {
      for (let i = 0; i < pending.length; i++) {
        const page = pending[i]
        const form = new FormData()
        form.append('tender_id', tenderId)
        form.append('file', page.blob, `scan_page_${i + 1}.png`)
        form.append('page_number', String(i + 1))
        form.append('source', facing === 'user' ? 'front-camera' : 'camera')
        form.append('preprocess', 'true')
        form.append('crop', String(!cropTight))
        try {
          const { data } = await api.post('/api/v1/scanner/upload', form, {
            headers: { 'Content-Type': 'multipart/form-data' },
          })
          const updated = { ...page, uploaded: true, documentId: data.id, serverQuality: data.quality_after }
          done.push(updated)
          setPages(prev => prev.map(p => (p.id === page.id ? updated : p)))
        } catch (e: any) {
          const msg = e?.response?.data?.detail || e?.message || 'Upload failed'
          setPages(prev => prev.map(p => (p.id === page.id ? { ...p, error: msg } : p)))
          throw new Error(msg)
        }
      }
      onUploaded?.(done)
    } catch (e: any) {
      setUploadError(e?.message || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }, [pages, tenderId, facing, cropTight, onUploaded])

  const pendingCount = useMemo(() => pages.filter(p => !p.uploaded).length, [pages])
  const previewFilter = `brightness(${brightness}%) contrast(${contrast}%)`

  if (!open) return null

  return (
    <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200">
        <div className="flex items-center gap-2">
          <Camera size={16} className="text-navy-700" />
          <h3 className="font-bold text-sm">Document Scanner</h3>
          {!tenderId && <span className="text-xs text-amber-600 font-semibold">• No tender selected</span>}
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">{pages.length} page{pages.length === 1 ? '' : 's'}</span>
          {onClose && (
            <button onClick={() => { stopCamera(); onClose() }} aria-label="Close scanner"
              className="p-1.5 rounded-lg hover:bg-slate-100"><X size={16} /></button>
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-4 p-4">
        {/* ---------------------------------------------------- viewport */}
        <div className="lg:col-span-2">
          <div className="relative bg-slate-900 rounded-xl overflow-hidden aspect-[4/3]">
            {stage === 'camera' && (
              <>
                <video ref={videoRef} playsInline muted autoPlay
                  className="absolute inset-0 w-full h-full object-cover" />
                {/* edge-detection guide */}
                <div className="absolute inset-0 pointer-events-none">
                  <div
                    className={`absolute border-2 rounded-lg transition-all duration-150 ${live.detected ? 'border-emerald-400' : 'border-white/50 border-dashed'}`}
                    style={live.edges
                      ? { left: `${live.edges.x * 100}%`, top: `${live.edges.y * 100}%`, width: `${live.edges.w * 100}%`, height: `${live.edges.h * 100}%` }
                      : { left: '8%', top: '8%', width: '84%', height: '84%' }}
                  >
                    <div className="absolute -top-1 -left-1 w-5 h-5 border-t-4 border-l-4 border-current rounded-tl" />
                    <div className="absolute -top-1 -right-1 w-5 h-5 border-t-4 border-r-4 border-current rounded-tr" />
                    <div className="absolute -bottom-1 -left-1 w-5 h-5 border-b-4 border-l-4 border-current rounded-bl" />
                    <div className="absolute -bottom-1 -right-1 w-5 h-5 border-b-4 border-r-4 border-current rounded-br" />
                  </div>
                </div>

                <div className="absolute top-3 left-3 bg-black/60 text-white text-xs px-2 py-1 rounded-full">
                  {live.hint}
                </div>
                <div className={`absolute top-3 right-3 text-xs font-bold px-2 py-1 rounded-full text-white ${live.detected ? 'bg-emerald-500' : 'bg-slate-600'}`}>
                  {live.detected ? '● Detected' : '○ Searching'} · {live.score}
                </div>

                {(cameraError || starting) && (
                  <div className="absolute inset-0 grid place-items-center bg-slate-900/90 px-6 text-center">
                    {starting ? (
                      <div className="text-white text-sm flex items-center gap-2">
                        <Loader2 size={16} className="animate-spin" /> Starting camera…
                      </div>
                    ) : (
                      <div className="max-w-sm">
                        <CameraOff size={28} className="mx-auto text-amber-400" />
                        <p className="text-white text-sm mt-2">{cameraError}</p>
                        <button onClick={startCamera}
                          className="mt-3 bg-white text-slate-900 rounded-xl px-3 py-1.5 text-xs font-bold inline-flex items-center gap-1">
                          <RefreshCw size={12} /> Retry
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <div className="absolute bottom-4 inset-x-0 flex items-center justify-center gap-4">
                  {devices.length > 1 && (
                    <button
                      onClick={() => {
                        const idx = devices.findIndex(d => d.deviceId === deviceId)
                        const next = devices[(idx + 1 + devices.length) % devices.length]
                        setDeviceId(next?.deviceId || '')
                        setFacing(f => (f === 'environment' ? 'user' : 'environment'))
                      }}
                      title="Switch camera" aria-label="Switch camera"
                      className="w-11 h-11 rounded-full bg-black/50 text-white grid place-items-center">
                      <SwitchCamera size={18} />
                    </button>
                  )}
                  <button onClick={() => capture(live)} disabled={!!cameraError || starting}
                    aria-label="Capture page"
                    className="w-16 h-16 rounded-full bg-white shadow-lg grid place-items-center border-4 border-slate-200 disabled:opacity-40">
                    <div className="w-11 h-11 rounded-full bg-navy-700" />
                  </button>
                  {torchSupported && (
                    <button onClick={toggleTorch} title="Torch" aria-label="Toggle torch"
                      className={`w-11 h-11 rounded-full grid place-items-center ${torchOn ? 'bg-amber-400 text-slate-900' : 'bg-black/50 text-white'}`}>
                      {torchOn ? <Zap size={18} /> : <ZapOff size={18} />}
                    </button>
                  )}
                </div>
              </>
            )}

            {stage === 'preview' && current && (
              <div className="absolute inset-0 grid place-items-center bg-slate-950 p-3">
                <img src={current.dataUrl} alt="Captured page preview"
                  className="max-w-full max-h-full object-contain transition-transform"
                  style={{ transform: `rotate(${rotation}deg)`, filter: previewFilter }} />
              </div>
            )}
          </div>

          {/* controls */}
          {stage === 'camera' ? (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <label className="flex items-center gap-2 text-sm font-semibold">
                <input type="checkbox" checked={autoCapture} onChange={e => setAutoCapture(e.target.checked)} />
                Auto-capture when detected
              </label>
              <label className="flex items-center gap-2 text-sm font-semibold">
                <input type="checkbox" checked={cropTight} onChange={e => setCropTight(e.target.checked)} />
                Crop to detected edges
              </label>
              <div className="text-xs text-slate-500">
                Sharpness {Math.round(live.sharpness)} · Light {Math.round(live.brightness)} ·{' '}
                <span className={gradeColor(live.grade)}>{live.grade}</span>
              </div>
            </div>
          ) : (
            <div className="mt-3 space-y-3 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <div className="flex flex-wrap gap-2">
                <button onClick={() => setRotation(r => (r + 90) % 360)}
                  className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold flex items-center gap-1">
                  <RotateCw size={12} /> Rotate
                </button>
                <button onClick={() => setCropTight(v => !v)}
                  className={`border rounded-xl px-3 py-1.5 text-xs font-bold flex items-center gap-1 ${cropTight ? 'border-navy-700 bg-navy-50 text-navy-700' : 'border-slate-200 bg-white'}`}>
                  <Crop size={12} /> Auto-crop {cropTight ? 'on' : 'off'}
                </button>
                <button onClick={retake}
                  className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold flex items-center gap-1">
                  <Trash2 size={12} /> Retake
                </button>
                <button onClick={keepPage}
                  className="bg-navy-700 text-white rounded-xl px-3 py-1.5 text-xs font-bold flex items-center gap-1 ml-auto">
                  <Check size={12} /> Keep page
                </button>
              </div>
              <div className="grid sm:grid-cols-2 gap-3">
                <label className="text-xs font-semibold flex items-center gap-2">
                  <Sun size={12} /> Brightness
                  <input type="range" min={50} max={180} value={brightness} className="flex-1"
                    onChange={e => setBrightness(Number(e.target.value))} />
                  <span className="w-10 text-right tabular-nums">{brightness}%</span>
                </label>
                <label className="text-xs font-semibold flex items-center gap-2">
                  <Contrast size={12} /> Contrast
                  <input type="range" min={50} max={200} value={contrast} className="flex-1"
                    onChange={e => setContrast(Number(e.target.value))} />
                  <span className="w-10 text-right tabular-nums">{contrast}%</span>
                </label>
              </div>
              {current && current.quality.grade === 'POOR' && (
                <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2 py-1.5 flex items-center gap-1.5">
                  <AlertTriangle size={12} /> Low capture quality — {current.quality.hint}. Consider retaking.
                </div>
              )}
            </div>
          )}
        </div>

        {/* ------------------------------------------------------ sidebar */}
        <div className="space-y-3">
          <div className="bg-white border border-slate-200 rounded-xl p-3">
            <h4 className="font-bold text-sm">Captured pages</h4>
            {pages.length === 0 ? (
              <p className="text-xs text-slate-500 mt-2">No pages yet — capture or upload a file below.</p>
            ) : (
              <div className="mt-2 space-y-1.5 max-h-64 overflow-y-auto">
                {pages.map((p, i) => (
                  <div key={p.id} className="flex items-center gap-2 border border-slate-200 rounded-xl p-2">
                    <img src={p.dataUrl} alt={`Page ${i + 1}`} className="w-10 h-12 object-cover rounded border border-slate-200" />
                    <div className="flex-1 min-w-0">
                      <div className="text-xs font-bold">Page {i + 1}</div>
                      <div className={`text-xs ${p.error ? 'text-red-600' : p.uploaded ? 'text-emerald-600' : gradeColor(p.quality.grade)}`}>
                        {p.error ? p.error : p.uploaded ? '✓ Uploaded' : `${p.quality.grade} · ${p.quality.score}`}
                      </div>
                    </div>
                    <button onClick={() => removePage(p.id)} aria-label={`Remove page ${i + 1}`}
                      className="text-xs border border-slate-200 rounded-lg px-2 py-1">
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-3">
            <label className="text-xs font-semibold text-slate-600">Or import a file / desktop scanner output</label>
            <input type="file" accept="image/*" capture="environment" className="mt-1.5 w-full text-xs"
              onChange={async e => {
                const f = e.target.files?.[0]
                if (!f) return
                const dataUrl = await new Promise<string>(res => {
                  const fr = new FileReader()
                  fr.onload = () => res(String(fr.result))
                  fr.readAsDataURL(f)
                })
                setPages(p => [...p, {
                  id: `${Date.now()}-file`, dataUrl, blob: f, width: 0, height: 0,
                  quality: { ...EMPTY_QUALITY, score: 70, grade: 'GOOD', hint: 'Imported file' },
                  uploaded: false,
                }])
                e.target.value = ''
              }} />
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-3">
            <button onClick={uploadAll} disabled={uploading || !pendingCount || !tenderId}
              className="w-full bg-navy-700 text-white rounded-xl py-2 text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-40">
              {uploading ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
              Upload {pendingCount || ''} page{pendingCount === 1 ? '' : 's'} → OCR
            </button>
            {uploadError && (
              <p className="text-xs text-red-600 mt-1.5 flex items-center gap-1">
                <AlertTriangle size={12} /> {uploadError}
              </p>
            )}
            <p className="text-xs text-slate-500 mt-1.5">
              Server applies deskew, denoise and contrast enhancement. The original capture is always retained.
            </p>
          </div>
        </div>
      </div>

      <canvas ref={analysisCanvasRef} className="hidden" />
      <canvas ref={captureCanvasRef} className="hidden" />
    </div>
  )
}

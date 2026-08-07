import { useState } from 'react'
import { Camera, Check, RotateCcw, Trash2, AlertTriangle, Layers } from 'lucide-react'

export default function Scan(){
  const [pages,setPages]=useState(3)
  const [auto,setAuto]=useState(true)
  return (
    <div className="max-w-[1200px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Camera Scanner</h1>
        <p className="text-sm text-slate-500 mt-1">Professional document capture — edge detection, perspective correction, deskew, batch (§35)</p>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2">
          <div className="bg-slate-900 rounded-xl overflow-hidden border border-slate-800">
            <div className="h-[420px] relative flex items-center justify-center bg-gradient-to-br from-slate-800 to-slate-900">
              <div className="absolute inset-4 border-2 border-emerald-400 rounded-xl" style={{boxShadow:'0 0 0 9999px rgba(0,0,0,0.4)'}}>
                <div className="absolute -top-2 -left-2 w-4 h-4 border-t-4 border-l-4 border-emerald-400 rounded-tl-lg" />
                <div className="absolute -top-2 -right-2 w-4 h-4 border-t-4 border-r-4 border-emerald-400 rounded-tr-lg" />
                <div className="absolute -bottom-2 -left-2 w-4 h-4 border-b-4 border-l-4 border-emerald-400 rounded-bl-lg" />
                <div className="absolute -bottom-2 -right-2 w-4 h-4 border-b-4 border-r-4 border-emerald-400 rounded-br-lg" />
                <div className="absolute inset-0 grid place-items-center">
                  <div className="bg-white/95 rounded-xl p-4 w-[220px] text-center shadow-xl">
                    <div className="text-xs tracking-widest font-bold text-slate-500">DOCUMENT DETECTED</div>
                    <div className="font-black mt-1">TENDER PAGE</div>
                    <div className="text-xs text-slate-500">Auto capture ON</div>
                  </div>
                </div>
              </div>
              <div className="absolute bottom-4 inset-x-4 flex justify-center gap-3">
                <button className="w-14 h-14 rounded-full bg-white shadow-lg grid place-items-center border-4 border-slate-200"><div className="w-10 h-10 rounded-full bg-navy-700" /></button>
              </div>
              <div className="absolute top-3 left-3 bg-black/60 text-white text-xs px-2 py-1 rounded-full">Auto capture ON • Quality ✓</div>
              <div className="absolute top-3 right-3 bg-emerald-500 text-white text-xs font-bold px-2 py-1 rounded-full">● Detected</div>
            </div>
            <div className="p-3 bg-white flex justify-between items-center">
              <div className="flex gap-2">
                <button className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold flex items-center gap-1"><RotateCcw size={12} /> Rotate</button>
                <button className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold">Crop</button>
                <button className="border border-slate-200 bg-white rounded-xl px-3 py-1.5 text-xs font-bold flex items-center gap-1"><Trash2 size={12} /> Delete</button>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-500">{pages} pages</span>
                <button onClick={()=>setPages(p=>p+1)} className="bg-navy-700 text-white rounded-xl px-3 py-1.5 text-xs font-bold">Add page</button>
              </div>
            </div>
          </div>
          <div className="mt-3 bg-white border border-slate-200 rounded-xl p-3 flex items-center justify-between">
            <label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={auto} onChange={e=>setAuto(e.target.checked)} /> Auto capture</label>
            <span className="text-xs text-slate-500">Manual capture • Page preview • Reorder • Retake • Quality warning</span>
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm flex items-center gap-1.5"><Layers size={14} /> Pages: {pages}</h3>
            <div className="mt-2 space-y-1.5">
              {Array.from({length:pages}).map((_,i)=>(
                <div key={i} className="flex items-center gap-2 border border-slate-200 rounded-xl p-2">
                  <div className="w-10 h-12 bg-slate-100 border border-slate-200 rounded grid place-items-center text-[10px] font-bold">P{i+1}</div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-bold">Page {i+1}</div>
                    <div className={`text-xs ${i===1?'text-amber-600':'text-emerald-600'}`}>{i===1?'⚠ Review required':'✓ High Confidence'}</div>
                  </div>
                  <button className="text-xs border border-slate-200 rounded-lg px-2 py-1">Retake</button>
                </div>
              ))}
            </div>
            <div className="mt-3 flex gap-1 text-xs">
              <span className="px-2 py-1 rounded-full bg-emerald-50 border border-emerald-200 font-bold">✓ {pages-1} High</span>
              <span className="px-2 py-1 rounded-full bg-amber-50 border border-amber-200 font-bold">⚠ 1 Review</span>
              <span className="px-2 py-1 rounded-full bg-slate-50 border">○ 0 Failed</span>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h4 className="font-bold text-sm flex items-center gap-1.5"><AlertTriangle size={14} className="text-amber-600" /> Quality</h4>
            <div className="mt-2 text-xs space-y-1">
              <div className="flex justify-between"><span>Pages captured</span><b>42</b></div>
              <div className="flex justify-between"><span>In sequence</span><b>42</b></div>
              <div className="flex justify-between"><span>Low quality</span><b className="text-amber-600">2</b></div>
              <div className="flex justify-between"><span>Missing risk</span><b className="text-emerald-600">None</b></div>
            </div>
            <button className="mt-3 w-full bg-navy-700 text-white rounded-xl py-2 text-sm font-bold">Queue for OCR → Worker</button>
            <p className="text-xs text-slate-500 mt-1">Offline: queued when no signal, syncs when online without overwrites (§47)</p>
          </div>
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

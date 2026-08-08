import { useState } from 'react'
import { Check, ChevronDown, ChevronUp, Loader2, ScanLine, FileSearch, Link2, Calculator, FileCheck2, AlertTriangle } from 'lucide-react'
import { STAGE_ORDER, STAGE_LABEL, STAGE_HINT, type StageKey, type StageState } from '../lib/autopilot'

const ICONS: Record<StageKey, any> = {
  SCANNING: ScanLine,
  EXTRACTING: FileSearch,
  MATCHING: Link2,
  PRICING: Calculator,
  DRAFT_READY: FileCheck2,
}

export interface PipelineProgressProps {
  stage: StageKey
  state?: StageState
  detail?: Partial<Record<StageKey, string>>
  onRefresh?: () => void
  className?: string
}

export default function PipelineProgress({ stage, state = 'RUNNING', detail, onRefresh, className }: PipelineProgressProps) {
  const [expanded, setExpanded] = useState(false)
  const activeIndex = STAGE_ORDER.indexOf(stage)
  const complete = state === 'DONE' && stage === 'DRAFT_READY'
  const failed = state === 'FAILED'
  const pct = complete ? 100 : Math.max(4, ((activeIndex + (state === 'RUNNING' ? 0.5 : 1)) / STAGE_ORDER.length) * 100)

  return (
    <div className={`bg-white border border-slate-200 rounded-2xl shadow-card overflow-hidden ${className || ''}`}>
      <div className="p-4 md:p-5">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="small">AUTO-PILOT PIPELINE</span>
            {failed ? (
              <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-full border bg-red-50 border-red-200 text-red-700">
                <AlertTriangle size={11} /> FAILED
              </span>
            ) : complete ? (
              <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-full border bg-emerald-50 border-emerald-200 text-emerald-700">
                <Check size={11} /> DRAFT READY
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-full border bg-navy-50 border-blue-200 text-navy-700">
                <Loader2 size={11} className="animate-spin" /> {STAGE_LABEL[stage].toUpperCase()}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {onRefresh && (
              <button onClick={onRefresh} className="text-[11px] font-bold text-navy-700 hover:underline">Refresh</button>
            )}
            <button
              onClick={() => setExpanded(v => !v)}
              aria-expanded={expanded}
              className="inline-flex items-center gap-1 text-[11px] font-bold text-slate-500 hover:text-slate-900"
            >
              {expanded ? 'Hide' : 'Details'} {expanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
            </button>
          </div>
        </div>

        {/* Track */}
        <div className="relative mt-5">
          <div className="absolute left-0 right-0 top-[15px] h-[3px] bg-slate-100 rounded-full" />
          <div
            className={`absolute left-0 top-[15px] h-[3px] rounded-full transition-all duration-700 ease-out ${failed ? 'bg-red-500' : complete ? 'bg-emerald-500' : 'bg-navy-700'}`}
            style={{ width: `${pct}%` }}
          />
          <ol className="relative grid grid-cols-5 gap-1">
            {STAGE_ORDER.map((s, i) => {
              const Icon = ICONS[s]
              const done = i < activeIndex || complete
              const current = i === activeIndex && !complete
              const err = current && failed
              return (
                <li key={s} className="flex flex-col items-center text-center">
                  <div
                    className={`w-8 h-8 rounded-full grid place-items-center border-2 bg-white transition-all duration-500
                      ${err ? 'border-red-500 text-red-600'
                        : done ? 'border-emerald-500 text-emerald-600'
                        : current ? 'border-navy-700 text-navy-700 shadow-[0_0_0_4px_rgba(13,42,84,0.10)] scale-105'
                        : 'border-slate-200 text-slate-300'}`}
                  >
                    {err ? <AlertTriangle size={14} />
                      : done ? <Check size={15} strokeWidth={3} />
                      : current ? <Loader2 size={14} className="animate-spin" />
                      : <Icon size={14} />}
                  </div>
                  <span className={`mt-2 text-[11px] leading-tight font-bold ${current ? 'text-navy-700' : done ? 'text-slate-700' : 'text-slate-400'}`}>
                    {STAGE_LABEL[s]}
                  </span>
                </li>
              )
            })}
          </ol>
        </div>
      </div>

      {expanded && (
        <div className="border-t border-slate-100 bg-slate-50 px-4 md:px-5 py-3 space-y-2 slide-down">
          {STAGE_ORDER.map((s, i) => {
            const done = i < activeIndex || complete
            const current = i === activeIndex && !complete
            return (
              <div key={s} className="flex gap-3 text-xs">
                <span className={`mt-0.5 w-2 h-2 rounded-full shrink-0 ${done ? 'bg-emerald-500' : current ? 'bg-navy-700 animate-pulse' : 'bg-slate-300'}`} />
                <div className="min-w-0">
                  <div className="font-bold text-slate-800">
                    {STAGE_LABEL[s]}
                    <span className="ml-2 font-medium text-slate-400">{done ? 'Complete' : current ? 'In progress' : 'Waiting'}</span>
                  </div>
                  <div className="text-slate-500 leading-snug">{detail?.[s] || STAGE_HINT[s]}</div>
                </div>
              </div>
            )
          })}
          <div className="pt-1 text-[10px] text-slate-400">
            Financial totals are calculated in code, never by the language model. Every extracted field keeps its source evidence.
          </div>
        </div>
      )}
    </div>
  )
}

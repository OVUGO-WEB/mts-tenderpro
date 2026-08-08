import api from './api'

export type Confidence = 'VERIFIED' | 'PROVISIONAL' | 'UNKNOWN'
export type Priority = 'HIGH' | 'MEDIUM' | 'LOW'
export type StageKey = 'SCANNING' | 'EXTRACTING' | 'MATCHING' | 'PRICING' | 'DRAFT_READY'
export type StageState = 'PENDING' | 'RUNNING' | 'DONE' | 'FAILED'

export const STAGE_ORDER: StageKey[] = ['SCANNING', 'EXTRACTING', 'MATCHING', 'PRICING', 'DRAFT_READY']

export const STAGE_LABEL: Record<StageKey, string> = {
  SCANNING: 'Scanning',
  EXTRACTING: 'Extracting',
  MATCHING: 'Matching',
  PRICING: 'Pricing',
  DRAFT_READY: 'Draft Ready',
}

export const STAGE_HINT: Record<StageKey, string> = {
  SCANNING: 'Reading uploaded documents, checking page quality and detecting duplicates.',
  EXTRACTING: 'Pulling tender fields, requirements and BOQ tables with page-level evidence.',
  MATCHING: 'Normalising BOQ descriptions and matching them to suppliers and price memory.',
  PRICING: 'Applying verified prices, landed cost, VAT (15%) and margin — never estimated by AI.',
  DRAFT_READY: 'Draft report compiled. Review unknowns before submission.',
}

export interface Evidence {
  field: string
  value: string
  confidence: number
  document: string
  page: number
  section: string
  status: string
  table?: string | null
  row?: string | number | null
}

export interface BoqLine {
  id: string
  item_number: string | null
  description: string
  specification: string | null
  unit: string | null
  quantity: number | null
  unit_price: number | null
  total_price: number | null
  status: string
  source_page: number | null
  confidence: number | null
  band: Confidence
}

export interface SupplierRef {
  id: string
  company_name: string
  contact_person: string | null
  phone: string | null
  whatsapp: string | null
  email: string | null
  location: string | null
  product_categories: string | null
  reliability_score: number | null
  response_rate: string | null
}

export interface SupplierPlanRow {
  category: string
  supplier: SupplierRef | null
  itemCount: number
  rationale: string
  coverage: Confidence
}

export interface ComplianceRow {
  id: string
  requirement: string
  mandatory: boolean
  status: string
  band: 'ok' | 'expiring' | 'expired' | 'missing' | 'review'
  expiry_date: string | null
  source_page: number | null
}

export interface OpenItem {
  id: string
  kind: 'BOQ_UNKNOWN' | 'BOQ_PROVISIONAL' | 'COMPLIANCE' | 'CONFLICT' | 'DOCUMENT'
  title: string
  detail: string
  priority: Priority
  boqItemId?: string
  suggestedSupplier?: SupplierRef | null
}

export interface DraftReport {
  tender: any
  stage: StageKey
  stageState: StageState
  documents: any[]
  boq: BoqLine[]
  coverage: { total: number; verified: number; provisional: number; unknown: number; matchedPct: number }
  pricing: {
    subtotal: number
    vat: number
    total: number
    vatRate: number
    avgMargin: number
    flags: { level: Priority; message: string }[]
  }
  suppliers: SupplierRef[]
  supplierPlan: SupplierPlanRow[]
  compliance: ComplianceRow[]
  complianceSummary: Record<string, number>
  openItems: OpenItem[]
  evidence: Evidence[]
  overallConfidence: number
  generatedAt: string
}

export const VAT_RATE = 0.15
export const TARGET_MARGIN = 0.15

export function bandOf(item: { unit_price: number | null; confidence: number | null }): Confidence {
  if (item.unit_price == null) return 'UNKNOWN'
  const c = item.confidence ?? 0
  if (c >= 0.85) return 'VERIFIED'
  return 'PROVISIONAL'
}

export function bandStyle(band: Confidence) {
  if (band === 'VERIFIED') return { chip: 'bg-emerald-50 border-emerald-200 text-emerald-700', bar: 'bg-emerald-500', dot: 'bg-emerald-500' }
  if (band === 'PROVISIONAL') return { chip: 'bg-amber-50 border-amber-200 text-amber-800', bar: 'bg-amber-500', dot: 'bg-amber-500' }
  return { chip: 'bg-red-50 border-red-200 text-red-700', bar: 'bg-red-500', dot: 'bg-red-500' }
}

export function priorityStyle(p: Priority) {
  if (p === 'HIGH') return 'bg-red-50 border-red-200 text-red-700'
  if (p === 'MEDIUM') return 'bg-amber-50 border-amber-200 text-amber-800'
  return 'bg-slate-50 border-slate-200 text-slate-600'
}

export function complianceBand(status: string): ComplianceRow['band'] {
  if (status === 'PASS' || status === 'MANUALLY_CONFIRMED') return 'ok'
  if (status === 'EXPIRING') return 'expiring'
  if (status === 'EXPIRED') return 'expired'
  if (status === 'MISSING' || status === 'FAIL') return 'missing'
  return 'review'
}

export function telLink(phone: string | null | undefined): string | null {
  if (!phone) return null
  const digits = phone.replace(/[^\d+]/g, '')
  if (!digits) return null
  if (digits.startsWith('+')) return `tel:${digits}`
  if (digits.startsWith('264')) return `tel:+${digits}`
  if (digits.startsWith('0')) return `tel:+264${digits.slice(1)}`
  return `tel:+264${digits}`
}

export function waLink(supplier: SupplierRef): string | null {
  const raw = supplier.whatsapp || supplier.phone
  const t = telLink(raw)
  return t ? `https://wa.me/${t.replace('tel:+', '')}` : null
}

export function categoriesOf(s: SupplierRef): string[] {
  if (!s.product_categories) return ['General']
  return s.product_categories.split(/[,;|]/).map(x => x.trim()).filter(Boolean)
}

function guessCategory(description: string): string {
  const d = description.toLowerCase()
  const rules: [RegExp, string][] = [
    [/cement|concrete|brick|sand|aggregate|block/, 'Building Materials'],
    [/pipe|valve|plumb|water|tap|geyser/, 'Plumbing'],
    [/cable|wire|switch|socket|electric|db board|light/, 'Electrical'],
    [/paint|varnish|coating|primer/, 'Paint & Coatings'],
    [/steel|beam|reinforc|rebar|mesh|welding/, 'Steel & Metals'],
    [/timber|wood|board|plywood|door|window/, 'Timber & Joinery'],
    [/labour|install|service|transport|delivery|hire/, 'Services & Labour'],
    [/ppe|safety|helmet|glove|boot|overall/, 'Safety & PPE'],
    [/computer|laptop|printer|toner|stationery|office/, 'Office & IT'],
  ]
  for (const [re, cat] of rules) if (re.test(d)) return cat
  return 'General Supply'
}

function pickSupplier(category: string, suppliers: SupplierRef[]): SupplierRef | null {
  const matches = suppliers.filter(s => categoriesOf(s).some(c =>
    c.toLowerCase().includes(category.toLowerCase().split(' ')[0]) ||
    category.toLowerCase().includes(c.toLowerCase().split(' ')[0])
  ))
  const pool = matches.length ? matches : suppliers
  if (!pool.length) return null
  return [...pool].sort((a, b) => (b.reliability_score ?? 0) - (a.reliability_score ?? 0))[0]
}

function rationaleFor(s: SupplierRef | null, category: string, itemCount: number): string {
  if (!s) return `No supplier on record for ${category} — add a supplier or send an open RFQ.`
  const bits: string[] = []
  if (s.reliability_score != null) bits.push(`reliability ${s.reliability_score}/100`)
  if (s.response_rate) bits.push(`responds ${s.response_rate}`)
  if (s.location) bits.push(`based ${s.location}`)
  const cats = categoriesOf(s).join(', ')
  return `Covers ${itemCount} ${category} line${itemCount === 1 ? '' : 's'} (${cats})${bits.length ? ' — ' + bits.join(', ') : ''}.`
}

export function deriveStage(docs: any[], evidence: Evidence[], boq: BoqLine[]): { stage: StageKey; state: StageState } {
  if (!docs.length) return { stage: 'SCANNING', state: 'PENDING' }
  const scanned = docs.filter(d => d.ocr_status === 'DONE').length
  if (scanned < docs.length) return { stage: 'SCANNING', state: 'RUNNING' }
  if (!evidence.length) return { stage: 'EXTRACTING', state: 'RUNNING' }
  if (!boq.length) return { stage: 'MATCHING', state: 'RUNNING' }
  const unpriced = boq.filter(b => b.band === 'UNKNOWN').length
  if (unpriced > 0) return { stage: 'PRICING', state: 'RUNNING' }
  return { stage: 'DRAFT_READY', state: 'DONE' }
}

async function safe<T>(p: Promise<{ data: T }>, fallback: T): Promise<T> {
  try { return (await p).data } catch { return fallback }
}

export async function loadDraftReport(tenderId: string): Promise<DraftReport> {
  const tender = await safe<any>(api.get(`/api/v1/tenders/${tenderId}`), null)
  const [docsRes, boqRes, compRes, supRes, extRes] = await Promise.all([
    safe<any>(api.get(`/api/v1/tenders/${tenderId}/documents`), { items: [] }),
    safe<any>(api.get(`/api/v1/tenders/${tenderId}/boq`), { items: [], subtotal_excl: 0, vat: 0, grand_total: 0 }),
    safe<any>(api.get(`/api/v1/tenders/${tenderId}/compliance`), { requirements: [], summary: {} }),
    safe<any>(api.get(`/api/v1/suppliers`), { items: [] }),
    safe<any>(api.get(`/api/v1/tenders/${tenderId}/extractions`), { extractions: [] }),
  ])

  const documents: any[] = docsRes.items || []
  const suppliers: SupplierRef[] = supRes.items || []

  const boq: BoqLine[] = (boqRes.items || []).map((i: any) => ({
    id: String(i.id),
    item_number: i.item_number ?? null,
    description: i.description,
    specification: i.specification ?? null,
    unit: i.unit ?? null,
    quantity: i.quantity ?? null,
    unit_price: i.unit_price ?? null,
    total_price: i.total_price ?? null,
    status: i.status,
    source_page: i.source_page ?? null,
    confidence: i.confidence ?? null,
    band: bandOf({ unit_price: i.unit_price ?? null, confidence: i.confidence ?? null }),
  }))

  const verified = boq.filter(b => b.band === 'VERIFIED').length
  const provisional = boq.filter(b => b.band === 'PROVISIONAL').length
  const unknown = boq.filter(b => b.band === 'UNKNOWN').length
  const matchedPct = boq.length ? Math.round(((verified + provisional) / boq.length) * 100) : 0

  const subtotal = Number(boqRes.subtotal_excl || 0)
  const vat = Number(boqRes.vat || subtotal * VAT_RATE)
  const total = Number(boqRes.grand_total || subtotal + vat)

  const flags: { level: Priority; message: string }[] = []
  if (unknown > 0) flags.push({ level: 'HIGH', message: `${unknown} BOQ line${unknown === 1 ? '' : 's'} unpriced — total is incomplete and must not be submitted.` })
  if (provisional > 0) flags.push({ level: 'MEDIUM', message: `${provisional} line${provisional === 1 ? '' : 's'} priced from provisional evidence — confirm with a supplier quote.` })
  if (!boq.length) flags.push({ level: 'HIGH', message: 'No BOQ captured yet — run extraction or add lines manually.' })
  if (subtotal > 0 && tender?.estimated_value && subtotal > Number(tender.estimated_value)) {
    flags.push({ level: 'HIGH', message: 'Priced subtotal exceeds the procuring entity estimate — review margin and scope.' })
  }
  if (!suppliers.length) flags.push({ level: 'MEDIUM', message: 'No suppliers on record — supplier plan cannot be generated.' })

  const catCount = new Map<string, number>()
  for (const line of boq) {
    const c = guessCategory(line.description)
    catCount.set(c, (catCount.get(c) || 0) + 1)
  }
  const supplierPlan: SupplierPlanRow[] = [...catCount.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([category, itemCount]) => {
      const supplier = pickSupplier(category, suppliers)
      const lines = boq.filter(l => guessCategory(l.description) === category)
      const anyUnknown = lines.some(l => l.band === 'UNKNOWN')
      const allVerified = lines.every(l => l.band === 'VERIFIED')
      return {
        category,
        supplier,
        itemCount,
        rationale: rationaleFor(supplier, category, itemCount),
        coverage: !supplier || anyUnknown ? (allVerified ? 'VERIFIED' : anyUnknown ? 'UNKNOWN' : 'PROVISIONAL') : allVerified ? 'VERIFIED' : 'PROVISIONAL',
      } as SupplierPlanRow
    })

  const compliance: ComplianceRow[] = (compRes.requirements || []).map((r: any) => ({
    id: String(r.id),
    requirement: r.requirement,
    mandatory: !!r.mandatory,
    status: r.status,
    band: complianceBand(r.status),
    expiry_date: r.expiry_date ?? null,
    source_page: r.source_page ?? null,
  }))

  const evidence: Evidence[] = (extRes.extractions || []).map((e: any) => ({
    field: e.field,
    value: String(e.value ?? ''),
    confidence: Number(e.confidence ?? 0),
    document: e.document || '—',
    page: Number(e.page ?? 0),
    section: e.section || '—',
    status: e.status || 'REQUIRES_REVIEW',
    table: e.table ?? null,
    row: e.row ?? null,
  }))

  const openItems: OpenItem[] = []
  for (const line of boq) {
    if (line.band === 'UNKNOWN') {
      openItems.push({
        id: `boq-${line.id}`,
        kind: 'BOQ_UNKNOWN',
        title: `${line.item_number ? line.item_number + ' — ' : ''}${line.description}`,
        detail: `No price on record${line.quantity ? ` for ${line.quantity} ${line.unit || 'unit'}` : ''}. Send an RFQ or log a supplier call.`,
        priority: 'HIGH',
        boqItemId: line.id,
        suggestedSupplier: pickSupplier(guessCategory(line.description), suppliers),
      })
    } else if (line.band === 'PROVISIONAL') {
      openItems.push({
        id: `boq-${line.id}`,
        kind: 'BOQ_PROVISIONAL',
        title: `${line.item_number ? line.item_number + ' — ' : ''}${line.description}`,
        detail: `Priced from provisional evidence (${Math.round((line.confidence ?? 0) * 100)}% confidence). Confirm before submission.`,
        priority: 'MEDIUM',
        boqItemId: line.id,
        suggestedSupplier: pickSupplier(guessCategory(line.description), suppliers),
      })
    }
  }
  for (const c of compliance) {
    if (c.band === 'ok') continue
    openItems.push({
      id: `comp-${c.id}`,
      kind: 'COMPLIANCE',
      title: c.requirement,
      detail: c.band === 'missing' ? 'Document missing from the vault — upload before submission.'
        : c.band === 'expired' ? `Expired ${c.expiry_date || ''} — renew and re-upload.`
        : c.band === 'expiring' ? `Expires ${c.expiry_date || ''} — renew now.`
        : 'Human review required.',
      priority: c.mandatory && (c.band === 'missing' || c.band === 'expired') ? 'HIGH' : c.mandatory ? 'MEDIUM' : 'LOW',
    })
  }
  if (!documents.length) {
    openItems.push({ id: 'doc-none', kind: 'DOCUMENT', title: 'No tender documents uploaded', detail: 'Upload the tender pack so the pipeline can scan and extract.', priority: 'HIGH' })
  }
  const lowQuality = documents.filter(d => (d.ocr_confidence ?? 1) < 0.8)
  for (const d of lowQuality) {
    openItems.push({
      id: `doc-${d.id}`,
      kind: 'DOCUMENT',
      title: `Low scan quality — ${d.filename}`,
      detail: `OCR confidence ${Math.round((d.ocr_confidence ?? 0) * 100)}%. Re-scan the pages or verify extracted fields manually.`,
      priority: 'MEDIUM',
    })
  }

  const rank: Record<Priority, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 }
  openItems.sort((a, b) => rank[a.priority] - rank[b.priority])

  const evAvg = evidence.length ? evidence.reduce((s, e) => s + e.confidence, 0) / evidence.length : 0
  const boqAvg = boq.length ? (verified + provisional * 0.6) / boq.length : 0
  const compAvg = compliance.length ? compliance.filter(c => c.band === 'ok').length / compliance.length : 0
  const parts = [evAvg, boqAvg, compAvg].filter(x => x > 0)
  const overallConfidence = parts.length ? Math.round((parts.reduce((a, b) => a + b, 0) / parts.length) * 100) : 0

  const { stage, state } = deriveStage(documents, evidence, boq)

  return {
    tender,
    stage,
    stageState: state,
    documents,
    boq,
    coverage: { total: boq.length, verified, provisional, unknown, matchedPct },
    pricing: { subtotal, vat, total, vatRate: VAT_RATE, avgMargin: TARGET_MARGIN * 100, flags },
    suppliers,
    supplierPlan,
    compliance,
    complianceSummary: compRes.summary || {},
    openItems,
    evidence,
    overallConfidence,
    generatedAt: new Date().toISOString(),
  }
}

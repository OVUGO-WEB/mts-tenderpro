import { clsx, type ClassValue } from 'clsx'
export function cn(...inputs: ClassValue[]) { return clsx(inputs) }
export const currency = (v: number | null | undefined) => v==null ? '—' : `NAD ${Number(v).toLocaleString('en-NA', {minimumFractionDigits:2, maximumFractionDigits:2})}`
export const fmtDate = (d: string | null | undefined) => d ? new Date(d).toLocaleDateString('en-GB', {day:'2-digit', month:'short', year:'numeric'}) : '—'

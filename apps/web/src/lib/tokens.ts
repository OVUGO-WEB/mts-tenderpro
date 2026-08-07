// MTS TenderPro — Design Tokens (§43)
// Central system for colours, typography, spacing, radius, shadows, transitions

export const tokens = {
  color: {
    navy: {
      900: '#081830',
      800: '#0a2042',
      700: '#0d2a54', // primary
      600: '#123a73',
      50: '#eff6ff',
    },
    graphite: '#1e293b',
    slate: {
      50: '#f8fafc',
      100: '#f1f5f9',
      200: '#e2e8f0',
      300: '#cbd5e1',
      500: '#64748b',
      600: '#475569',
      700: '#334155',
      900: '#0f172a',
    },
    success: '#0e8a3e',
    successBg: '#ecfdf5',
    warn: '#c47a0a',
    warnBg: '#fffbeb',
    danger: '#dc2626',
    dangerBg: '#fef2f2',
    mutedBlue: '#2563eb',
  },
  radius: {
    sm: '8px',
    md: '12px',
    lg: '16px',
    xl: '20px',
  },
  shadow: {
    card: '0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04)',
    cardHover: '0 4px 12px rgba(0,0,0,0.08)',
    topbar: '0 1px 2px rgba(0,0,0,0.05)',
  },
  font: {
    sans: 'Inter, Geist, IBM Plex Sans, system-ui, sans-serif',
    mono: 'JetBrains Mono, ui-monospace, monospace',
  },
  status: {
    verified: { bg: '#ecfdf5', border: '#a7f3d0', text: '#065f46' },
    warning: { bg: '#fffbeb', border: '#fde68a', text: '#92400e' },
    critical: { bg: '#fef2f2', border: '#fecaca', text: '#991b1b' },
    info: { bg: '#eff6ff', border: '#bfdbfe', text: '#1e40af' },
    unknown: { bg: '#f1f5f9', border: '#e2e8f0', text: '#475569' },
  }
} as const

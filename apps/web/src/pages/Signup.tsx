import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, CheckCircle, ArrowLeft, Phone, Shield, Zap } from 'lucide-react'

export default function Signup() {
  const nav = useNavigate()
  const [form, setForm] = useState({
    full_name: '', email: '', password: '', confirm_password: '',
    company_name: '', company_registration_no: '', company_vat_no: '',
    accept_terms: false,
  })
  const [showPw, setShowPw] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const update = (k: string, v: any) => setForm(f => ({ ...f, [k]: v }))

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErr(null)
    if (form.password.length < 8) return setErr('Password must be at least 8 characters')
    if (form.password !== form.confirm_password) return setErr('Passwords do not match')
    if (!form.accept_terms) return setErr('You must accept the Terms & Conditions')
    setBusy(true)
    try {
      const r = await fetch('/api/v1/auth/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      })
      const data = await r.json()
      if (!r.ok) throw new Error(data.detail || 'Signup failed')
      localStorage.setItem('tenderpro_token', data.access_token)
      localStorage.setItem('tenderpro_user', JSON.stringify(data.user))
      nav('/dashboard')
    } catch (e: any) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 flex">
      {/* Left panel - branding */}
      <div className="hidden lg:flex lg:w-1/2 bg-gradient-to-br from-navy-900 via-navy-800 to-navy-700 p-12 flex-col justify-between">
        <div>
          <div className="text-2xl font-bold text-white">TenderPro AI</div>
          <p className="mt-2 text-white/60 text-sm">Private Tender Intelligence for Namibia</p>
        </div>
        <div className="space-y-6">
          <h2 className="text-3xl font-bold text-white leading-tight">One platform.<br />Complete procurement intelligence.</h2>
          <div className="space-y-4">
            {[
              { icon: <Shield size={18} />, text: 'Source-grounded extraction — never guesses' },
              { icon: <Zap size={18} />, text: 'Auto-pilot pipeline — upload and go' },
              { icon: <CheckCircle size={18} />, text: 'Full compliance, pricing, and bid management' },
            ].map((f, i) => (
              <div key={i} className="flex items-center gap-3 text-white/80">
                <div className="text-blue-300">{f.icon}</div>
                <span className="text-sm">{f.text}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="text-white/50 text-sm">
          Questions? <a href="tel:+264816928097" className="text-blue-300 hover:underline">+264 81 692 8097</a>
        </div>
      </div>

      {/* Right panel - form */}
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <Link to="/" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900 mb-8">
            <ArrowLeft size={14} /> Back to home
          </Link>
          <h1 className="text-2xl font-bold text-slate-900">Create your account</h1>
          <p className="mt-2 text-slate-600">NAD 250,000 onboarding + NAD 2,500/month</p>

          {err && (
            <div className="mt-4 bg-red-50 border border-red-200 rounded-xl px-4 py-3 text-sm text-red-700">{err}</div>
          )}

          <form onSubmit={submit} className="mt-8 space-y-5">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Full Name</label>
                <input value={form.full_name} onChange={e => update('full_name', e.target.value)} required
                  className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Work Email</label>
                <input type="email" value={form.email} onChange={e => update('email', e.target.value)} required
                  className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">Company Legal Name</label>
              <input value={form.company_name} onChange={e => update('company_name', e.target.value)} required
                className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Registration No</label>
                <input value={form.company_registration_no} onChange={e => update('company_registration_no', e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">VAT No</label>
                <input value={form.company_vat_no} onChange={e => update('company_vat_no', e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
              </div>
            </div>

            <div className="relative">
              <label className="block text-sm font-medium text-slate-700 mb-1.5">Password</label>
              <input type={showPw ? 'text' : 'password'} value={form.password} onChange={e => update('password', e.target.value)} required
                className="w-full rounded-xl border border-slate-300 px-4 py-2.5 pr-10 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
              <button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-3 top-[38px] text-slate-400 hover:text-slate-600">
                {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">Confirm Password</label>
              <input type={showPw ? 'text' : 'password'} value={form.confirm_password} onChange={e => update('confirm_password', e.target.value)} required
                className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy-500 focus:border-transparent" />
            </div>

            <label className="flex items-start gap-3 cursor-pointer">
              <input type="checkbox" checked={form.accept_terms} onChange={e => update('accept_terms', e.target.checked)}
                className="mt-1 rounded border-slate-300 text-navy-700 focus:ring-navy-500" />
              <span className="text-sm text-slate-600">I accept the Terms & Conditions and Privacy Policy</span>
            </label>

            <button type="submit" disabled={busy}
              className="w-full bg-navy-700 text-white font-semibold rounded-xl py-3 hover:bg-navy-800 disabled:opacity-50 transition-colors">
              {busy ? 'Creating account...' : 'Create Account'}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-600">
            Already have an account? <Link to="/login" className="text-navy-700 font-semibold hover:underline">Sign in</Link>
          </p>
        </div>
      </div>
    </div>
  )
}

import { useState } from 'react'
import api from '../lib/api'
import { useNavigate, Link } from 'react-router-dom'

export default function Login(){
  const [email,setEmail]=useState('admin@tenderpro.local')
  const [password,setPassword]=useState('Admin123!')
  const [mode,setMode]=useState<'login'|'register'>('login')
  const [fullName,setFullName]=useState('MTS Owner')
  const [err,setErr]=useState<string|null>(null)
  const [loading,setLoading]=useState(false)
  const nav=useNavigate()

  const submit=async(e:React.FormEvent)=>{
    e.preventDefault()
    setErr(null); setLoading(true)
    try{
      if(mode==='register'){
        const r=await api.post('/api/v1/auth/register',{email,password,full_name:fullName})
        localStorage.setItem('tenderpro_token', r.data.access_token)
      } else {
        const r=await api.post('/api/v1/auth/login',{email,password})
        localStorage.setItem('tenderpro_token', r.data.access_token)
      }
      nav('/dashboard')
    }catch(e:any){ setErr(e.response?.data?.detail || e.message) }
    finally{ setLoading(false) }
  }

  return (
    <div className="min-h-screen grid place-items-center bg-gradient-to-br from-[#0d2a54] via-[#123a73] to-slate-900 p-6">
      <div className="w-full max-w-[980px] grid md:grid-cols-2 gap-6 items-stretch">
        <div className="hidden md:flex flex-col justify-between bg-white/5 backdrop-blur border border-white/10 rounded-2xl p-8 text-white">
          <div>
            <div className="w-12 h-12 rounded-xl bg-white text-[#0d2a54] grid place-items-center font-black text-xl">M</div>
            <h1 className="text-3xl font-black mt-6 leading-tight">MTS TenderPro AI</h1>
            <p className="text-white/70 mt-2">Namibia-Only • Private Edition • NAD • Africa/Windhoek</p>
            <div className="mt-6 space-y-3 text-sm">
              <div className="bg-white/10 border border-white/10 rounded-xl p-3">DISCOVER → CAPTURE → READ → UNDERSTAND → QUALIFY → PRICE → SOURCE → COMPLY → PREPARE → REVIEW → SUBMIT → TRACK → LEARN</div>
              <p className="text-white/80">Evidence-driven tender OS. Every AI fact traced to page & confidence. Never invent prices.</p>
            </div>
          </div>
          <div className="text-xs text-white/50">Phase 1 Foundation — Auth • Companies • Documents • Audit • NAD</div>
        </div>
        <div className="bg-white rounded-2xl shadow-xl p-6 md:p-8">
          <h2 className="text-xl font-bold">{mode==='login' ? 'Sign in' : 'Create owner account'}</h2>
          <p className="text-sm text-slate-500 mt-1">Private internal tool — no public registration after first owner.</p>
          <div className="mt-4 flex gap-2">
            <button onClick={()=>setMode('login')} className={`px-3 py-1.5 rounded-full text-sm border ${mode==='login'?'bg-slate-900 text-white':'bg-white'}`}>Login</button>
            <button onClick={()=>setMode('register')} className={`px-3 py-1.5 rounded-full text-sm border ${mode==='register'?'bg-slate-900 text-white':'bg-white'}`}>Register (first owner)</button>
          </div>
          <form onSubmit={submit} className="mt-6 space-y-4">
            {mode==='register' && <div><label className="text-sm font-medium">Full name</label><input value={fullName} onChange={e=>setFullName(e.target.value)} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2.5" /></div>}
            <div><label className="text-sm font-medium">Email</label><input value={email} onChange={e=>setEmail(e.target.value)} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2.5" /></div>
            <div><label className="text-sm font-medium">Password</label><input type="password" value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 w-full border border-slate-200 rounded-xl px-3 py-2.5" /></div>
            {err && <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-3 text-sm">{typeof err==='string'?err:JSON.stringify(err)}</div>}
            <button disabled={loading} className="w-full bg-[#0d2a54] text-white rounded-xl py-2.5 font-semibold disabled:opacity-50">{loading?'Please wait…': mode==='login'?'Sign in':'Create owner'}</button>
            <div className="text-xs text-slate-500 text-center">Default seed: admin@tenderpro.local / Admin123! — change after first login.</div>
          </form>
        </div>
      </div>
    </div>
  )
}

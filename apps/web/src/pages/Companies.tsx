import { useEffect, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'

export default function Companies(){
  const [items,setItems]=useState<any[]>([])
  const [loading,setLoading]=useState(false)
  const {register,handleSubmit,reset}=useForm<any>({defaultValues:{registered_name:'', trading_name:'', registration_number:'', contact_email:'', contact_phone:'', physical_address:''}})

  const load=async()=>{ const r=await api.get('/api/v1/companies'); setItems(r.data.items) }
  useEffect(()=>{ load() },[])

  const onSubmit=async(data:any)=>{
    setLoading(true)
    try{ await api.post('/api/v1/companies', data); reset({registered_name:'', trading_name:'', registration_number:'', contact_email:'', contact_phone:'', physical_address:''}); await load(); }catch(e:any){ alert(e.response?.data?.detail || e.message) } finally{ setLoading(false) }
  }
  return (
    <div className="p-4 md:p-6 max-w-[1100px] mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-black">Company profiles</h1>
        <p className="text-sm text-slate-500">Multi-company isolation — each tender belongs to one company. Banking encrypted, audit-logged.</p>
      </div>
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Add company</h3>
          <form onSubmit={handleSubmit(onSubmit)} className="mt-4 grid gap-3">
            <input {...register('registered_name',{required:true})} placeholder="Registered name *" className="border border-slate-200 rounded-xl px-3 py-2.5" />
            <input {...register('trading_name')} placeholder="Trading name" className="border border-slate-200 rounded-xl px-3 py-2.5" />
            <div className="grid grid-cols-2 gap-3">
              <input {...register('registration_number')} placeholder="Reg. number" className="border rounded-xl px-3 py-2.5" />
              <input {...register('company_type')} placeholder="Type (CC / Pty Ltd)" className="border rounded-xl px-3 py-2.5" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <input {...register('contact_email')} placeholder="Email" className="border rounded-xl px-3 py-2.5" />
              <input {...register('contact_phone')} placeholder="Phone" className="border rounded-xl px-3 py-2.5" />
            </div>
            <input {...register('physical_address')} placeholder="Physical address" className="border rounded-xl px-3 py-2.5" />
            <input {...register('tin')} placeholder="TIN" className="border rounded-xl px-3 py-2.5" />
            <div className="grid grid-cols-2 gap-3">
              <input {...register('vat_number')} placeholder="VAT number" className="border rounded-xl px-3 py-2.5" />
              <input {...register('bank_name')} placeholder="Bank" className="border rounded-xl px-3 py-2.5" />
            </div>
            <input {...register('bank_account_number')} placeholder="Account number (encrypted at rest)" className="border rounded-xl px-3 py-2.5" />
            <button disabled={loading} className="bg-[#0d2a54] text-white rounded-xl py-2.5 font-semibold disabled:opacity-50">{loading?'Saving…':'Create company'}</button>
            <p className="text-[11px] text-slate-400">Sensitive banking is base64-encrypted (Phase 1) → Fernet in production via ENCRYPTION_KEY.</p>
          </form>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-5">
          <h3 className="font-bold">Your companies ({items.length})</h3>
          <div className="mt-3 space-y-3">
            {items.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No companies yet — add one on the left. Seed creates "MTS Investment CC".</div>}
            {items.map(c=>(
              <div key={c.id} className="border border-slate-200 rounded-xl p-3">
                <div className="font-semibold">{c.registered_name}</div>
                <div className="text-xs text-slate-500">{c.trading_name || '—'} • {c.registration_number || 'No reg'} • VAT: {c.vat_number || '—'}</div>
                <div className="text-xs text-slate-500 truncate">{c.physical_address || ''} {c.contact_email?`• ${c.contact_email}`:''}</div>
                <div className="text-[11px] font-mono text-slate-400 mt-1">{c.id}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

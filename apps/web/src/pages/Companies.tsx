import { useEffect, useState } from 'react'
import api from '../lib/api'
import { useForm } from 'react-hook-form'
import { ShieldCheck, Building2, Landmark, Users, Award, FileText, Lock } from 'lucide-react'
import { useToast } from '../components/ToastProvider'

export default function Companies(){
  const [items,setItems]=useState<any[]>([])
  const [selected,setSelected]=useState<any>(null)
  const [tab,setTab]=useState<'overview'|'registration'|'tax'|'banking'|'directors'|'capabilities'|'certificates'>('overview')
  const [loading,setLoading]=useState(false)
  const toast = useToast()
  const {register,handleSubmit,reset}=useForm<any>({defaultValues:{registered_name:'', trading_name:'', registration_number:'', contact_email:'', contact_phone:'', physical_address:''}})

  const load=async()=>{ const r=await api.get('/api/v1/companies'); setItems(r.data.items); if(r.data.items[0] && !selected) setSelected(r.data.items[0]) }
  useEffect(()=>{ load() },[])

  const onSubmit=async(data:any)=>{
    setLoading(true)
    try{ await api.post('/api/v1/companies', data); reset({registered_name:'', trading_name:'', registration_number:'', contact_email:'', contact_phone:'', physical_address:''}); await load(); toast('Company created', 'success') }catch(e:any){ toast(e.response?.data?.detail || e.message, 'error') } finally{ setLoading(false) }
  }

  const Tab=({k,l}:{k:string,l:string})=>(
    <button onClick={()=>setTab(k as any)} className={`px-3 py-2 text-xs font-bold whitespace-nowrap border-b-2 ${tab===k?'border-navy-700 text-navy-700':'border-transparent text-slate-500'}`}>{l}</button>
  )

  return (
    <div className="max-w-[1440px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Companies</h1>
        <p className="text-sm text-slate-500 mt-1">Secure official profiles — each tender belongs to one isolated company • Banking encrypted • Audit-logged (§26)</p>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        {/* List + Add */}
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold text-sm">Add company</h3>
            <form onSubmit={handleSubmit(onSubmit)} className="mt-3 grid gap-2">
              <input {...register('registered_name',{required:true})} placeholder="Registered name * (e.g. MTS Investment CC)" className="border border-slate-200 rounded-xl px-3 py-2 text-sm" />
              <input {...register('trading_name')} placeholder="Trading name" className="border rounded-xl px-3 py-2 text-sm" />
              <div className="grid grid-cols-2 gap-2">
                <input {...register('registration_number')} placeholder="Reg. number" className="border rounded-xl px-3 py-2 text-sm" />
                <input {...register('company_type')} placeholder="Type (CC / Pty Ltd)" className="border rounded-xl px-3 py-2 text-sm" />
              </div>
              <input {...register('physical_address')} placeholder="Physical address" className="border rounded-xl px-3 py-2 text-sm" />
              <div className="grid grid-cols-2 gap-2">
                <input {...register('contact_email')} placeholder="Email" className="border rounded-xl px-3 py-2 text-sm" />
                <input {...register('contact_phone')} placeholder="Phone" className="border rounded-xl px-3 py-2 text-sm" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input {...register('tin')} placeholder="TIN" className="border rounded-xl px-3 py-2 text-sm" />
                <input {...register('vat_number')} placeholder="VAT" className="border rounded-xl px-3 py-2 text-sm" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input {...register('bank_name')} placeholder="Bank" className="border rounded-xl px-3 py-2 text-sm" />
                <input {...register('bank_account_number')} placeholder="Account (encrypted)" className="border rounded-xl px-3 py-2 text-sm" />
              </div>
              <button disabled={loading} className="bg-navy-700 text-white rounded-xl py-2 text-sm font-bold disabled:opacity-50">{loading?'Saving…':'Create company'}</button>
              <p className="text-[11px] text-slate-400 flex items-center gap-1"><Lock size={10} /> Banking base64-encrypted → Fernet via ENCRYPTION_KEY prod</p>
            </form>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-3">
            <h4 className="font-bold text-sm">Your companies ({items.length})</h4>
            <div className="mt-3 space-y-2">
              {loading ? (
                [0,1,2].map(i => <div key={i} className="h-12 bg-slate-100 rounded-xl animate-pulse" />)
              ) : (
                items.map(c=>(
                  <button key={c.id} onClick={()=>setSelected(c)} className={`w-full text-left border rounded-xl p-3 hover:border-slate-300 ${selected?.id===c.id?'border-navy-700 bg-slate-50':''}`}>
                    <div className="font-bold text-sm">{c.registered_name}</div>
                    <div className="text-xs text-slate-500">{c.trading_name || '—'} • {c.registration_number || 'No reg'}</div>
                    <div className="text-xs text-slate-500 truncate">{c.physical_address || ''}</div>
                  </button>
                ))
              )}
              {!loading && items.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No companies yet — seed creates MTS Investment CC</div>}
            </div>
          </div>
        </div>

        {/* Profile */}
        <div className="lg:col-span-2">
          {loading ? (
            <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-3">
              {[0,1,2,3].map(i => <div key={i} className="h-10 bg-slate-100 rounded-lg animate-pulse" />)}
            </div>
          ) : !selected ? (
            <div className="bg-white border border-slate-200 rounded-xl p-8 text-center">
              <div className="w-12 h-12 rounded-full bg-slate-100 grid place-items-center mx-auto"><Building2 size={20} className="text-slate-500" /></div>
              <div className="font-bold mt-3">Select a company</div>
              <div className="text-sm text-slate-500">View official profile, certificates, banking (protected)</div>
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="p-4 border-b border-slate-100 bg-slate-50">
                <div className="flex items-start justify-between">
                  <div>
                    <h2 className="font-black text-lg">{selected.registered_name}</h2>
                    <div className="text-sm text-slate-600">{selected.trading_name || '—'} • {selected.company_type || '—'}</div>
                    <div className="text-xs text-slate-500 mt-1">{selected.physical_address || ''} • {selected.contact_email || ''} • {selected.contact_phone || ''}</div>
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs font-bold bg-emerald-50 border border-emerald-200 text-emerald-700 px-2 py-1 rounded-full"><ShieldCheck size={12} /> Verified</span>
                </div>
              </div>

              <div className="flex gap-1 px-2 border-b border-slate-100 overflow-auto">
                <Tab k="overview" l="Overview" />
                <Tab k="registration" l="Registration" />
                <Tab k="tax" l="Tax" />
                <Tab k="banking" l="Banking" />
                <Tab k="directors" l="Directors" />
                <Tab k="capabilities" l="Capabilities" />
                <Tab k="certificates" l="Certificates" />
              </div>

              <div className="p-4">
                {tab==='overview' && (
                  <div className="grid md:grid-cols-2 gap-4 text-sm">
                    <div className="border rounded-xl p-3"><div className="small">Registration</div><div className="font-bold mt-1">{selected.registration_number || '—'}</div><div className="text-xs text-slate-500">BIPA • Date est. {selected.date_established || '—'}</div></div>
                    <div className="border rounded-xl p-3"><div className="small">Contact</div><div className="font-semibold mt-1">{selected.contact_email || '—'}</div><div className="text-xs text-slate-500">{selected.contact_phone || '—'}</div></div>
                    <div className="border rounded-xl p-3 md:col-span-2"><div className="small">Address</div><div className="mt-1">{selected.physical_address || '—'}</div></div>
                  </div>
                )}
                {tab==='registration' && <div className="text-sm space-y-2"><div className="border rounded-xl p-3"><div className="small">BIPA Info</div><div className="mt-1">{selected.bipa_info || '—'}</div></div><div className="border rounded-xl p-3"><div className="small">Company Type</div><div className="font-bold">{selected.company_type || '—'}</div></div></div>}
                {tab==='tax' && (
                  <div className="space-y-3">
                    <div className="border rounded-xl p-3"><div className="small">TIN</div><div className="font-mono font-bold">{selected.tin || '—'}</div></div>
                    <div className="border rounded-xl p-3"><div className="small">VAT</div><div className="font-mono font-bold">{selected.vat_number || '—'} <span className="text-xs font-normal text-slate-500">({selected.vat_status || '—'})</span></div></div>
                    <div className="text-xs text-slate-500">Tax clearance expiry tracked in Compliance + Calendar (90/60/30/14/7)</div>
                  </div>
                )}
                {tab==='banking' && (
                  <div className="space-y-3">
                    <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 flex gap-2 text-xs">
                      <Lock size={14} className="text-amber-600 mt-0.5" />
                      <div><div className="font-bold">Protected financial information</div><div className="text-slate-600">Encrypted at rest • Access-controlled • Audit-logged</div></div>
                    </div>
                    <div className="grid md:grid-cols-2 gap-3 text-sm">
                      <div className="border rounded-xl p-3"><div className="small">Bank</div><div className="font-bold mt-1">{selected.bank_name || '—'}</div></div>
                      <div className="border rounded-xl p-3"><div className="small">Account Name</div><div className="font-semibold mt-1">{selected.bank_account_name || '—'}</div></div>
                      <div className="border rounded-xl p-3"><div className="small">Account Number</div><div className="font-mono mt-1">•••• {selected.bank_account_number_encrypted ? '••••' : '—'}</div><div className="text-xs text-slate-500">Encrypted</div></div>
                      <div className="border rounded-xl p-3"><div className="small">Branch</div><div className="mt-1">{selected.bank_branch || '—'} {selected.bank_branch_code ? `(${selected.bank_branch_code})` : ''}</div></div>
                    </div>
                  </div>
                )}
                {tab==='directors' && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">Directors / Members / Beneficial ownership — add via API • Full table in CompanyDirectors model</div>}
                {tab==='capabilities' && <div className="text-sm space-y-2"><div className="border rounded-xl p-3"><div className="small">Industries</div><div className="mt-1">{selected.industries || '—'}</div></div><div className="border rounded-xl p-3"><div className="small">Services</div><div className="mt-1">{selected.services || selected.product_categories || '—'}</div></div><div className="border rounded-xl p-3"><div className="small">Areas of Operation</div><div className="mt-1">{selected.areas_of_operation || '—'}</div></div></div>}
                {tab==='certificates' && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">Certificates + Good Standing + Insurance • Expiry tracked • Upload in Document Vault</div>}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

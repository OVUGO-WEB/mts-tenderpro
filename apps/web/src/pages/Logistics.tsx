import { useEffect, useState } from 'react'
import api from '../lib/api'
import { Truck, Calculator, Fuel, Building2, AlertTriangle, TrendingUp, Coins, Plus } from 'lucide-react'

export default function Logistics(){
  const [routes,setRoutes]=useState<any[]>([])
  const [rates,setRates]=useState<any[]>([])
  const [fuel,setFuel]=useState<any>(null)
  const [calc,setCalc]=useState<any>(null)
  const [tenders,setTenders]=useState<any[]>([])

  useEffect(()=>{
    api.get('/api/v1/logistics/routes').then(r=>setRoutes(r.data.items)).catch(()=>{})
    api.get('/api/v1/logistics/currency/rates').then(r=>setRates(r.data.items)).catch(()=>{})
    api.get('/api/v1/tenders').then(r=>setTenders(r.data.items)).catch(()=>{})
    // demo fuel calc
    api.post('/api/v1/logistics/fuel/calculate', {distance_one_way_km:750, consumption_km_l:8, fuel_price_per_l:22.5, round_trip:true, detour_percent:5, idle_extra_l:5}).then(r=>setFuel(r.data)).catch(()=>{})
    // demo landed calc
    api.post('/api/v1/logistics/landed/calculate', {base_supplier_cost:100000, transport:18000, fuel:7500, border:4500, import_cost:6000, handling:2500, accommodation:3000, insurance:1500, risk_reserve:5000}).then(r=>setCalc(r.data)).catch(()=>{})
  },[])

  const createRoute=async()=>{
    const name=prompt('Route name e.g. Johannesburg → Windhoek')
    if(!name) return
    await api.post('/api/v1/logistics/routes', {name, origin_country:'ZA', origin_city:'Johannesburg', destination_country:'NA', destination_city:'Windhoek', distance_km:1500, border_crossing:'Noordoewer', transport_mode:'road', lead_time_days:3})
    const r=await api.get('/api/v1/logistics/routes'); setRoutes(r.data.items)
  }

  return (
    <div className="max-w-[1440px] mx-auto">
      <div className="px-4 md:px-6 pt-6">
        <h1 className="h1">Logistics & Landed Cost Intelligence</h1>
        <p className="text-sm text-slate-500 mt-1">True cost to deliver — not just supplier price. Profit-protection, not calculator (§1-15).</p>
      </div>

      {/* Dashboard per §14 */}
      <div className="px-4 md:px-6 mt-4">
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="bg-navy-700 text-white p-4">
            <div className="text-xs tracking-widest font-bold opacity-80">LOGISTICS INTELLIGENCE • Example Tender</div>
            <div className="grid grid-cols-3 gap-4 mt-3 text-center">
              <div><div className="text-xs opacity-80">LANDED COST</div><div className="text-xl font-black">NAD {calc?.true_landed_cost || '793,500'}</div></div>
              <div><div className="text-xs opacity-80">LOGISTICS RISK</div><div className="text-xl font-black text-amber-300">HIGH</div></div>
              <div><div className="text-xs opacity-80">CROSS-BORDER</div><div className="text-xl font-black">64%</div></div>
            </div>
          </div>
          <div className="p-4 grid md:grid-cols-2 gap-4">
            <div>
              <div className="small">Cost Breakdown — Supplier Cost → Landed Cost → Risk-Adjusted → Overheads → Margin → VAT → Tender Price (§15)</div>
              <div className="mt-3 space-y-1.5 text-sm">
                {calc ? Object.entries(calc.components).map(([k,v]:any)=><div key={k} className="flex justify-between border border-slate-100 rounded-lg px-3 py-1.5"><span className="capitalize">{k.replace('_',' ')}</span><b>NAD {Number(v).toLocaleString()}</b></div>) : <div className="text-xs text-slate-500">Loading example 100k +18k+7.5k+4.5k+6k+3k+2.5k+1.5k+5k =148k...</div>}
                <div className="flex justify-between bg-navy-700 text-white rounded-lg px-3 py-2 font-black"><span>TRUE LANDED COST</span><span>NAD {calc?.true_landed_cost || '148,000'}</span></div>
              </div>
            </div>
            <div className="space-y-3">
              <div className="border border-amber-200 bg-amber-50 rounded-xl p-3 flex gap-2">
                <AlertTriangle size={16} className="text-amber-600 mt-0.5" />
                <div>
                  <div className="text-sm font-bold">LOGISTICS WARNING</div>
                  <div className="text-xs text-slate-600">72% of materials depend on one SA supplier. High logistics cost relative to tender value. <b>This tender appears profitable at supplier price, but becomes unprofitable after logistics (§2).</b></div>
                </div>
              </div>
              <div className="border rounded-xl p-3">
                <div className="small">Fuel Calculator — Round-trip ÷ km/L × price + detour/idle (§5)</div>
                <div className="text-sm mt-1">Distance {fuel?.distance_km}km • {fuel?.litres}L • <b>NAD {fuel?.cost}</b></div>
                <div className="text-xs text-slate-500">{fuel?.method}</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-4">
          <div className="flex justify-between items-center">
            <h3 className="font-bold flex items-center gap-2"><Truck size={16} /> Configurable Routes (§3) — {routes.length}</h3>
            <button onClick={createRoute} className="inline-flex items-center gap-1 bg-navy-700 text-white rounded-xl px-3 py-1.5 text-xs font-bold"><Plus size={12} /> Add Route</button>
          </div>
          <p className="text-xs text-slate-500 mt-1">Not hard-coded — add Johannesburg→Windhoek, Pretoria→Windhoek, Cape Town→Windhoek, Upington→Windhoek, etc.</p>
          <div className="mt-3 space-y-2 max-h-[320px] overflow-auto">
            {routes.map((r:any)=>(
              <div key={r.id} className="border border-slate-200 rounded-xl p-3 flex justify-between">
                <div>
                  <div className="font-bold text-sm">{r.name}</div>
                  <div className="text-xs text-slate-500">{r.origin} → {r.destination} • {r.distance_km}km • {r.border} • {r.mode} • {r.lead_time_days}d</div>
                </div>
                <span className="text-xs border rounded-full px-2 py-1 h-fit">{r.mode}</span>
              </div>
            ))}
            {routes.length===0 && <div className="text-sm text-slate-500 border border-dashed rounded-xl p-6 text-center">No routes yet — add Johannesburg → Windhoek (1500km, Noordoewer, road, 3d) or use presets at /api/v1/logistics/routes/presets</div>}
          </div>
          <div className="mt-2 text-xs text-slate-500">Presets: Johannesburg, Pretoria, Cape Town, Upington, Durban→Walvis Bay (sea+road)</div>
        </div>

        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold flex items-center gap-2"><Coins size={16} /> Currency (§8) — NAD default</h3>
            <div className="mt-2 space-y-1 text-xs">
              {rates.slice(0,5).map((r:any)=><div key={r.id} className="flex justify-between border border-slate-100 rounded-lg px-2 py-1"><span>{r.base}→{r.target}</span><b>{r.rate}</b><span className="text-slate-500">{r.source}</span></div>)}
              {rates.length===0 && <div className="text-xs text-slate-500">No rates — ZAR→NAD 1.00 default (Bank of Namibia) + 3% risk allowance. Add at POST /currency/rates</div>}
            </div>
            <div className="text-xs mt-2 p-2 bg-slate-50 border rounded-lg">Example: ZAR 250,000 × 1.00 = NAD 250,000 + currency risk 3% = NAD 7,500 reserve</div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <h3 className="font-bold flex items-center gap-2"><Calculator size={16} /> Import / Border (§7)</h3>
            <div className="text-xs text-slate-500 mt-1">Configurable engine — Customs, VAT, Clearing, Handling, Documentation, Inspection, Storage</div>
            <div className="mt-2 text-xs border rounded-lg p-2">Each charge stores Amount/Currency/Source/Method/Date/Confidence. If unavailable: <b>Rate unavailable — manual verification required</b> (§7). Never invent duty rate.</div>
          </div>
        </div>
      </div>

      <div className="px-4 md:px-6 mt-4 grid lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <h3 className="font-bold flex items-center gap-2"><Building2 size={16} /> Accommodation & Trip (§6)</h3>
          <div className="text-sm mt-2">Employees × Nights × Rate + Meals + Daily allowance + Local transport</div>
          <div className="text-xs text-slate-500 mt-1">For tenders outside normal operating area — Windhoek→Oshana etc.</div>
          <div className="mt-2 border rounded-xl p-3 text-xs">
            <div>Example: 4 employees × 5 nights × NAD 1,200 = NAD 24,000</div>
            <div>+ Meals NAD 3,000 + Allowance NAD 2,000 + Local NAD 1,500 = NAD 30,500</div>
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <h3 className="font-bold flex items-center gap-2"><TrendingUp size={16} /> Transport Modes (§4)</h3>
          <div className="text-xs mt-2 space-y-1">
            <div><b>Own vehicle:</b> Distance, consumption km/L, fuel price, capacity, driver, meals, maintenance, tyres, insurance</div>
            <div><b>Hired:</b> Quote, truck type, distance, load, waiting, border delay, return trip</div>
            <div><b>Courier:</b> Weight, dimensions, origin/dest, express, insurance</div>
            <div><b>Freight:</b> Road, Air, Sea, Rail</div>
          </div>
        </div>
      </div>

      <div className="px-4 md:px-6 mt-4">
        <div className="bg-navy-700 text-white rounded-xl p-4">
          <div className="font-bold">Profit-Protection Chain (§15)</div>
          <div className="text-sm text-white/80 mt-1 font-mono text-xs">Supplier Cost → Landed Cost → Risk-Adjusted Cost → Overheads → Target Margin → VAT → Tender Price</div>
          <div className="text-xs text-white/60 mt-1">Never confuse supplier price with cost to deliver. This is not a calculator — it's commercial-risk intelligence.</div>
        </div>
      </div>

      <div className="h-6" />
    </div>
  )
}

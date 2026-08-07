# MTS TENDERPRO AI — LOGISTICS & LANDED COST INTELLIGENCE MASTER PROMPT

This should be a **core commercial-risk and logistics intelligence layer**, not just a calculator. Since some tenders may depend on South African suppliers, TenderPro should calculate the **true landed cost** before recommending a bid price. Integrate as **Logistics & Landed Cost Intelligence**, with an optional **Tender Risk & Insurance Reserve** layer.

## 1. Add a Logistics Calculator
For every BOQ item or supplier quote, calculate:
Supplier price → transport → fuel → border/import costs → accommodation → handling → insurance/contingency → landed cost → tender selling price → expected margin

Example:
```
Supplier Price           NAD 100,000
South Africa → Namibia Transport  NAD 18,000
Fuel / Running Costs     NAD  7,500
Border / Clearing        NAD  4,500
Import Duties / Levies   NAD  6,000
Accommodation            NAD  3,000
Handling / Loading       NAD  2,500
Insurance                NAD  1,500
Contingency / Risk Reserve NAD 5,000
--------------------------------------------------
TRUE LANDED COST         NAD 148,000
```
Then calculate minimum selling price for target margin.

## 2. Build it directly into the BOQ
Every BOQ item should have:
```
Base Supplier Cost
+ Transport
+ Fuel
+ Border Costs
+ Import Costs
+ Handling
+ Accommodation
+ Insurance
+ Other Costs
+ Risk Reserve
= Landed Cost
Then:
Landed Cost → Overhead → Target Margin → VAT → Tender Price
```
Power: **"This tender appears profitable at supplier price, but becomes unprofitable after logistics."**

## 3. South Africa → Namibia Logistics Mode
Dedicated **Cross-Border Logistics** option. Supplier profile should support:
Country, Province, City, Supplier Location, Collection Address, Delivery Address, Distance, Border Crossing, Transport Mode, Lead Time

Routes such as:
Johannesburg → Windhoek, Pretoria → Windhoek, Cape Town → Windhoek, Upington → Windhoek, South Africa → Northern Namibia, South Africa → Omusati/Oshana/Erongo
**Don't hard-code routes. Make route engine configurable.**

## 4. Transport Calculator
Support:
- Own vehicle: Distance, Fuel consumption, Fuel price, Vehicle capacity, Driver cost, Accommodation, Meals, Maintenance, Tyres, Insurance
- Hired transport: Supplier quote, Truck type, Distance, Load, Waiting time, Border delay, Return trip
- Courier: Weight, Dimensions, Origin, Destination, Express/standard, Insurance
- Freight: Road, Air, Sea, Rail

## 5. Fuel Calculator
Calculate:
```
Round-trip distance ÷ Vehicle km/L × Current fuel price = Fuel Cost
```
Allow: Fuel price, Fuel consumption, Expected detour %, Idle time, Border waiting, Return trip. User can override.

## 6. Accommodation & Trip Costs
For installation/service teams:
```
Employees × Nights × Accommodation rate
+ Meals + Daily allowance + Local transport + Parking + Other
```
Important for tenders outside normal operating area.

## 7. Import / Border Cost Engine
**Configurable calculation engine**, not hard-coded.
Potential categories: Customs/import charges, VAT, Clearing agent, Border handling, Documentation, Inspection, Storage, Port/terminal, Transport, Insurance, Other
For every charge store: Amount, Currency, Source, Calculation method, Date verified, Confidence
Never invent duty rate. If unavailable: **Rate unavailable — manual verification required**

## 8. Currency Conversion
South African suppliers quote in **ZAR**, support ZAR, NAD, USD, EUR, GBP — NAD default reporting.
Example: Supplier Quote ZAR 250,000 → Exchange Rate 1 ZAR = X NAD → Converted NAD XXX,XXX
Store: Exchange Rate, Rate Source, Timestamp, Manual Override
Show **currency risk allowance** because rates move.

## 9. Insurance / Risk Reserve
Don't call it simply "insurance" — it's **commercial contingency/risk reserves**.
Create Tender Risk Reserve: Fuel price movement, Currency fluctuation, Border delays, Supplier price changes, Transport delays, Accommodation changes, Import cost uncertainty, Damage/loss, Emergency procurement, Weather, Additional trips
Allow: Fixed amount, Percentage of cost, Risk-weighted reserve
Example:
```
Landed Cost NAD 500,000
Currency Risk Reserve 3%
Logistics Risk Reserve 2%
Supplier Price Risk 1.5%
------------------------------------------------
Total Risk Reserve 6.5%
Risk-adjusted cost NAD 532,500
```

## 10. Risk Score
Automatically calculate Logistics Risk LOW/MEDIUM/HIGH/CRITICAL
Factors: Cross-border dependency, Supplier concentration, Currency exposure, Long lead time, Border dependency, Distance, Limited supplier alternatives, High logistics cost relative to tender value, Uncertain import charges, Tight delivery deadline
Example: 🔴 **HIGH LOGISTICS RISK** 62% of required materials depend on one South African supplier. Delivery deadline allows only 6 days contingency.

## 11. Supplier Dependency Analysis
Answer: **"How dependent are we on South Africa for this tender?"**
Example:
```
LOCAL SOURCING 38%
SOUTH AFRICA 62%
Supplier concentration: ██████████████████░░ 78%
Currency exposure: ██████████████░░░░░░ 64%
Cross-border exposure: ████████████████░░░░ 72%
Recommendation: BID WITH LOGISTICS CONDITIONS
```

## 12. Alternative Supplier Scenario
Allow:
Scenario A — South African Supplier: Cost ZAR 250,000, Transport NAD 22,000, Import NAD 15,000, Risk High
Scenario B — Namibian Supplier: Cost NAD 295,000, Transport NAD 5,000, Import NAD 0, Risk Low
Then: **Recommended: Namibia Supplier** even if initial price higher. Optimise for **true landed cost**, not cheapest catalogue price.

## 13. Add This to the UI
New main navigation:
```
PROCUREMENT
Suppliers
RFQs
Price Intelligence
BOQ
Logistics
Costing
And inside a tender:
Overview | AI Analysis | Requirements | BOQ | Pricing | Logistics | Suppliers | Compliance | Submission
```
**Logistics tab becomes dedicated workspace.**

## 14. Logistics Dashboard
Design like:
```
┌───────────────────────────────────────────────────────┐
│ LOGISTICS INTELLIGENCE | Tender TND-2026-014          │
├───────────────────────────────────────────────────────┤
│ LANDED COST | LOGISTICS RISK | CROSS-BORDER           │
│ NAD 842,500   HIGH           64%                      │
├───────────────────────────────────────────────────────┤
│ COST BREAKDOWN                                        │
│ Supplier Cost      NAD 620,000                        │
│ Transport          NAD 48,000                         │
│ Fuel               NAD 22,500                         │
│ Import / Border    NAD 31,000                         │
│ Accommodation      NAD 18,000                         │
│ Handling           NAD 12,000                         │
│ Insurance          NAD  8,000                         │
│ Risk Reserve       NAD 34,000                         │
│ TRUE LANDED COST   NAD 793,500                        │
├───────────────────────────────────────────────────────┤
│ ⚠ LOGISTICS WARNING                                   │
│ 72% of materials depend on one SA supplier.           │
│ [Find Alternative Suppliers]                          │
└───────────────────────────────────────────────────────┘
```

## 15. Add It to the Master Coding Prompt
Domain: LOGISTICS & COMMERCIAL RISK
Tables:
```
logistics_routes, logistics_quotes, transport_costs, fuel_costs, vehicle_profiles, travel_costs, accommodation_costs, border_costs, import_costs, customs_costs, currency_rates, insurance_costs, risk_reserves, landed_costs, logistics_scenarios, supplier_dependencies
```
Services:
```
LogisticsCalculationService, LandedCostService, FuelCalculationService, TransportCostService, ImportCostService, CurrencyConversionService, RiskReserveService, LogisticsRiskService, SupplierDependencyService, ScenarioAnalysisService
```
Most importantly **never confuse "supplier price" with "cost to deliver."**
**Supplier Cost → Landed Cost → Risk-Adjusted Cost → Overheads → Target Margin → VAT → Tender Price**
This makes logistics an actual **profit-protection mechanism**, rather than just another calculator.

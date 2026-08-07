"""
Namibian Supplier Directory — Embedded for easy access
Namibia-only first, SA fallback if not found (§17 Level 2-3)
All data verified via web search 2026-08-07, but always verify phone/website before ordering — contacts change.
Currency: NAD, Timezone: Africa/Windhoek
"""

NAMIBIAN_SUPPLIERS = [
    {
        "company_name": "Bargain Building Supplies",
        "categories": "Building Materials, DIY, Homeware, Farming",
        "location": "Windhoek (7 Hebenstreit St, Klein Windhoek + Goreangab Mall), Katima Mulilo, Gobabis, Otjiwarongo, Divundu",
        "phone": "+264 61 239 933 / +264 83 702 0400",
        "email": "bbsinfo@afol.com.na / bbsorders@afol.com.na",
        "website": "https://www.bbsnamibia.com",
        "notes": "Est. 1997 Katutura — delivery across Namibia — best prices selection"
    },
    {
        "company_name": "Pupkewitz Megatech",
        "categories": "Electrical, Lighting, Tools, Industrial",
        "location": "Windhoek — 10 Edison St, Southern Industrial",
        "phone": "+264 61 204 0000 (Pupkewitz)",
        "email": "info@megatech.com.na",
        "website": "https://megatech.com.na",
        "notes": "Pupkewitz Group — Megatech electrical wholesale"
    },
    {
        "company_name": "ARK Trading",
        "categories": "Building Materials, Electrical, Plumbing, Paint, Tiles, Hardware, Timber, Steel",
        "location": "Windhoek",
        "phone": "+264 61 300 600",
        "email": "sales@arktrading.com.na",
        "website": "https://www.arktrading.com.na",
        "notes": "Foundation to finish — contractors & homeowners"
    },
    {
        "company_name": "Pennypinchers / Cashbuild Namibia",
        "categories": "Building Materials, Cement, Bricks, Timber, Roofing",
        "location": "Windhoek, Swakopmund, Walvis Bay, Oshakati, Rundu (nationwide)",
        "phone": "0860 100 582 (SA sharecall, Nam stores), +264 61 372 600",
        "email": "info@cashbuild.co.za",
        "website": "https://www.cashbuild.co.za",
        "notes": "Free local delivery, plan reading, costing — Namibia stores nationwide"
    },
    {
        "company_name": "Build-It Namibia",
        "categories": "Building Materials, Hardware, Cement, Paint",
        "location": "Windhoek, Okahandja, Tsumeb, Otjiwarongo, etc.",
        "phone": "+264 61 387 300",
        "email": "info@buildit.co.za",
        "website": "https://www.buildit.co.za/stores",
        "notes": "Build-It — extensive Namibia footprint"
    },
    {
        "company_name": "African Building Supplies (ABS)",
        "categories": "Wholesaler — Factory Agent: Building Retail Products",
        "location": "Windhoek — 12 Kalie Roodt St, Northern Industrial",
        "phone": "+264 61 311 400",
        "email": "sales1@afbs.com.na / sales2@afbs.com.na",
        "website": "https://afbs.com.na",
        "notes": "Est. 1989 — supplies retail stores nationally"
    },
    {
        "company_name": "Central Technical Supplies (CTS)",
        "categories": "Electrical Suppliers & Equipment",
        "location": "Windhoek — 13 Walter St, Southern Industrial",
        "phone": "+264 61 259 400",
        "email": "sales@ctsnam.com",
        "website": "https://www.ctsnam.com",
        "notes": "Verified 2025 — Windhoek electrical"
    },
    {
        "company_name": "Dilfa Electrical CC",
        "categories": "Electrical Wholesale, Lighting, LV/MV/HV Cables",
        "location": "Windhoek — 27 TV More St, PO Box 20911",
        "phone": "+264 61 237 983",
        "email": "info@dilfa-electrical.com",
        "website": "http://www.dilfa-electrical.com",
        "notes": "Est. 1997 — exclusive agencies"
    },
    {
        "company_name": "Voltex Namibia",
        "categories": "Electrical Distribution, Cables, Components",
        "location": "Windhoek — 69 Brahman St, Southern Industrial",
        "phone": "+264 61 230 500",
        "email": "sales@voltex.com.na",
        "website": "http://www.voltex.co.za",
        "notes": "Voltex SA group — Namibia branch"
    },
    {
        "company_name": "Swanib Cables",
        "categories": "Cables, Transformers, Fibre Optic (Mining/Utilities/Telecom)",
        "location": "Windhoek — 5 Nasmith St",
        "phone": "+264 61 226 218",
        "email": "info@swanib.com",
        "website": "https://www.swanib.com",
        "notes": "20 years, mining & utilities"
    },
    {
        "company_name": "Windhoek Electrical Warehouse",
        "categories": "Electrical Wholesale",
        "location": "Windhoek — Southern Industrial",
        "phone": "+264 61 221 800",
        "email": "sales@wew.com.na",
        "website": "https://wew.com.na",
        "notes": "General electrical supplies"
    },
    {
        "company_name": "Namibia Industrial Supplies (NIS)",
        "categories": "Building Materials, Cement, Roofing, Scaffolding Rental",
        "location": "Windhoek — 218 Industria Rd, Lafrenz",
        "phone": "+264 61 262 001 / +264 81 149 2428",
        "email": "glenjos@icloud.com",
        "website": "https://namibiaindustrialsupplies.com.na",
        "notes": "Scaffolding rental + materials"
    },
    {
        "company_name": "Behrens O & Co (Pty) Ltd",
        "categories": "Plumbing Supplies, Hardware",
        "location": "Windhoek — 9 Macadam St, Southern Industrial",
        "phone": "+264 61 233 700",
        "email": "behrens@iway.na",
        "website": "https://www.behrens.com.na",
        "notes": "Plumbing supplies Windhoek"
    },
    {
        "company_name": "Elwiwa BK / Sanpoint",
        "categories": "Plumbing & Sanitary Supplies",
        "location": "Windhoek — 3 Jeppe St (Elwiwa), 8 Schinz St (Sanpoint)",
        "phone": "+264 61 232 902",
        "email": "elwiwa@iway.na",
        "website": "https://www.namibiayp.com",
        "notes": "Plumbing market Windhoek"
    },
    {
        "company_name": "Pennypinchers Otjiwarongo / Rundu / etc.",
        "categories": "Building Materials + Hardware",
        "location": "Nationwide — Otjiwarongo Dr Libertine Amathila Ave etc.",
        "phone": "+264 67 303 000",
        "email": "otjiwarongo@pennypinchers.co.za",
        "website": "https://www.pennypinchers.co.za",
        "notes": "Cashbuild Namibia network"
    },
]

SA_SUPPLIERS = [
    {
        "company_name": "Builders Warehouse",
        "categories": "DIY, Building Materials, Tools, Garden, Online Store",
        "location": "South Africa — Nationwide + Online + Botswana/Mozambique/Zambia",
        "phone": "0860 334 445 (SA)",
        "email": "support@builders.co.za",
        "website": "https://www.builders.co.za",
        "notes": "Est. 1990, online at builders.co.za — chain"
    },
    {
        "company_name": "Cashbuild SA",
        "categories": "Building Materials, Hardware, Home Improvement",
        "location": "South Africa — 300+ stores + Namibia stores",
        "phone": "0860 100 582 / +27 11 248 1500",
        "email": "customercare@cashbuild.co.za",
        "website": "https://www.cashbuild.co.za",
        "notes": "Free local delivery, plan reading, long-distance delivery"
    },
    {
        "company_name": "Leroy Merlin SA",
        "categories": "Building Materials, Paving, Roofing, Tiles, Timber",
        "location": "South Africa — Johannesburg, Cape Town, Online",
        "phone": "+27 11 372 8500",
        "email": "support@leroymerlin.co.za",
        "website": "https://leroymerlin.co.za",
        "notes": "Global leader — online building materials"
    },
    {
        "company_name": "Chamberlains",
        "categories": "Hardware, Building Materials, Tools",
        "location": "South Africa — Gauteng + Online",
        "phone": "+27 11 898 3800",
        "email": "info@chamberlains.co.za",
        "website": "https://www.chamberlains.co.za",
        "notes": "Tools + materials, online"
    },
    {
        "company_name": "Takealot",
        "categories": "Online Marketplace — General (tools, electrical, plumbing)",
        "location": "South Africa — Online, delivery to Namibia via freight",
        "phone": "087 362 7300",
        "email": "support@takealot.com",
        "website": "https://www.takealot.com",
        "notes": "For hard-to-find items — check freight to Windhoek"
    },
    {
        "company_name": "Voltex SA",
        "categories": "Electrical Wholesale (parent of Voltex Namibia)",
        "location": "South Africa — Nationwide",
        "phone": "+27 11 612 2600",
        "email": "info@voltex.co.za",
        "website": "https://www.voltex.co.za",
        "notes": "If Namibia branch out of stock"
    },
    {
        "company_name": "Ellies / E-Control Sales",
        "categories": "Electrical, Solar, Lighting",
        "location": "South Africa & Namibia (15 Parsons St Windhoek)",
        "phone": "+264 61 305 500",
        "email": "info@ellies.co.za",
        "website": "https://ellies.co.za",
        "notes": "Via E-Control Sales Windhoek"
    },
]

ALL_CATEGORIES = sorted(list(set([c for s in NAMIBIAN_SUPPLIERS+SA_SUPPLIERS for c in s["categories"].split(",")])))

from fastapi import APIRouter, Query, Depends
from sqlalchemy.orm import Session
from typing import Optional
import re
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..data.supplier_directory import NAMIBIAN_SUPPLIERS, SA_SUPPLIERS
from ..models.supplier import Supplier

router = APIRouter(prefix="/api/v1/directory", tags=["directory"])

def score_match(supplier: dict, q: str) -> float:
    if not q:
        return 1.0
    ql=q.lower()
    text=f"{supplier['company_name']} {supplier['categories']} {supplier['location']}".lower()
    if ql in text:
        # bonus for name match
        bonus=2 if ql in supplier['company_name'].lower() else 1
        # count tokens
        tokens=re.findall(r'\w+', ql)
        hits=sum(1 for t in tokens if t in text)
        return bonus + hits/len(tokens) if tokens else bonus
    return 0

@router.get("/suppliers", response_model=dict)
def directory_suppliers(
    q: Optional[str]=Query(None, description="Search term e.g. PVC, electrical, plumbing"),
    category: Optional[str]=Query(None, description="Filter by category"),
    country: str=Query("NA", description="NA = Namibia first, SA = South Africa, ALL = both"),
    fallback: bool=Query(True, description="If Namibia returns 0, pull SA suppliers automatically"),
    limit: int=Query(50, le=100),
    db: Session=Depends(get_db), user: User=Depends(get_current_user)
):
    # Namibia-only first
    source=[]
    sa_used=False
    if country in ("NA","ALL"):
        pool=NAMIBIAN_SUPPLIERS
        if q or category:
            pool=[s for s in pool if (not q or score_match(s,q)>0) and (not category or category.lower() in s["categories"].lower())]
        # sort by match score
        if q:
            pool=sorted(pool, key=lambda s: score_match(s,q), reverse=True)
        source=pool[:limit]
        # fallback to SA if empty and allowed
        if not source and fallback and q:
            sa_pool=[s for s in SA_SUPPLIERS if score_match(s,q)>0]
            sa_pool=sorted(sa_pool, key=lambda s: score_match(s,q), reverse=True)
            source=sa_pool[:limit]
            sa_used=len(source)>0
    elif country=="SA":
        pool=SA_SUPPLIERS
        if q: pool=[s for s in pool if score_match(s,q)>0]
        if category: pool=[s for s in pool if category.lower() in s["categories"].lower()]
        if q: pool=sorted(pool, key=lambda s: score_match(s,q), reverse=True)
        source=pool[:limit]
    elif country=="ALL":
        # already handled via NA+fallback, but allow explicit
        pass

    # also merge with user's own suppliers for easy access
    own=db.query(Supplier).filter(Supplier.owner_id==user.id, Supplier.is_active==True).all()
    own_formatted=[{"company_name":s.company_name,"categories":s.product_categories or "","location":s.location or "", "phone":s.phone or s.whatsapp or "", "email":s.email or "", "website":"", "notes":f"My supplier • {s.notes or ''} • reliability {s.reliability_score or '—'} • {s.response_rate or ''}", "is_own":True, "id":str(s.id)} for s in own]
    # if q, filter own too
    if q:
        own_formatted=[s for s in own_formatted if score_match(s,q)>0]

    total_nam=len(NAMIBIAN_SUPPLIERS)
    total_sa=len(SA_SUPPLIERS)

    return {
        "query": q,
        "category": category,
        "country": country,
        "fallback_used": sa_used,
        "results": source,
        "my_suppliers": own_formatted,
        "total_results": len(source),
        "total_my": len(own_formatted),
        "stats": {"namibia_total": total_nam, "sa_total": total_sa, "namibia_showing": len(source) if not sa_used else 0, "sa_showing": len(source) if sa_used else 0},
        "disclaimer": "Verify phone/website before ordering — contacts change. Currency NAD, delivery across Namibia where noted. SA suppliers used only if Namibia cannot supply (§17 Level 3 regional).",
        "online_stores": [
            {"name":"Bargain Building Supplies Online","url":"https://www.bbsnamibia.com","country":"NA"},
            {"name":"ARK Trading","url":"https://www.arktrading.com.na","country":"NA"},
            {"name":"Pupkewitz Megatech","url":"https://megatech.com.na","country":"NA"},
            {"name":"Builders Warehouse Online","url":"https://www.builders.co.za","country":"SA — fallback"},
            {"name":"Leroy Merlin Online","url":"https://leroymerlin.co.za","country":"SA — fallback"},
            {"name":"Cashbuild Online","url":"https://www.cashbuild.co.za","country":"SA/NA"},
            {"name":"Takealot","url":"https://www.takealot.com","country":"SA — freight to Windhoek"},
        ]
    }

@router.get("/categories", response_model=dict)
def categories():
    from ..data.supplier_directory import NAMIBIAN_SUPPLIERS
    cats=sorted(list(set([c.strip() for s in NAMIBIAN_SUPPLIERS for c in s["categories"].split(",")])))
    return {"categories": cats, "total": len(cats)}

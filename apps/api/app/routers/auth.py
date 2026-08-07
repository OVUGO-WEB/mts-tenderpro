from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from ..database import get_db
from ..schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from ..models.user import User
from ..core.security import hash_password, verify_password, create_access_token
from ..dependencies import get_current_user
from ..services.audit import log_audit
import uuid

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    # Allow first user bootstrap only — if users exist, require auth? For private use, allow only if no users or current user is owner
    existing = db.query(User).count()
    if existing > 0:
        # require owner to create new users — check auth header if present
        # For Phase 1 simplicity: block public registration after first user
        raise HTTPException(status_code=403, detail="Registration closed — private system. Owner must create users.")
    user = User(email=payload.email.lower(), hashed_password=hash_password(payload.password), full_name=payload.full_name, role="owner")
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    try:
        log_audit(db, user.id, "USER_REGISTER", "users", str(user.id), None, user.email, source="auth.register", request_id=getattr(request.state, "request_id", None))
    except: pass
    return {"access_token": token, "token_type": "bearer", "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role}}

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account inactive")
    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    try:
        log_audit(db, user.id, "USER_LOGIN", "users", str(user.id), None, None, source="auth.login", request_id=getattr(request.state, "request_id", None))
    except: pass
    return {"access_token": token, "token_type": "bearer", "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role}}

@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role, "is_active": user.is_active, "mfa_enabled": user.mfa_enabled}

@router.post("/users", status_code=201)
def create_user(payload: RegisterRequest, request: Request, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    if current.role != "owner":
        raise HTTPException(status_code=403, detail="Only owner can create users")
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    user = User(email=payload.email.lower(), hashed_password=hash_password(payload.password), full_name=payload.full_name, role="tender_manager")
    db.add(user)
    db.commit()
    db.refresh(user)
    try:
        log_audit(db, current.id, "USER_CREATED", "users", str(user.id), None, user.email, request_id=getattr(request.state,"request_id",None))
    except: pass
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role}

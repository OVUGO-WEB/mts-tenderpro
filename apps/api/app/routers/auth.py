from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field, field_validator
from ..database import get_db
from ..schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from ..models.user import User
from ..core.security import hash_password, verify_password, create_access_token
from ..core.enterprise_security import generate_totp_secret, verify_totp, get_totp_token, encrypt_value, decrypt_value
from ..dependencies import get_current_user
from ..services.audit import log_audit
import uuid

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    existing = db.query(User).count()
    if existing > 0:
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
    from datetime import datetime, timedelta
    user = db.query(User).filter(User.email == payload.email.lower()).first()

    # Check lockout
    if user and user.locked_until and user.locked_until > datetime.utcnow():
        raise HTTPException(status_code=423, detail="Account temporarily locked due to failed login attempts")

    if not user or not verify_password(payload.password, user.hashed_password):
        if user:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= 5:
                user.locked_until = datetime.utcnow() + timedelta(minutes=15)
            db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account inactive")

    # Enforce MFA if enabled
    if user.mfa_enabled and user.mfa_secret:
        if not payload.mfa_token:
            raise HTTPException(status_code=401, detail="MFA token required")
        decrypted_secret = decrypt_value(user.mfa_secret)
        if not verify_totp(decrypted_secret, payload.mfa_token):
            raise HTTPException(status_code=401, detail="Invalid MFA token")

    # Reset failed login count on success
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.utcnow()
    db.commit()

    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    try:
        log_audit(db, user.id, "USER_LOGIN", "users", str(user.id), None, None, source="auth.login", request_id=getattr(request.state, "request_id", None))
    except: pass

    response = {"access_token": token, "token_type": "bearer", "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role}}
    if user.force_password_change:
        response["force_password_change"] = True
    return response

class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        import re
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("Password must contain at least one digit")
        if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>\/?]", v):
            raise ValueError("Password must contain at least one special character")
        return v

@router.post("/change-password")
def change_password(payload: PasswordChangeRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.hashed_password = hash_password(payload.new_password)
    user.force_password_change = False
    db.commit()
    try:
        log_audit(db, user.id, "PASSWORD_CHANGED", "users", str(user.id), None, None, request_id=getattr(request.state, "request_id", None))
    except: pass
    return {"message": "Password changed successfully"}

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

# MFA Endpoints (§45 Auth: MFA)
class MFASetupResponse(BaseModel):
    secret: str
    qr_uri: str
    message: str

@router.post("/mfa/setup", response_model=MFASetupResponse)
def mfa_setup(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    secret = generate_totp_secret()
    # Store encrypted secret — TOTP secrets are sensitive at rest
    user.mfa_secret = encrypt_value(secret)
    db.commit()
    qr_uri = f"otpauth://totp/MTS TenderPro:{user.email}?secret={secret}&issuer=MTS TenderPro"
    try:
        log_audit(db, user.id, "MFA_SETUP", "users", str(user.id), None, "MFA secret generated", request_id=getattr(request.state,"request_id",None))
    except: pass
    return {"secret": secret, "qr_uri": qr_uri, "message": "Scan QR with Authenticator app, then verify with code"}

class MFAVerifyRequest(BaseModel):
    token: str

@router.post("/mfa/verify")
def mfa_verify(payload: MFAVerifyRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not user.mfa_secret:
        raise HTTPException(status_code=400, detail="No MFA secret — run /mfa/setup first")
    decrypted_secret = decrypt_value(user.mfa_secret)
    if verify_totp(decrypted_secret, payload.token):
        user.mfa_enabled = True
        db.commit()
        try:
            log_audit(db, user.id, "MFA_ENABLED", "users", str(user.id), None, "MFA verified", request_id=getattr(request.state,"request_id",None))
        except: pass
        return {"mfa_enabled": True, "message": "MFA enabled — future logins will require TOTP"}
    else:
        raise HTTPException(status_code=400, detail="Invalid TOTP code")

@router.post("/mfa/disable")
def mfa_disable(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.mfa_enabled = False
    user.mfa_secret = None
    db.commit()
    try:
        log_audit(db, user.id, "MFA_DISABLED", "users", str(user.id), None, "MFA disabled", request_id=getattr(request.state,"request_id",None))
    except: pass
    return {"mfa_enabled": False, "message": "MFA disabled"}

@router.post("/mfa/test")
def mfa_test(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # For testing: generate current token for user's secret (if any)
    if not user.mfa_secret:
        return {"error": "No secret — run setup first"}
    token = get_totp_token(decrypt_value(user.mfa_secret))
    return {"token": token, "message": "Current TOTP (for testing — normally from Authenticator app)"}

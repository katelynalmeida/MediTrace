from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import time
from typing import Optional
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Doctor, Patient, RecordPermission, User

security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_signed_file_params(
    record_id: int,
    user_id: int,
    ttl_seconds: Optional[int] = None,
) -> dict:
    ttl = max(30, int(ttl_seconds or settings.SIGNED_URL_TTL_SECONDS))
    exp = int(time.time()) + ttl
    payload = f"{record_id}:{user_id}:{exp}".encode("utf-8")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return {"uid": user_id, "exp": exp, "sig": sig}


def verify_signed_file_params(record_id: int, uid: int, exp: int, sig: str) -> bool:
    if not sig or exp < int(time.time()):
        return False
    payload = f"{record_id}:{uid}:{exp}".encode("utf-8")
    expected = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    token = credentials.credentials if credentials and credentials.credentials else None

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def require_role(*roles: str):
    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access restricted to roles: {', '.join(roles)}.",
            )
        return current_user

    return checker


def verify_patient_access(db: Session, current_user: User, patient_id: int) -> Patient:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    if current_user.role == "patient":
        if not current_user.patient_profile or current_user.patient_profile.id != patient_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Patients can only access their own medical records.",
            )
        return patient

    if current_user.role == "doctor":
        doctor = current_user.doctor_profile
        if not doctor:
            raise HTTPException(status_code=403, detail="Doctor profile not found.")
        perm = (
            db.query(RecordPermission)
            .filter(
                RecordPermission.patient_id == patient_id,
                RecordPermission.doctor_id == doctor.id,
                RecordPermission.status == "active",
            )
            .first()
        )
        if not perm:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Patient consent permission is required to view this patient's records.",
            )
        return patient

    raise HTTPException(status_code=403, detail="Unauthorized role.")


def log_audit(
    db: Session,
    user: Optional[User],
    action: str,
    resource_type: str,
    resource_id: str = "",
    patient_id: Optional[int] = None,
    details: str = "",
    ip_address: str = "127.0.0.1",
):
    entry = AuditLog(
        user_id=user.id if user else None,
        user_role=user.role if user else "system",
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        patient_id=patient_id,
        details=details,
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()

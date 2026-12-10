from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    log_audit,
    verify_password,
)
from app.database import get_db
from app.models import Doctor, Patient, User
from app.schemas import LoginRequest, ProfileUpdateRequest, RegisterRequest
from app.serializers import serialize_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user = User(
        email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        phone=payload.phone,
        avatar_color="#0f766e" if payload.role == "doctor" else "#0284c7",
    )
    db.add(user)
    db.flush()

    if payload.role == "doctor":
        count = db.query(Doctor).count() + 101
        doc = Doctor(
            user_id=user.id,
            doctor_code=f"MT-DR-{count}",
            specialization=payload.specialization,
            hospital_name=payload.hospital_name,
            department=payload.department,
            license_number=payload.license_number or f"MCI-REG-{1000 + user.id}",
            experience_years=payload.experience_years,
            contact_phone=payload.phone,
        )
        db.add(doc)
    else:
        count = db.query(Patient).count() + 1001
        pat = Patient(
            user_id=user.id,
            patient_code=f"MT-PT-{count}",
            date_of_birth=payload.date_of_birth,
            age=payload.age,
            gender=payload.gender,
            blood_group=payload.blood_group,
            is_sample_demo=False,
        )
        db.add(pat)

    db.commit()
    db.refresh(user)

    log_audit(
        db,
        user=user,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        details=f"Registered new {user.role} account ({user.email})",
        ip_address=request.client.host if request.client else "127.0.0.1",
    )

    token = create_access_token({"sub": str(user.id), "role": user.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    token = create_access_token({"sub": str(user.id), "role": user.role})
    log_audit(
        db,
        user=user,
        action="USER_LOGIN",
        resource_type="auth",
        resource_id=str(user.id),
        details=f"{user.role.title()} logged in",
        ip_address=request.client.host if request.client else "127.0.0.1",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {"user": serialize_user(current_user)}


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import json

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip()

    if current_user.role == "doctor" and current_user.doctor_profile:
        doc = current_user.doctor_profile
        for field in ("specialization", "hospital_name", "department", "bio"):
            val = getattr(payload, field)
            if val is not None:
                setattr(doc, field, val)
    elif current_user.role == "patient" and current_user.patient_profile:
        pat = current_user.patient_profile
        for field in ("age", "gender", "blood_group", "height_cm", "weight_kg", "emergency_contact", "address"):
            val = getattr(payload, field)
            if val is not None:
                setattr(pat, field, val)
        if payload.allergies is not None:
            pat.allergies_json = json.dumps(payload.allergies)
        if payload.chronic_conditions is not None:
            pat.chronic_conditions_json = json.dumps(payload.chronic_conditions)

    db.commit()
    db.refresh(current_user)
    return {"user": serialize_user(current_user), "message": "Profile updated successfully."}

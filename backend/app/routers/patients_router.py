import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.auth import (
    get_current_user,
    hash_password,
    log_audit,
    require_role,
    verify_patient_access,
)
from app.database import get_db
from app.models import (
    ClinicalNote,
    MedicalMeasurement,
    MedicalRecord,
    Patient,
    Prescription,
    RecordPermission,
    User,
)
from app.schemas import PatientCreateRequest, PatientUpdateRequest
from app.serializers import (
    create_notification,
    serialize_clinical_note,
    serialize_measurement,
    serialize_patient,
    serialize_prescription,
    serialize_record,
)

router = APIRouter(prefix="/api/patients", tags=["Patients"])


@router.get("")
def list_patients(
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "patient":
        if not current_user.patient_profile:
            return {"patients": []}
        return {"patients": [serialize_patient(current_user.patient_profile)]}

    doctor = current_user.doctor_profile
    if not doctor:
        return {"patients": []}

    perms = (
        db.query(RecordPermission)
        .filter(
            RecordPermission.doctor_id == doctor.id,
            RecordPermission.status == "active",
        )
        .all()
    )
    authorized_ids = [p.patient_id for p in perms]
    if not authorized_ids:
        return {"patients": []}

    patients = db.query(Patient).filter(Patient.id.in_(authorized_ids)).all()
    results = []
    q = (search or "").strip().lower()
    for p in patients:
        s = serialize_patient(p)
        if q:
            if q not in (s.get("full_name", "").lower()) and q not in s["patient_code"].lower():
                continue
        s["record_count"] = db.query(MedicalRecord).filter(MedicalRecord.patient_id == p.id).count()
        s["pending_reviews"] = (
            db.query(MedicalRecord)
            .filter(MedicalRecord.patient_id == p.id, MedicalRecord.review_status == "pending_review")
            .count()
        )
        latest_rec = (
            db.query(MedicalRecord)
            .filter(MedicalRecord.patient_id == p.id)
            .order_by(MedicalRecord.record_date.desc())
            .first()
        )
        s["latest_record_date"] = latest_rec.record_date if latest_rec else None
        results.append(s)

    return {"patients": results}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreateRequest,
    request: Request,
    current_user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.email == payload.email.lower().strip()).first():
        raise HTTPException(status_code=400, detail="Email already registered.")

    user = User(
        email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role="patient",
        phone=payload.phone,
        avatar_color="#0284c7",
    )
    db.add(user)
    db.flush()

    count = db.query(Patient).count() + 1001
    patient = Patient(
        user_id=user.id,
        patient_code=f"MT-PT-{count}",
        date_of_birth=payload.date_of_birth,
        age=payload.age,
        gender=payload.gender,
        blood_group=payload.blood_group,
        height_cm=payload.height_cm,
        weight_kg=payload.weight_kg,
        allergies_json=json.dumps(payload.allergies),
        chronic_conditions_json=json.dumps(payload.chronic_conditions),
        emergency_contact=payload.emergency_contact,
        address=payload.address,
        is_sample_demo=False,
    )
    db.add(patient)
    db.flush()

    # Grant initial clinical relationship consent with registering doctor
    doc = current_user.doctor_profile
    if doc:
        db.add(
            RecordPermission(
                patient_id=patient.id,
                doctor_id=doc.id,
                granted_by_user_id=current_user.id,
                scope="full_history",
                status="active",
                notes=f"Initial care registration by {current_user.full_name}",
            )
        )

    db.commit()
    db.refresh(patient)

    log_audit(
        db,
        user=current_user,
        action="PATIENT_CREATED",
        resource_type="patient",
        resource_id=str(patient.id),
        patient_id=patient.id,
        details=f"Registered patient {patient.patient_code}",
        ip_address=request.client.host if request.client else "127.0.0.1",
    )
    return {"patient": serialize_patient(patient), "message": "Patient created successfully."}


@router.get("/{patient_id}")
def get_patient_detail(
    patient_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)

    records = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == patient.id)
        .order_by(MedicalRecord.record_date.desc(), MedicalRecord.id.desc())
        .all()
    )
    measurements = (
        db.query(MedicalMeasurement)
        .filter(MedicalMeasurement.patient_id == patient.id)
        .order_by(MedicalMeasurement.recorded_at.desc())
        .all()
    )
    prescriptions = (
        db.query(Prescription)
        .filter(Prescription.patient_id == patient.id)
        .order_by(Prescription.prescribed_date.desc())
        .all()
    )
    notes = (
        db.query(ClinicalNote)
        .filter(ClinicalNote.patient_id == patient.id)
        .order_by(ClinicalNote.created_at.desc())
        .all()
    )

    if current_user.role == "doctor":
        log_audit(
            db,
            user=current_user,
            action="PATIENT_HISTORY_ACCESSED",
            resource_type="patient",
            resource_id=str(patient.id),
            patient_id=patient.id,
            details=f"{current_user.full_name} viewed patient profile and records",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
        create_notification(
            db,
            user_id=patient.user_id,
            actor_user_id=current_user.id,
            notification_type="record_accessed",
            title="Shared Records Accessed",
            message=f"{current_user.full_name} accessed your shared medical profile.",
        )

    return {
        "patient": serialize_patient(patient),
        "records": [serialize_record(r, include_details=True) for r in records],
        "measurements": [serialize_measurement(m) for m in measurements],
        "prescriptions": [serialize_prescription(rx) for rx in prescriptions],
        "clinical_notes": [serialize_clinical_note(n) for n in notes],
    }


@router.put("/{patient_id}")
def update_patient(
    patient_id: int,
    payload: PatientUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)

    if payload.full_name is not None and patient.user:
        patient.user.full_name = payload.full_name.strip()
    if payload.phone is not None and patient.user:
        patient.user.phone = payload.phone.strip()

    for field in ("date_of_birth", "age", "gender", "blood_group", "height_cm", "weight_kg", "emergency_contact", "address"):
        val = getattr(payload, field)
        if val is not None:
            setattr(patient, field, val)

    if payload.allergies is not None:
        patient.allergies_json = json.dumps(payload.allergies)
    if payload.chronic_conditions is not None:
        patient.chronic_conditions_json = json.dumps(payload.chronic_conditions)

    db.commit()
    db.refresh(patient)
    log_audit(
        db,
        user=current_user,
        action="PATIENT_UPDATED",
        resource_type="patient",
        resource_id=str(patient.id),
        patient_id=patient.id,
        details="Updated patient demographics/clinical profile",
    )
    return {"patient": serialize_patient(patient), "message": "Patient updated."}


@router.get("/{patient_id}/timeline")
def get_patient_timeline(
    patient_id: int,
    category: Optional[str] = Query(default=None),
    hospital: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)
    events = []

    records = db.query(MedicalRecord).filter(MedicalRecord.patient_id == patient.id).all()
    for r in records:
        events.append({
            "id": f"record-{r.id}",
            "date": r.record_date,
            "type": r.category,
            "source_kind": "record",
            "record_id": r.id,
            "title": r.title,
            "hospital_or_lab": r.hospital_or_lab or "Patient Upload",
            "description": (
                r.ai_summary.overview[:200]
                if r.ai_summary
                else (r.raw_text[:180] if r.raw_text else f"{r.document_type.upper()} document uploaded.")
            ),
            "review_status": r.review_status,
            "is_sample_demo": r.is_sample_demo,
        })

    prescriptions = db.query(Prescription).filter(Prescription.patient_id == patient.id).all()
    for rx in prescriptions:
        events.append({
            "id": f"rx-{rx.id}",
            "date": rx.prescribed_date,
            "type": "prescription",
            "source_kind": "prescription",
            "record_id": rx.record_id,
            "title": f"Prescribed {rx.medication_name} ({rx.dosage})",
            "hospital_or_lab": rx.hospital_name or rx.prescribing_doctor or "Clinic",
            "description": f"{rx.frequency} • Duration: {rx.duration}. {rx.instructions}".strip(),
            "review_status": rx.status,
            "is_sample_demo": rx.is_sample_demo,
        })

    notes = db.query(ClinicalNote).filter(ClinicalNote.patient_id == patient.id).all()
    for n in notes:
        doc_name = n.doctor.user.full_name if n.doctor and n.doctor.user else "Clinician"
        doc_hosp = n.doctor.hospital_name if n.doctor else "MediTrace Clinic"
        events.append({
            "id": f"note-{n.id}",
            "date": n.created_at.strftime("%Y-%m-%d") if n.created_at else "",
            "type": "clinical_note",
            "source_kind": "clinical_note",
            "record_id": n.record_id,
            "title": n.title,
            "hospital_or_lab": f"{doc_name} • {doc_hosp}",
            "description": n.content,
            "review_status": "verified",
            "is_sample_demo": False,
        })

    measurements = db.query(MedicalMeasurement).filter(MedicalMeasurement.patient_id == patient.id).all()
    for m in measurements:
        val_txt = (
            f"{int(m.systolic)}/{int(m.diastolic)} {m.unit}"
            if m.systolic is not None and m.diastolic is not None
            else f"{m.value} {m.unit}"
        )
        events.append({
            "id": f"meas-{m.id}",
            "date": m.recorded_at,
            "type": "measurement",
            "source_kind": "measurement",
            "record_id": m.record_id,
            "title": f"{m.measurement_type.replace('_', ' ').title()}: {val_txt}",
            "hospital_or_lab": m.source.replace("_", " ").title(),
            "description": m.notes or "Recorded biometric measurement.",
            "review_status": "verified",
            "is_sample_demo": m.is_sample_demo,
        })

    # Apply filters
    filtered = []
    for ev in events:
        if category and category != "all" and ev["type"] != category:
            continue
        if hospital and hospital.lower() not in (ev["hospital_or_lab"] or "").lower():
            continue
        if start_date and ev["date"] < start_date:
            continue
        if end_date and ev["date"] > end_date:
            continue
        filtered.append(ev)

    filtered.sort(key=lambda x: x["date"], reverse=True)
    return {"patient": serialize_patient(patient), "timeline": filtered}


@router.get("/{patient_id}/report")
def generate_structured_patient_report(
    patient_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)
    p_data = serialize_patient(patient)
    records = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == patient.id)
        .order_by(MedicalRecord.record_date.desc())
        .all()
    )
    prescriptions = (
        db.query(Prescription)
        .filter(Prescription.patient_id == patient.id)
        .order_by(Prescription.prescribed_date.desc())
        .all()
    )
    measurements = (
        db.query(MedicalMeasurement)
        .filter(MedicalMeasurement.patient_id == patient.id)
        .order_by(MedicalMeasurement.recorded_at.desc())
        .all()
    )
    notes = (
        db.query(ClinicalNote)
        .filter(ClinicalNote.patient_id == patient.id)
        .order_by(ClinicalNote.created_at.desc())
        .all()
    )

    report = {
        "report_title": f"MediTrace Structured Clinical Summary — {p_data['full_name']} ({p_data['patient_code']})",
        "generated_by": current_user.full_name,
        "patient": p_data,
        "total_records": len(records),
        "active_medications": [serialize_prescription(rx) for rx in prescriptions if rx.status == "active"],
        "recent_measurements": [serialize_measurement(m) for m in measurements[:12]],
        "record_summaries": [
            {
                "record_id": r.id,
                "title": r.title,
                "category": r.category,
                "date": r.record_date,
                "hospital_or_lab": r.hospital_or_lab,
                "review_status": r.review_status,
                "summary": r.ai_summary.overview if r.ai_summary else "No AI summary generated yet.",
            }
            for r in records
        ],
        "clinical_notes": [serialize_clinical_note(n) for n in notes],
        "disclaimer": "Compiled by MediTrace Clinical Support Platform. Intended for clinical review; verify source reports before medical decisions.",
    }
    log_audit(
        db,
        user=current_user,
        action="STRUCTURED_REPORT_GENERATED",
        resource_type="patient",
        resource_id=str(patient.id),
        patient_id=patient.id,
        details="Generated structured longitudinal clinical report",
    )
    return {"report": report}

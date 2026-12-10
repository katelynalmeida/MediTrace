from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import get_current_user, log_audit, require_role, verify_patient_access
from app.database import get_db
from app.models import (
    Appointment,
    AuditLog,
    ClinicalNote,
    Doctor,
    MedicalMeasurement,
    MedicalRecord,
    Notification,
    Patient,
    Prescription,
    RecordPermission,
    User,
)
from app.schemas import (
    ClinicalNoteCreateRequest,
    GrantPermissionRequest,
    MeasurementCreateRequest,
    PrescriptionCreateRequest,
)
from app.serializers import (
    create_notification,
    serialize_clinical_note,
    serialize_doctor,
    serialize_measurement,
    serialize_notification,
    serialize_patient,
    serialize_permission,
    serialize_prescription,
    serialize_record,
)

router = APIRouter(prefix="/api", tags=["Clinical, Sharing & Analytics"])


# --- Measurements ---
@router.post("/measurements", status_code=status.HTTP_201_CREATED)
def create_measurement(
    payload: MeasurementCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, payload.patient_id)
    m = MedicalMeasurement(
        patient_id=patient.id,
        measurement_type=payload.measurement_type,
        systolic=payload.systolic,
        diastolic=payload.diastolic,
        value=payload.value,
        unit=payload.unit,
        source=payload.source or ("manual" if current_user.role == "patient" else "clinician_entry"),
        recorded_at=payload.recorded_at,
        notes=payload.notes,
        is_sample_demo=False,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    log_audit(
        db,
        user=current_user,
        action="MEASUREMENT_RECORDED",
        resource_type="measurement",
        resource_id=str(m.id),
        patient_id=patient.id,
        details=f"Recorded {m.measurement_type}",
    )
    return {"measurement": serialize_measurement(m)}


@router.get("/measurements/{patient_id}")
def get_patient_measurements(
    patient_id: int,
    measurement_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)
    query = db.query(MedicalMeasurement).filter(MedicalMeasurement.patient_id == patient.id)
    if measurement_type and measurement_type != "all":
        query = query.filter(MedicalMeasurement.measurement_type == measurement_type)
    items = query.order_by(MedicalMeasurement.recorded_at.asc()).all()
    return {"measurements": [serialize_measurement(m) for m in items]}


# --- Clinical Notes ---
@router.post("/notes", status_code=status.HTTP_201_CREATED)
def create_clinical_note(
    payload: ClinicalNoteCreateRequest,
    current_user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, payload.patient_id)
    doc = current_user.doctor_profile
    if not doc:
        raise HTTPException(status_code=403, detail="Doctor profile required.")

    note = ClinicalNote(
        patient_id=patient.id,
        doctor_id=doc.id,
        record_id=payload.record_id,
        title=payload.title.strip(),
        note_type=payload.note_type,
        content=payload.content.strip(),
    )
    db.add(note)
    db.commit()
    db.refresh(note)

    create_notification(
        db,
        user_id=patient.user_id,
        actor_user_id=current_user.id,
        notification_type="clinical_note_added",
        title="New Clinical Note Added",
        message=f"{current_user.full_name} added a clinical note: '{note.title}'.",
        related_record_id=payload.record_id,
    )
    log_audit(
        db,
        user=current_user,
        action="CLINICAL_NOTE_CREATED",
        resource_type="clinical_note",
        resource_id=str(note.id),
        patient_id=patient.id,
        details=f"Added clinical note '{note.title}'",
    )
    return {"note": serialize_clinical_note(note)}


@router.get("/notes/{patient_id}")
def get_clinical_notes(
    patient_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)
    notes = (
        db.query(ClinicalNote)
        .filter(ClinicalNote.patient_id == patient.id)
        .order_by(ClinicalNote.created_at.desc())
        .all()
    )
    return {"notes": [serialize_clinical_note(n) for n in notes]}


# --- Prescriptions ---
@router.post("/prescriptions", status_code=status.HTTP_201_CREATED)
def create_prescription(
    payload: PrescriptionCreateRequest,
    current_user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, payload.patient_id)
    doc = current_user.doctor_profile
    rx = Prescription(
        patient_id=patient.id,
        doctor_id=doc.id if doc else None,
        record_id=payload.record_id,
        medication_name=payload.medication_name.strip(),
        dosage=payload.dosage.strip(),
        frequency=payload.frequency.strip(),
        duration=payload.duration.strip(),
        prescribed_date=payload.prescribed_date,
        prescribing_doctor=current_user.full_name,
        hospital_name=doc.hospital_name if doc else "",
        instructions=payload.instructions.strip(),
        status=payload.status,
        is_sample_demo=False,
    )
    db.add(rx)
    db.commit()
    db.refresh(rx)
    return {"prescription": serialize_prescription(rx)}


@router.get("/prescriptions/{patient_id}")
def get_prescriptions(
    patient_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = verify_patient_access(db, current_user, patient_id)
    items = (
        db.query(Prescription)
        .filter(Prescription.patient_id == patient.id)
        .order_by(Prescription.prescribed_date.desc())
        .all()
    )
    return {"prescriptions": [serialize_prescription(rx) for rx in items]}


# --- Consent-based Sharing ---
@router.get("/sharing/doctors")
def list_available_doctors(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doctors = db.query(Doctor).all()
    return {"doctors": [serialize_doctor(d) for d in doctors]}


@router.post("/sharing/grant", status_code=status.HTTP_201_CREATED)
def grant_sharing_permission(
    payload: GrantPermissionRequest,
    current_user: User = Depends(require_role("patient")),
    db: Session = Depends(get_db),
):
    patient = current_user.patient_profile
    if not patient:
        raise HTTPException(status_code=400, detail="Patient profile not found.")

    doctor = None
    if payload.doctor_id:
        doctor = db.query(Doctor).filter(Doctor.id == payload.doctor_id).first()
    elif payload.doctor_code:
        doctor = db.query(Doctor).filter(Doctor.doctor_code == payload.doctor_code.strip()).first()
    elif payload.doctor_email:
        u = db.query(User).filter(User.email == payload.doctor_email.lower().strip(), User.role == "doctor").first()
        doctor = u.doctor_profile if u else None

    if not doctor:
        raise HTTPException(status_code=404, detail="Target doctor not found.")

    existing = (
        db.query(RecordPermission)
        .filter(
            RecordPermission.patient_id == patient.id,
            RecordPermission.doctor_id == doctor.id,
            RecordPermission.status == "active",
        )
        .first()
    )
    if existing:
        existing.scope = payload.scope
        existing.notes = payload.notes
        db.commit()
        db.refresh(existing)
        return {"permission": serialize_permission(existing), "message": "Sharing permission updated."}

    perm = RecordPermission(
        patient_id=patient.id,
        doctor_id=doctor.id,
        granted_by_user_id=current_user.id,
        scope=payload.scope,
        status="active",
        notes=payload.notes,
    )
    db.add(perm)
    db.commit()
    db.refresh(perm)

    create_notification(
        db,
        user_id=doctor.user_id,
        actor_user_id=current_user.id,
        notification_type="permission_granted",
        title="Patient Shared Medical Records",
        message=f"{current_user.full_name} ({patient.patient_code}) granted you {payload.scope.replace('_', ' ')} access.",
    )
    log_audit(
        db,
        user=current_user,
        action="PERMISSION_GRANTED",
        resource_type="record_permission",
        resource_id=str(perm.id),
        patient_id=patient.id,
        details=f"Granted access to {doctor.user.full_name} ({doctor.doctor_code})",
    )
    return {"permission": serialize_permission(perm), "message": f"Access granted to {doctor.user.full_name}."}


@router.get("/sharing/permissions")
def get_sharing_permissions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "patient":
        if not current_user.patient_profile:
            return {"permissions": []}
        perms = (
            db.query(RecordPermission)
            .filter(RecordPermission.patient_id == current_user.patient_profile.id)
            .order_by(RecordPermission.granted_at.desc())
            .all()
        )
    else:
        if not current_user.doctor_profile:
            return {"permissions": []}
        perms = (
            db.query(RecordPermission)
            .filter(RecordPermission.doctor_id == current_user.doctor_profile.id)
            .order_by(RecordPermission.granted_at.desc())
            .all()
        )
    return {"permissions": [serialize_permission(p) for p in perms]}


@router.delete("/sharing/revoke/{permission_id}")
def revoke_sharing_permission(
    permission_id: int,
    current_user: User = Depends(require_role("patient")),
    db: Session = Depends(get_db),
):
    patient = current_user.patient_profile
    perm = db.query(RecordPermission).filter(RecordPermission.id == permission_id).first()
    if not perm or not patient or perm.patient_id != patient.id:
        raise HTTPException(status_code=404, detail="Sharing permission not found.")

    perm.status = "revoked"
    perm.revoked_at = datetime.now(timezone.utc)
    db.commit()

    if perm.doctor:
        create_notification(
            db,
            user_id=perm.doctor.user_id,
            actor_user_id=current_user.id,
            notification_type="permission_revoked",
            title="Record Access Revoked",
            message=f"{current_user.full_name} ({patient.patient_code}) revoked access to their medical records.",
        )
    log_audit(
        db,
        user=current_user,
        action="PERMISSION_REVOKED",
        resource_type="record_permission",
        resource_id=str(perm.id),
        patient_id=patient.id,
        details="Revoked doctor sharing permission",
    )
    return {"message": "Sharing permission revoked."}


# --- Notifications ---
@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.is_read == False)
        .count()
    )
    return {
        "notifications": [serialize_notification(n) for n in items],
        "unread_count": unread_count,
    }


@router.put("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"notification": serialize_notification(n)}


@router.put("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read == False
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read."}


# --- Dashboard Overview ---
@router.get("/dashboard/overview")
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "doctor":
        doc = current_user.doctor_profile
        allowed_ids = [
            p.patient_id
            for p in db.query(RecordPermission)
            .filter(RecordPermission.doctor_id == doc.id, RecordPermission.status == "active")
            .all()
        ] if doc else []

        records = (
            db.query(MedicalRecord)
            .filter(MedicalRecord.patient_id.in_(allowed_ids))
            .order_by(MedicalRecord.created_at.desc())
            .all()
            if allowed_ids
            else []
        )
        pending_reviews = sum(1 for r in records if r.review_status == "pending_review")
        appointments = (
            db.query(Appointment)
            .filter(Appointment.doctor_id == doc.id)
            .order_by(Appointment.scheduled_at.asc())
            .all()
            if doc
            else []
        )
        appt_list = []
        for a in appointments:
            pat = db.query(Patient).filter(Patient.id == a.patient_id).first()
            appt_list.append({
                "id": a.id,
                "patient_id": a.patient_id,
                "patient_name": pat.user.full_name if pat and pat.user else "",
                "patient_code": pat.patient_code if pat else "",
                "title": a.title,
                "scheduled_at": a.scheduled_at,
                "status": a.status,
                "location": a.location,
            })

        recent_logs = (
            db.query(AuditLog)
            .filter(AuditLog.patient_id.in_(allowed_ids))
            .order_by(AuditLog.created_at.desc())
            .limit(8)
            .all()
            if allowed_ids
            else []
        )

        return {
            "role": "doctor",
            "stats": {
                "total_patients": len(allowed_ids),
                "total_records": len(records),
                "pending_reviews": pending_reviews,
                "upcoming_appointments": len(appt_list),
            },
            "recent_reports": [serialize_record(r, include_details=True) for r in records[:5]],
            "appointments": appt_list,
            "recent_activity": [
                {
                    "id": log.id,
                    "action": log.action,
                    "details": log.details,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                }
                for log in recent_logs
            ],
        }

    # Patient dashboard overview
    pat = current_user.patient_profile
    if not pat:
        return {"role": "patient", "stats": {}}

    records = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == pat.id)
        .order_by(MedicalRecord.record_date.desc(), MedicalRecord.id.desc())
        .all()
    )
    measurements = (
        db.query(MedicalMeasurement)
        .filter(MedicalMeasurement.patient_id == pat.id)
        .order_by(MedicalMeasurement.recorded_at.desc())
        .all()
    )
    prescriptions = (
        db.query(Prescription)
        .filter(Prescription.patient_id == pat.id, Prescription.status == "active")
        .all()
    )
    active_shares = (
        db.query(RecordPermission)
        .filter(RecordPermission.patient_id == pat.id, RecordPermission.status == "active")
        .count()
    )

    latest_bp = next((m for m in measurements if m.measurement_type == "blood_pressure"), None)
    latest_hr = next((m for m in measurements if m.measurement_type == "heart_rate"), None)
    latest_glucose = next((m for m in measurements if m.measurement_type in {"blood_glucose", "glucose"}), None)

    return {
        "role": "patient",
        "patient": serialize_patient(pat),
        "stats": {
            "total_records": len(records),
            "active_prescriptions": len(prescriptions),
            "shared_doctors": active_shares,
            "measurements_logged": len(measurements),
        },
        "latest_vitals": {
            "blood_pressure": serialize_measurement(latest_bp) if latest_bp else None,
            "heart_rate": serialize_measurement(latest_hr) if latest_hr else None,
            "blood_glucose": serialize_measurement(latest_glucose) if latest_glucose else None,
        },
        "recent_records": [serialize_record(r, include_details=True) for r in records[:4]],
        "active_prescriptions": [serialize_prescription(rx) for rx in prescriptions],
    }


@router.get("/audit-logs")
def get_audit_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "patient" and current_user.patient_profile:
        logs = (
            db.query(AuditLog)
            .filter(
                (AuditLog.user_id == current_user.id)
                | (AuditLog.patient_id == current_user.patient_profile.id)
            )
            .order_by(AuditLog.created_at.desc())
            .limit(40)
            .all()
        )
    else:
        doc = current_user.doctor_profile
        allowed_ids = [
            p.patient_id
            for p in db.query(RecordPermission)
            .filter(RecordPermission.doctor_id == doc.id, RecordPermission.status == "active")
            .all()
        ] if doc else []
        query = db.query(AuditLog).filter(AuditLog.user_id == current_user.id)
        if allowed_ids:
            query = db.query(AuditLog).filter(
                (AuditLog.user_id == current_user.id) | (AuditLog.patient_id.in_(allowed_ids))
            )
        logs = query.order_by(AuditLog.created_at.desc()).limit(40).all()

    return {
        "audit_logs": [
            {
                "id": l.id,
                "user_role": l.user_role,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "patient_id": l.patient_id,
                "details": l.details,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
    }

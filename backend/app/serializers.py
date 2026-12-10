import json
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models import (
    AISummary,
    ClinicalNote,
    Doctor,
    ExtractedEntity,
    MedicalMeasurement,
    MedicalRecord,
    Notification,
    Patient,
    Prescription,
    RecordPermission,
    User,
)


def safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def serialize_user(user: User) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "phone": user.phone,
        "avatar_color": user.avatar_color,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
    if user.role == "patient" and user.patient_profile:
        data["patient_profile"] = serialize_patient(user.patient_profile, include_user=False)
    if user.role == "doctor" and user.doctor_profile:
        data["doctor_profile"] = serialize_doctor(user.doctor_profile, include_user=False)
    return data


def serialize_doctor(doctor: Doctor, include_user: bool = True) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": doctor.id,
        "user_id": doctor.user_id,
        "doctor_code": doctor.doctor_code,
        "specialization": doctor.specialization,
        "hospital_name": doctor.hospital_name,
        "department": doctor.department,
        "license_number": doctor.license_number,
        "experience_years": doctor.experience_years,
        "bio": doctor.bio,
        "contact_phone": doctor.contact_phone,
    }
    if include_user and doctor.user:
        data["full_name"] = doctor.user.full_name
        data["email"] = doctor.user.email
        data["avatar_color"] = doctor.user.avatar_color
    return data


def serialize_patient(patient: Patient, include_user: bool = True) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": patient.id,
        "user_id": patient.user_id,
        "patient_code": patient.patient_code,
        "date_of_birth": patient.date_of_birth,
        "age": patient.age,
        "gender": patient.gender,
        "blood_group": patient.blood_group,
        "height_cm": patient.height_cm,
        "weight_kg": patient.weight_kg,
        "allergies": safe_json_loads(patient.allergies_json, []),
        "chronic_conditions": safe_json_loads(patient.chronic_conditions_json, []),
        "emergency_contact": patient.emergency_contact,
        "address": patient.address,
        "created_at": patient.created_at.isoformat() if patient.created_at else None,
    }
    if include_user and patient.user:
        data["full_name"] = patient.user.full_name
        data["email"] = patient.user.email
        data["phone"] = patient.user.phone
        data["avatar_color"] = patient.user.avatar_color
    return data


def serialize_entity(entity: ExtractedEntity) -> Dict[str, Any]:
    return {
        "id": entity.id,
        "record_id": entity.record_id,
        "source_record_id": entity.record_id,
        "entity_type": entity.entity_type,
        "entity_name": entity.entity_name,
        "entity_value": entity.entity_value,
        "unit": entity.unit,
        "reference_range": entity.reference_range,
        "page_number": getattr(entity, "page_number", 1) or 1,
        "confidence": entity.confidence,
        "verified_by_user": entity.verified_by_user,
    }


def serialize_summary(summary: Optional[AISummary]) -> Optional[Dict[str, Any]]:
    if not summary:
        return None
    return {
        "id": summary.id,
        "record_id": summary.record_id,
        "overview": summary.overview,
        "key_findings": safe_json_loads(summary.key_findings_json, []),
        "recorded_measurements": safe_json_loads(summary.recorded_measurements_json, []),
        "historical_context": summary.historical_context,
        "professional_review_notes": summary.professional_review_notes,
        "patient_friendly_explanation": summary.patient_friendly_explanation,
        "model_used": summary.model_used,
        "disclaimer": summary.disclaimer,
        "created_at": summary.created_at.isoformat() if summary.created_at else None,
        "updated_at": summary.updated_at.isoformat() if summary.updated_at else None,
    }


def serialize_record(record: MedicalRecord, include_details: bool = False) -> Dict[str, Any]:
    patient_name = record.patient.user.full_name if record.patient and record.patient.user else ""
    patient_code = record.patient.patient_code if record.patient else ""
    data: Dict[str, Any] = {
        "id": record.id,
        "patient_id": record.patient_id,
        "patient_name": patient_name,
        "patient_code": patient_code,
        "uploaded_by_user_id": record.uploaded_by_user_id,
        "title": record.title,
        "category": record.category,
        "record_date": record.record_date,
        "hospital_or_lab": record.hospital_or_lab,
        "document_type": record.document_type,
        "modality": record.modality,
        "file_name": record.file_name,
        "file_size": record.file_size,
        "mime_type": record.mime_type,
        "processing_status": record.processing_status,
        "review_status": record.review_status,
        "status_message": getattr(record, "status_message", "") or "",
        "error_message": getattr(record, "error_message", "") or "",
        "file_hash": getattr(record, "file_hash", None),
        "patient_name_warning": getattr(record, "patient_name_warning", "") or "",
        "ocr_confidence": record.ocr_confidence,
        "ocr_engine": record.ocr_engine,
        "has_summary": record.ai_summary is not None,
        "entity_count": len(record.extracted_entities),
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
    }
    if include_details:
        data["raw_text"] = record.raw_text
        data["extracted_entities"] = [serialize_entity(e) for e in record.extracted_entities]
        data["ai_summary"] = serialize_summary(record.ai_summary)
    return data


def serialize_measurement(m: MedicalMeasurement) -> Dict[str, Any]:
    return {
        "id": m.id,
        "patient_id": m.patient_id,
        "record_id": m.record_id,
        "measurement_type": m.measurement_type,
        "systolic": m.systolic,
        "diastolic": m.diastolic,
        "value": m.value,
        "unit": m.unit,
        "source": m.source,
        "recorded_at": m.recorded_at,
        "notes": m.notes,
    }


def serialize_prescription(p: Prescription) -> Dict[str, Any]:
    return {
        "id": p.id,
        "patient_id": p.patient_id,
        "doctor_id": p.doctor_id,
        "record_id": p.record_id,
        "medication_name": p.medication_name,
        "dosage": p.dosage,
        "frequency": p.frequency,
        "duration": p.duration,
        "prescribed_date": p.prescribed_date,
        "prescribing_doctor": p.prescribing_doctor,
        "hospital_name": p.hospital_name,
        "instructions": p.instructions,
        "status": p.status,
    }


def serialize_clinical_note(n: ClinicalNote) -> Dict[str, Any]:
    doc_name = n.doctor.user.full_name if n.doctor and n.doctor.user else "Clinician"
    doc_spec = n.doctor.specialization if n.doctor else ""
    return {
        "id": n.id,
        "patient_id": n.patient_id,
        "doctor_id": n.doctor_id,
        "doctor_name": doc_name,
        "doctor_specialization": doc_spec,
        "record_id": n.record_id,
        "title": n.title,
        "note_type": n.note_type,
        "content": n.content,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def serialize_permission(perm: RecordPermission) -> Dict[str, Any]:
    return {
        "id": perm.id,
        "patient_id": perm.patient_id,
        "patient_name": perm.patient.user.full_name if perm.patient and perm.patient.user else "",
        "patient_code": perm.patient.patient_code if perm.patient else "",
        "doctor_id": perm.doctor_id,
        "doctor_name": perm.doctor.user.full_name if perm.doctor and perm.doctor.user else "",
        "doctor_code": perm.doctor.doctor_code if perm.doctor else "",
        "doctor_specialization": perm.doctor.specialization if perm.doctor else "",
        "doctor_hospital": perm.doctor.hospital_name if perm.doctor else "",
        "scope": perm.scope,
        "status": perm.status,
        "notes": perm.notes,
        "granted_at": perm.granted_at.isoformat() if perm.granted_at else None,
        "revoked_at": perm.revoked_at.isoformat() if perm.revoked_at else None,
    }


def serialize_notification(n: Notification) -> Dict[str, Any]:
    return {
        "id": n.id,
        "user_id": n.user_id,
        "notification_type": n.notification_type,
        "title": n.title,
        "message": n.message,
        "related_record_id": n.related_record_id,
        "is_read": n.is_read,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def create_notification(
    db: Session,
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    actor_user_id: Optional[int] = None,
    related_record_id: Optional[int] = None,
):
    notif = Notification(
        user_id=user_id,
        actor_user_id=actor_user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        related_record_id=related_record_id,
        is_read=False,
    )
    db.add(notif)
    db.commit()

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai_pipeline import (
    chunk_text,
    compute_embedding,
    extract_medical_entities,
    extract_text_from_file,
    generate_ai_summary,
)
from app.auth import get_current_user, log_audit, verify_patient_access
from app.config import UPLOAD_DIR, settings
from app.database import get_db
from app.models import (
    AISummary,
    DocumentEmbedding,
    ExtractedEntity,
    MedicalMeasurement,
    MedicalRecord,
    Patient,
    RecordPermission,
    User,
)
from app.schemas import RecordReviewUpdateRequest
from app.serializers import create_notification, serialize_record

router = APIRouter(prefix="/api/records", tags=["Medical Records"])


def _infer_doc_type_and_modality(ext: str, category: str) -> tuple[str, str]:
    if ext == ".pdf":
        return ("pdf", "unstructured")
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        if category in {"imaging", "ecg"}:
            return ("image", "medical_image")
        return ("image", "unstructured")
    if ext in {".csv", ".json"}:
        return ("signal", "signal")
    return ("text", "unstructured")


def _auto_save_extracted_measurements(db: Session, record: MedicalRecord, entities: list[dict]):
    for e in entities:
        if e["entity_type"] != "measurement":
            continue
        name = e["entity_name"].lower()
        val_str = e["entity_value"]
        if "blood pressure" in name and "/" in val_str:
            parts = val_str.split("/")
            try:
                sys_v, dia_v = float(parts[0]), float(parts[1])
                db.add(
                    MedicalMeasurement(
                        patient_id=record.patient_id,
                        record_id=record.id,
                        measurement_type="blood_pressure",
                        systolic=sys_v,
                        diastolic=dia_v,
                        unit="mmHg",
                        source="ocr_extracted",
                        recorded_at=record.record_date,
                        notes=f"Extracted from {record.title}",
                    )
                )
            except ValueError:
                pass
        elif "heart rate" in name:
            try:
                db.add(
                    MedicalMeasurement(
                        patient_id=record.patient_id,
                        record_id=record.id,
                        measurement_type="heart_rate",
                        value=float(val_str),
                        unit="bpm",
                        source="ocr_extracted",
                        recorded_at=record.record_date,
                        notes=f"Extracted from {record.title}",
                    )
                )
            except ValueError:
                pass
        elif "blood glucose" in name:
            try:
                db.add(
                    MedicalMeasurement(
                        patient_id=record.patient_id,
                        record_id=record.id,
                        measurement_type="blood_glucose",
                        value=float(val_str),
                        unit=e.get("unit") or "mg/dL",
                        source="ocr_extracted",
                        recorded_at=record.record_date,
                        notes=f"Extracted from {record.title}",
                    )
                )
            except ValueError:
                pass


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_medical_records(
    request: Request,
    files: List[UploadFile] = File(...),
    patient_id: Optional[int] = Form(default=None),
    title: Optional[str] = Form(default=None),
    category: str = Form(default="lab_report"),
    record_date: Optional[str] = Form(default=None),
    hospital_or_lab: str = Form(default=""),
    run_ai: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "patient":
        if not current_user.patient_profile:
            raise HTTPException(status_code=400, detail="Patient profile missing.")
        target_patient_id = current_user.patient_profile.id
    else:
        if not patient_id:
            raise HTTPException(status_code=400, detail="patient_id is required when a doctor uploads a record.")
        target_patient_id = patient_id

    patient = verify_patient_access(db, current_user, target_patient_id)
    effective_date = record_date or datetime.now().strftime("%Y-%m-%d")
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    created_records = []
    for idx, up_file in enumerate(files):
        orig_name = up_file.filename or f"document_{idx}.bin"
        ext = Path(orig_name).suffix.lower()
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(settings.ALLOWED_EXTENSIONS)}",
            )

        content = await up_file.read()
        if len(content) == 0:
            raise HTTPException(status_code=400, detail=f"Uploaded file '{orig_name}' is empty.")
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"File '{orig_name}' exceeds {settings.MAX_UPLOAD_SIZE_MB}MB size limit.",
            )

        safe_filename = f"{uuid.uuid4().hex}_{Path(orig_name).name.replace(' ', '_')}"
        dest_path = UPLOAD_DIR / safe_filename
        dest_path.write_bytes(content)

        doc_type, modality = _infer_doc_type_and_modality(ext, category)
        rec_title = (
            title.strip()
            if title and len(files) == 1
            else (f"{title.strip()} ({idx + 1})" if title else Path(orig_name).stem.replace("_", " ").title())
        )

        record = MedicalRecord(
            patient_id=patient.id,
            uploaded_by_user_id=current_user.id,
            title=rec_title,
            category=category,
            record_date=effective_date,
            hospital_or_lab=hospital_or_lab.strip(),
            document_type=doc_type,
            modality=modality,
            file_name=orig_name,
            file_path=str(dest_path),
            file_size=len(content),
            mime_type=up_file.content_type or "application/octet-stream",
            processing_status="processing" if run_ai else "pending",
            review_status="pending_review",
            is_sample_demo=False,
        )
        db.add(record)
        db.flush()

        if run_ai:
            raw_text, conf, engine_name = extract_text_from_file(str(dest_path), record.mime_type)
            record.raw_text = raw_text
            record.ocr_confidence = conf
            record.ocr_engine = engine_name
            record.processing_status = "completed"

            entities = extract_medical_entities(raw_text)
            for e in entities:
                db.add(
                    ExtractedEntity(
                        record_id=record.id,
                        entity_type=e["entity_type"],
                        entity_name=e["entity_name"],
                        entity_value=e["entity_value"],
                        unit=e["unit"],
                        reference_range=e["reference_range"],
                        confidence=e["confidence"],
                        verified_by_user=False,
                    )
                )
            _auto_save_extracted_measurements(db, record, entities)

            summary = generate_ai_summary(
                record_title=record.title,
                category=record.category,
                record_date=record.record_date,
                hospital_or_lab=record.hospital_or_lab,
                raw_text=raw_text,
                entities=entities,
            )
            db.add(
                AISummary(
                    record_id=record.id,
                    overview=summary["overview"],
                    key_findings_json=json.dumps(summary["key_findings"]),
                    recorded_measurements_json=json.dumps(summary["recorded_measurements"]),
                    historical_context=summary["historical_context"],
                    professional_review_notes=summary["professional_review_notes"],
                    patient_friendly_explanation=summary["patient_friendly_explanation"],
                    model_used=summary["model_used"],
                    is_demo_mode=summary["is_demo_mode"],
                    disclaimer=summary["disclaimer"],
                )
            )

            chunks = chunk_text(
                f"{record.title}\nDate: {record.record_date}\nFacility: {record.hospital_or_lab}\n\n{raw_text}"
            )
            for c_idx, ch in enumerate(chunks):
                db.add(
                    DocumentEmbedding(
                        record_id=record.id,
                        patient_id=patient.id,
                        chunk_index=c_idx,
                        chunk_text=ch,
                        embedding_json=json.dumps(compute_embedding(ch)),
                        token_count=len(ch.split()),
                    )
                )

        db.commit()
        db.refresh(record)
        created_records.append(serialize_record(record, include_details=True))

        log_audit(
            db,
            user=current_user,
            action="RECORD_UPLOADED",
            resource_type="medical_record",
            resource_id=str(record.id),
            patient_id=patient.id,
            details=f"Uploaded '{record.title}' ({record.category})",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )

        # Notify patient & authorized doctors
        if current_user.role == "doctor":
            create_notification(
                db,
                user_id=patient.user_id,
                actor_user_id=current_user.id,
                notification_type="record_uploaded",
                title="New Medical Record Added",
                message=f"{current_user.full_name} uploaded '{record.title}' to your profile.",
                related_record_id=record.id,
            )
        else:
            create_notification(
                db,
                user_id=patient.user_id,
                actor_user_id=current_user.id,
                notification_type="processing_completed",
                title="Record Processed & Summarized",
                message=f"'{record.title}' has completed OCR extraction and AI summary generation.",
                related_record_id=record.id,
            )
            active_perms = (
                db.query(RecordPermission)
                .filter(RecordPermission.patient_id == patient.id, RecordPermission.status == "active")
                .all()
            )
            for perm in active_perms:
                if perm.doctor:
                    create_notification(
                        db,
                        user_id=perm.doctor.user_id,
                        actor_user_id=current_user.id,
                        notification_type="record_uploaded",
                        title="Patient Uploaded New Report",
                        message=f"{patient.user.full_name} ({patient.patient_code}) uploaded '{record.title}'.",
                        related_record_id=record.id,
                    )

    return {
        "message": f"Uploaded and processed {len(created_records)} medical record(s).",
        "records": created_records,
        "record": created_records[0] if created_records else None,
    }


@router.get("")
def list_records(
    patient_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(MedicalRecord)

    if current_user.role == "patient":
        if not current_user.patient_profile:
            return {"records": []}
        query = query.filter(MedicalRecord.patient_id == current_user.patient_profile.id)
    else:
        doc = current_user.doctor_profile
        if not doc:
            return {"records": []}
        allowed_ids = [
            p.patient_id
            for p in db.query(RecordPermission)
            .filter(RecordPermission.doctor_id == doc.id, RecordPermission.status == "active")
            .all()
        ]
        if patient_id is not None:
            if patient_id not in allowed_ids:
                raise HTTPException(status_code=403, detail="Not authorized to access this patient's records.")
            query = query.filter(MedicalRecord.patient_id == patient_id)
        else:
            if not allowed_ids:
                return {"records": []}
            query = query.filter(MedicalRecord.patient_id.in_(allowed_ids))

    if category and category != "all":
        query = query.filter(MedicalRecord.category == category)
    if review_status and review_status != "all":
        query = query.filter(MedicalRecord.review_status == review_status)

    records = query.order_by(MedicalRecord.record_date.desc(), MedicalRecord.id.desc()).all()
    q = (search or "").strip().lower()
    serialized = []
    for r in records:
        item = serialize_record(r, include_details=True)
        if q:
            haystack = f"{item['title']} {item['hospital_or_lab']} {item['patient_name']} {item['patient_code']} {item.get('raw_text', '')}".lower()
            if q not in haystack:
                continue
        serialized.append(item)

    return {"records": serialized}


@router.get("/{record_id}")
def get_record_detail(
    record_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    if current_user.role == "doctor":
        log_audit(
            db,
            user=current_user,
            action="RECORD_VIEWED",
            resource_type="medical_record",
            resource_id=str(record.id),
            patient_id=record.patient_id,
            details=f"Viewed '{record.title}'",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    return {"record": serialize_record(record, include_details=True)}


@router.get("/{record_id}/file")
def download_or_preview_record_file(
    record_id: int,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)
    file_path = Path(record.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on disk.")

    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{record.file_name}"'
    else:
        headers["Content-Disposition"] = f'inline; filename="{record.file_name}"'

    return FileResponse(
        path=str(file_path),
        media_type=record.mime_type or "application/octet-stream",
        headers=headers,
    )


@router.put("/{record_id}")
def update_record_metadata(
    record_id: int,
    payload: RecordReviewUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    record.review_status = payload.review_status
    if payload.title:
        record.title = payload.title.strip()
    if payload.category:
        record.category = payload.category
    if payload.hospital_or_lab is not None:
        record.hospital_or_lab = payload.hospital_or_lab

    db.commit()
    db.refresh(record)
    log_audit(
        db,
        user=current_user,
        action="RECORD_UPDATED",
        resource_type="medical_record",
        resource_id=str(record.id),
        patient_id=record.patient_id,
        details=f"Updated review status to {record.review_status}",
    )
    return {"record": serialize_record(record, include_details=True)}


@router.delete("/{record_id}")
def delete_record(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    # Patients can delete their own records; doctors can delete records they uploaded
    if current_user.role == "doctor" and record.uploaded_by_user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Doctors can only delete records they uploaded; patients retain ownership of self-uploaded records.",
        )

    file_path = Path(record.file_path)
    title = record.title
    patient_id = record.patient_id
    db.delete(record)
    db.commit()

    if file_path.exists() and not record.is_sample_demo:
        try:
            file_path.unlink()
        except Exception:
            pass

    log_audit(
        db,
        user=current_user,
        action="RECORD_DELETED",
        resource_type="medical_record",
        resource_id=str(record_id),
        patient_id=patient_id,
        details=f"Deleted medical record '{title}'",
    )
    return {"message": f"Record '{title}' deleted successfully."}

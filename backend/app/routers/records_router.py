import hashlib
import json
import mimetypes
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

import app.database as database_mod
from app.storage_backend import (
    delete_stored_file,
    materialize_local_file,
    read_stored_bytes,
    save_uploaded_bytes,
)
from app.ai_pipeline import (
    chunk_pages_and_text,
    compute_embeddings_batch,
    extract_measurements_from_entities,
    extract_prescriptions_from_entities,
    extract_structured_and_entities,
    extract_text_from_file,
    generate_ai_summary,
    get_vector_store,
)
from app.auth import (
    create_signed_file_params,
    get_current_user,
    log_audit,
    security,
    verify_patient_access,
    verify_signed_file_params,
)
from app.config import UPLOAD_DIR, settings
from app.database import get_db
from app.models import (
    AISummary,
    DocumentEmbedding,
    ExtractedEntity,
    MedicalMeasurement,
    MedicalRecord,
    Patient,
    Prescription,
    RecordPermission,
    User,
)
from app.schemas import RecordReviewUpdateRequest
from app.serializers import create_notification, serialize_record

router = APIRouter(prefix="/api/records", tags=["Medical Records"])


def _infer_doc_type_and_modality(ext: str, category: str) -> tuple[str, str]:
    if ext == ".pdf":
        return ("pdf", "unstructured")
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}:
        if category in {"imaging", "ecg"}:
            return ("image", "medical_image")
        return ("image", "unstructured")
    if ext in {".csv", ".json"}:
        return ("signal", "signal")
    return ("text", "unstructured")


def _resolve_media_type(record: MedicalRecord) -> str:
    mime = (record.mime_type or "").strip().lower()
    if mime and mime != "application/octet-stream":
        return mime
    ext = Path(record.file_name or "").suffix.lower()
    ext_map = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".bmp": "image/bmp",
        ".tiff": "image/tiff",
        ".tif": "image/tiff",
        ".csv": "text/csv",
        ".json": "application/json",
        ".txt": "text/plain",
    }
    if ext in ext_map:
        return ext_map[ext]
    guessed, _ = mimetypes.guess_type(record.file_name or "")
    return guessed or "application/octet-stream"


def _notify_shared_doctors(db: Session, patient: Patient, actor_user_id: int, record: MedicalRecord) -> None:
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
                actor_user_id=actor_user_id,
                notification_type="record_uploaded",
                title="Patient Uploaded New Report",
                message=f"{patient.user.full_name} ({patient.patient_code}) uploaded '{record.title}'.",
                related_record_id=record.id,
            )


def process_record_pipeline(record_id: int, run_ai: bool = True) -> None:
    """
    Async background pipeline moving a queued record cleanly through:
    queued -> processing -> completed | needs_review | failed.
    Wraps each stage in try/except so an unreadable document or partial failure
    never crashes the worker or invents placeholder clinical data.
    """
    db = database_mod.SessionLocal()
    vector_store = get_vector_store()
    try:
        record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
        if not record:
            return

        if not run_ai:
            record.processing_status = "needs_review"
            record.status_message = "AI extraction skipped at upload. Click Retry to extract data."
            db.commit()
            return

        # Stage 1: Text layer & OCR
        record.processing_status = "processing"
        record.status_message = "Reading document text & OCR..."
        record.error_message = ""
        db.commit()

        local_path, should_cleanup = materialize_local_file(record.file_path, record.file_name, temp_dir=UPLOAD_DIR)
        try:
            extract_res = extract_text_from_file(local_path, record.mime_type)
        except Exception as exc:
            record.processing_status = "failed"
            record.review_status = "needs_attention"
            record.error_message = f"Text extraction error: {exc}"
            record.status_message = "Failed to read document file. Please retry or upload a clearer file."
            db.commit()
            return
        finally:
            if should_cleanup:
                delete_stored_file(local_path)

        raw_text = (extract_res.get("text") or "").strip()
        conf = float(extract_res.get("confidence", 0.0) or 0.0)
        engine_name = str(extract_res.get("engine") or "none")
        pages = extract_res.get("pages") or []
        page_images = extract_res.get("page_images") or []

        record.ocr_confidence = conf
        record.ocr_engine = engine_name

        # Blank, corrupted, or unreadable file: NEVER store fake text, summaries, embeddings, or measurements
        if extract_res.get("needs_review") or not raw_text:
            reason = extract_res.get("failure_reason") or "No readable text found in document."
            record.raw_text = ""
            record.processing_status = "needs_review"
            record.review_status = "needs_attention"
            record.error_message = reason
            record.status_message = reason
            db.query(ExtractedEntity).filter(ExtractedEntity.record_id == record.id).delete()
            db.query(MedicalMeasurement).filter(MedicalMeasurement.record_id == record.id).delete()
            db.query(DocumentEmbedding).filter(DocumentEmbedding.record_id == record.id).delete()
            db.query(AISummary).filter(AISummary.record_id == record.id).delete()
            vector_store.delete_record(record.id)
            db.commit()
            if record.patient:
                create_notification(
                    db,
                    user_id=record.patient.user_id,
                    actor_user_id=record.uploaded_by_user_id,
                    notification_type="record_needs_review",
                    title="Document Needs Review",
                    message=f"'{record.title}' could not be read clearly ({reason}). Please verify or re-upload.",
                    related_record_id=record.id,
                )
            return

        record.raw_text = raw_text
        record.status_message = "Extracting clinical measurements & verifying against source text..."
        db.commit()

        # Stage 2: Structured LLM extraction (+ regex fallback) & grounding verification
        patient_name = record.patient.user.full_name if record.patient and record.patient.user else ""
        try:
            structured_res = extract_structured_and_entities(
                raw_text=raw_text,
                page_images=page_images,
                pages=pages,
                account_patient_name=patient_name,
            )
        except Exception as exc:
            record.processing_status = "failed"
            record.review_status = "needs_attention"
            record.error_message = f"Structured extraction failed: {exc}"
            record.status_message = "Document text was read, but structured extraction failed. Please retry."
            db.commit()
            return

        entities = structured_res["entities"]
        record.patient_name_warning = structured_res.get("patient_name_warning", "") or ""
        if not record.hospital_or_lab and structured_res.get("facility"):
            record.hospital_or_lab = str(structured_res["facility"]).strip()[:255]

        # Clear prior derived rows for idempotent reprocessing
        db.query(ExtractedEntity).filter(ExtractedEntity.record_id == record.id).delete()
        db.query(MedicalMeasurement).filter(MedicalMeasurement.record_id == record.id).delete()
        db.query(Prescription).filter(Prescription.record_id == record.id).delete()
        db.query(DocumentEmbedding).filter(DocumentEmbedding.record_id == record.id).delete()

        for e in entities:
            db.add(
                ExtractedEntity(
                    record_id=record.id,
                    entity_type=e["entity_type"],
                    entity_name=e["entity_name"],
                    entity_value=e["entity_value"],
                    unit=e.get("unit", ""),
                    reference_range=e.get("reference_range", ""),
                    page_number=int(e.get("page_number", 1) or 1),
                    confidence=float(e.get("confidence", 0.7)),
                    verified_by_user=False,
                )
            )

        # Stage 3: Auto-save extracted numeric measurements & prescriptions with real report date
        report_date = structured_res.get("report_date")
        if report_date and len(str(report_date)) >= 8:
            # Keep record_date accurate if user kept today's default or document has explicit ISO date
            if not record.record_date:
                record.record_date = str(report_date)[:32]
        effective_meas_date = (
            str(report_date)[:10]
            if report_date and len(str(report_date)) >= 10 and str(report_date)[4] == "-"
            else record.record_date
        )

        meas_payloads = extract_measurements_from_entities(entities, effective_meas_date)
        for m in meas_payloads:
            db.add(
                MedicalMeasurement(
                    patient_id=record.patient_id,
                    record_id=record.id,
                    measurement_type=m["measurement_type"],
                    systolic=m["systolic"],
                    diastolic=m["diastolic"],
                    value=m["value"],
                    unit=m["unit"],
                    source="ocr_extracted",
                    recorded_at=m["recorded_at"],
                    notes=f"Extracted from '{record.title}' ({m['notes']})",
                    is_sample_demo=False,
                )
            )

        rx_payloads = extract_prescriptions_from_entities(
            entities,
            effective_meas_date,
            facility=record.hospital_or_lab or "",
            doctor_name=structured_res.get("doctor_name") or "",
        )
        for rx in rx_payloads:
            db.add(
                Prescription(
                    patient_id=record.patient_id,
                    record_id=record.id,
                    medication_name=rx["medication_name"],
                    dosage=rx["dosage"],
                    frequency=rx["frequency"],
                    duration=rx["duration"],
                    prescribed_date=rx["prescribed_date"],
                    prescribing_doctor=rx["prescribing_doctor"],
                    hospital_name=rx["hospital_name"],
                    instructions=rx["instructions"],
                    status="active",
                    is_sample_demo=False,
                )
            )

        # Stage 4: Plain-language grounded summary & vector index embeddings
        record.status_message = "Generating summary & indexing for AI assistant..."
        db.commit()

        try:
            summary = generate_ai_summary(
                title=record.title,
                category=record.category,
                record_date=record.record_date,
                hospital_or_lab=record.hospital_or_lab,
                raw_text=raw_text,
                entities=entities,
            )
            if record.ai_summary:
                s = record.ai_summary
                s.overview = summary["overview"]
                s.key_findings_json = json.dumps(summary["key_findings"])
                s.recorded_measurements_json = json.dumps(summary["recorded_measurements"])
                s.historical_context = summary["historical_context"]
                s.professional_review_notes = summary["professional_review_notes"]
                s.patient_friendly_explanation = summary["patient_friendly_explanation"]
                s.model_used = summary["model_used"]
                s.is_demo_mode = False
                s.disclaimer = summary["disclaimer"]
            else:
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
                        is_demo_mode=False,
                        disclaimer=summary["disclaimer"],
                    )
                )
        except Exception as exc:
            record.error_message = f"Summary generation warning: {exc}"

        try:
            chunks = chunk_pages_and_text(
                pages if pages else None,
                f"{record.title}\nDate: {record.record_date}\nFacility: {record.hospital_or_lab}\n\n{raw_text}",
            )
            if chunks:
                vectors, emb_model = compute_embeddings_batch([c["chunk_text"] for c in chunks])
                for ch, vec in zip(chunks, vectors):
                    db.add(
                        DocumentEmbedding(
                            record_id=record.id,
                            patient_id=record.patient_id,
                            chunk_index=ch["chunk_index"],
                            page_number=ch["page_number"],
                            chunk_text=ch["chunk_text"],
                            embedding_json=json.dumps(vec),
                            token_count=len(ch["chunk_text"].split()),
                        )
                    )
                vector_store.upsert_record_chunks(
                    patient_id=record.patient_id,
                    record_id=record.id,
                    title=record.title,
                    category=record.category,
                    record_date=record.record_date,
                    hospital_or_lab=record.hospital_or_lab,
                    chunks=chunks,
                    vectors=vectors,
                    embedding_model=emb_model,
                )
        except Exception as exc:
            record.error_message = f"{record.error_message} Vector indexing warning: {exc}".strip()

        record.processing_status = "completed"
        record.review_status = "needs_attention" if record.patient_name_warning else "pending_review"
        record.status_message = (
            f"Completed via {structured_res['model_used']} ({len(entities)} extracted field(s), "
            f"{len(meas_payloads)} chart measurement(s))."
        )
        db.commit()

        if record.patient:
            create_notification(
                db,
                user_id=record.patient.user_id,
                actor_user_id=record.uploaded_by_user_id,
                notification_type="processing_completed",
                title="Record Processed & Ready to Review",
                message=f"'{record.title}' finished extraction with {len(entities)} extracted field(s). Please verify values.",
                related_record_id=record.id,
            )
            _notify_shared_doctors(db, record.patient, record.uploaded_by_user_id, record)
    except Exception as exc:
        try:
            rec = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
            if rec:
                rec.processing_status = "failed"
                rec.review_status = "needs_attention"
                rec.error_message = f"Unexpected processing error: {exc}"
                rec.status_message = "Document processing failed unexpectedly. Please retry."
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_medical_records(
    request: Request,
    background_tasks: BackgroundTasks,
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
    duplicate_warnings = []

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

        file_hash = hashlib.sha256(content).hexdigest()
        existing_dup = (
            db.query(MedicalRecord)
            .filter(MedicalRecord.patient_id == patient.id, MedicalRecord.file_hash == file_hash)
            .first()
        )
        dup_msg = None
        if existing_dup:
            dup_msg = (
                f"Duplicate file detected: '{orig_name}' matches existing record "
                f"'{existing_dup.title}' uploaded on {existing_dup.record_date}."
            )
            duplicate_warnings.append(dup_msg)

        safe_filename = f"{uuid.uuid4().hex}_{Path(orig_name).name.replace(' ', '_')}"
        stored_location = save_uploaded_bytes(
            safe_filename=safe_filename,
            content=content,
            mime_type=up_file.content_type or "application/octet-stream",
            upload_dir=UPLOAD_DIR,
        )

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
            file_path=stored_location,
            file_size=len(content),
            file_hash=file_hash,
            mime_type=up_file.content_type or "application/octet-stream",
            processing_status="queued",
            review_status="pending_review",
            status_message="Queued for document reading & extraction...",
            error_message="",
            is_sample_demo=False,
        )
        db.add(record)
        db.flush()
        db.commit()
        db.refresh(record)

        background_tasks.add_task(process_record_pipeline, record.id, run_ai)
        created_records.append(serialize_record(record, include_details=True))

        log_audit(
            db,
            user=current_user,
            action="RECORD_UPLOADED",
            resource_type="medical_record",
            resource_id=str(record.id),
            patient_id=patient.id,
            details=f"Queued '{record.title}' ({record.category})",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )

    return {
        "message": f"Uploaded {len(created_records)} medical record(s). Processing started in background.",
        "records": created_records,
        "record": created_records[0] if created_records else None,
        "duplicate_warnings": duplicate_warnings,
    }


@router.get("/{record_id}/status")
def get_record_status(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)
    return {
        "record_id": record.id,
        "processing_status": record.processing_status,
        "review_status": record.review_status,
        "status_message": record.status_message or "",
        "error_message": record.error_message or "",
        "patient_name_warning": record.patient_name_warning or "",
        "ocr_confidence": record.ocr_confidence,
        "ocr_engine": record.ocr_engine,
        "entity_count": len(record.extracted_entities),
        "has_summary": record.ai_summary is not None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
    }


@router.post("/{record_id}/reprocess")
def reprocess_record(
    record_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)
    record.processing_status = "queued"
    record.status_message = "Re-queued for document reading & extraction..."
    record.error_message = ""
    db.commit()

    background_tasks.add_task(process_record_pipeline, record.id, True)
    log_audit(
        db,
        user=current_user,
        action="RECORD_REPROCESS_QUEUED",
        resource_type="medical_record",
        resource_id=str(record.id),
        patient_id=record.patient_id,
        details=f"Queued '{record.title}' for reprocessing",
    )
    return {
        "record_id": record.id,
        "processing_status": "queued",
        "message": "Record queued for reprocessing.",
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


@router.get("/{record_id}/file-url")
def get_signed_record_file_url(
    record_id: int,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)
    signed = create_signed_file_params(record.id, current_user.id)
    dl_suffix = "&download=true" if download else ""
    url = f"/api/records/{record.id}/file?uid={signed['uid']}&exp={signed['exp']}&sig={signed['sig']}{dl_suffix}"
    return {"url": url, "expires_at": signed["exp"]}


@router.get("/{record_id}/file")
def download_or_preview_record_file(
    record_id: int,
    download: bool = Query(default=False),
    uid: Optional[int] = Query(default=None),
    exp: Optional[int] = Query(default=None),
    sig: Optional[str] = Query(default=None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    # Auth via Bearer header OR short-lived HMAC signed URL (never raw JWT in query string)
    if credentials and credentials.credentials:
        auth_user = get_current_user(credentials=credentials, db=db)
    elif uid is not None and exp is not None and sig:
        if not verify_signed_file_params(record_id, uid, exp, sig):
            raise HTTPException(status_code=401, detail="Invalid or expired signed file URL.")
        auth_user = db.query(User).filter(User.id == uid, User.is_active == True).first()
        if not auth_user:
            raise HTTPException(status_code=401, detail="Signer account not found or inactive.")
    else:
        raise HTTPException(status_code=401, detail="Authentication or valid signed file URL required.")

    verify_patient_access(db, auth_user, record.patient_id)
    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{record.file_name}"'
    else:
        headers["Content-Disposition"] = f'inline; filename="{record.file_name}"'

    media_type = _resolve_media_type(record)

    if record.file_path.startswith("http://") or record.file_path.startswith("https://"):
        try:
            blob_bytes = read_stored_bytes(record.file_path)
        except Exception:
            raise HTTPException(status_code=404, detail="Stored blob file could not be retrieved.")
        return Response(
            content=blob_bytes,
            media_type=media_type,
            headers=headers,
        )

    file_path = Path(record.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on disk.")

    return FileResponse(
        path=str(file_path),
        media_type=media_type,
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

    if current_user.role == "doctor" and record.uploaded_by_user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Doctors can only delete records they uploaded; patients retain ownership of self-uploaded records.",
        )

    stored_path = record.file_path
    title = record.title
    patient_id = record.patient_id

    # Clean vector index & SQLite children (cascade cleans entities, summaries, embeddings, measurements, prescriptions)
    get_vector_store().delete_record(record.id)
    db.delete(record)
    db.commit()

    delete_stored_file(stored_path)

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

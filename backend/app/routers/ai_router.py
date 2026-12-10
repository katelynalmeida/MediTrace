import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai_pipeline import (
    chunk_pages_and_text,
    compute_embedding,
    compute_embeddings_batch,
    extract_measurements_from_entities,
    extract_structured_and_entities,
    extract_text_from_file,
    generate_ai_summary,
    generate_rag_answer,
    get_vector_store,
)
from app.auth import get_current_user, log_audit, verify_patient_access
from app.database import get_db
from app.models import (
    AISummary,
    ClinicalNote,
    DocumentEmbedding,
    ExtractedEntity,
    MedicalMeasurement,
    MedicalRecord,
    Prescription,
    RecordPermission,
    User,
)
from app.schemas import (
    AIChatRequest,
    AIExtractRequest,
    AISummarizeRequest,
    VerifyExtractedRequest,
)
from app.serializers import (
    create_notification,
    serialize_entity,
    serialize_record,
    serialize_summary,
)

router = APIRouter(prefix="/api/ai", tags=["AI Processing & RAG"])


def _reindex_record_embeddings(db: Session, record: MedicalRecord, text: str, pages=None):
    db.query(DocumentEmbedding).filter(DocumentEmbedding.record_id == record.id).delete()
    chunks = chunk_pages_and_text(
        pages,
        f"{record.title}\nDate: {record.record_date}\nFacility: {record.hospital_or_lab}\n\n{text}",
    )
    vector_store = get_vector_store()
    if not chunks:
        vector_store.delete_record(record.id)
        return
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


@router.post("/extract")
def run_extraction(
    payload: AIExtractRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == payload.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    pages = None
    page_images = None
    if payload.override_text is not None:
        raw_text = payload.override_text.strip()
        conf = 1.0
        engine = "manual-corrected"
        needs_review = len(raw_text) < 5
        failure_reason = "Corrected text is empty." if needs_review else ""
    else:
        ext_res = extract_text_from_file(record.file_path, record.mime_type)
        raw_text = ext_res["text"]
        conf = ext_res["confidence"]
        engine = ext_res["engine"]
        pages = ext_res.get("pages")
        page_images = ext_res.get("page_images")
        needs_review = ext_res.get("needs_review", False)
        failure_reason = ext_res.get("failure_reason", "")

    record.ocr_confidence = conf
    record.ocr_engine = engine

    if needs_review or not raw_text:
        record.raw_text = ""
        record.processing_status = "needs_review"
        record.review_status = "needs_attention"
        record.error_message = failure_reason or "Document could not be read reliably."
        record.status_message = record.error_message
        db.commit()
        db.refresh(record)
        return {
            "record_id": record.id,
            "processing_status": record.processing_status,
            "raw_text": "",
            "ocr_confidence": record.ocr_confidence,
            "ocr_engine": record.ocr_engine,
            "entities": [],
            "error_message": record.error_message,
        }

    record.raw_text = raw_text
    record.processing_status = "completed"
    record.error_message = ""
    patient_name = record.patient.user.full_name if record.patient and record.patient.user else ""
    structured = extract_structured_and_entities(
        raw_text=raw_text,
        page_images=page_images,
        pages=pages,
        account_patient_name=patient_name,
    )
    record.patient_name_warning = structured.get("patient_name_warning", "")

    db.query(ExtractedEntity).filter(ExtractedEntity.record_id == record.id).delete()
    for e in structured["entities"]:
        db.add(
            ExtractedEntity(
                record_id=record.id,
                entity_type=e["entity_type"],
                entity_name=e["entity_name"],
                entity_value=e["entity_value"],
                unit=e.get("unit", ""),
                reference_range=e.get("reference_range", ""),
                page_number=int(e.get("page_number", 1) or 1),
                confidence=e["confidence"],
                verified_by_user=False,
            )
        )

    _reindex_record_embeddings(db, record, raw_text, pages=pages)
    db.commit()
    db.refresh(record)

    return {
        "record_id": record.id,
        "processing_status": record.processing_status,
        "raw_text": record.raw_text,
        "ocr_confidence": record.ocr_confidence,
        "ocr_engine": record.ocr_engine,
        "entities": [serialize_entity(e) for e in record.extracted_entities],
    }


@router.post("/verify")
def verify_extracted_information(
    payload: VerifyExtractedRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == payload.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    if payload.raw_text is not None:
        record.raw_text = payload.raw_text
        _reindex_record_embeddings(db, record, payload.raw_text)

    kept_entities = []
    if "entities" in payload.model_fields_set or len(payload.entities) > 0 or payload.review_status == "verified":
        db.query(ExtractedEntity).filter(ExtractedEntity.record_id == record.id).delete()
        for item in payload.entities:
            if (item.action or "confirm").lower() == "reject":
                continue
            is_verified = True if item.action in {"confirm", "edit"} else bool(item.verified_by_user)
            ent_obj = ExtractedEntity(
                record_id=record.id,
                entity_type=item.entity_type,
                entity_name=item.entity_name,
                entity_value=item.entity_value,
                unit=item.unit,
                reference_range=item.reference_range,
                page_number=int(item.page_number or 1),
                confidence=1.0 if is_verified else 0.85,
                verified_by_user=is_verified,
            )
            db.add(ent_obj)
            kept_entities.append(
                {
                    "entity_type": item.entity_type,
                    "entity_name": item.entity_name,
                    "entity_value": item.entity_value,
                    "unit": item.unit,
                    "reference_range": item.reference_range,
                }
            )

        # Keep auto-extracted measurements synchronized with verified/edited/rejected entities
        db.query(MedicalMeasurement).filter(
            MedicalMeasurement.record_id == record.id,
            MedicalMeasurement.source == "ocr_extracted",
        ).delete()
        for m in extract_measurements_from_entities(kept_entities, record.record_date):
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
                    notes=f"Verified from '{record.title}' ({m['notes']})",
                    is_sample_demo=False,
                )
            )

    record.review_status = payload.review_status
    record.patient_name_warning = ""
    db.commit()
    db.refresh(record)

    log_audit(
        db,
        user=current_user,
        action="EXTRACTED_DATA_VERIFIED",
        resource_type="medical_record",
        resource_id=str(record.id),
        patient_id=record.patient_id,
        details=f"Verified extracted data ({len(record.extracted_entities)} entities kept)",
    )
    return {"record": serialize_record(record, include_details=True), "message": "Extracted information verified and saved."}


@router.post("/summarize")
def summarize_record(
    payload: AISummarizeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == payload.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    if not (record.raw_text or "").strip() and not record.extracted_entities:
        raise HTTPException(
            status_code=400,
            detail="Cannot summarize an unreadable document with no extracted text. Please reprocess or upload a clearer copy.",
        )

    if record.ai_summary and not payload.regenerate:
        return {"summary": serialize_summary(record.ai_summary)}

    entities = [
        {
            "entity_type": e.entity_type,
            "entity_name": e.entity_name,
            "entity_value": e.entity_value,
            "unit": e.unit,
            "reference_range": e.reference_range,
            "page_number": getattr(e, "page_number", 1) or 1,
        }
        for e in record.extracted_entities
    ]

    other_count = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == record.patient_id, MedicalRecord.id != record.id)
        .count()
    )
    hist_note = f"Patient has {other_count} other medical record(s) on file." if other_count else ""

    summary_data = generate_ai_summary(
        title=record.title,
        category=record.category,
        record_date=record.record_date,
        hospital_or_lab=record.hospital_or_lab,
        raw_text=record.raw_text or "",
        entities=entities,
        patient_history_summary=hist_note,
    )

    if record.ai_summary:
        s = record.ai_summary
        s.overview = summary_data["overview"]
        s.key_findings_json = json.dumps(summary_data["key_findings"])
        s.recorded_measurements_json = json.dumps(summary_data["recorded_measurements"])
        s.historical_context = summary_data["historical_context"]
        s.professional_review_notes = summary_data["professional_review_notes"]
        s.patient_friendly_explanation = summary_data["patient_friendly_explanation"]
        s.model_used = summary_data["model_used"]
        s.is_demo_mode = False
        s.disclaimer = summary_data["disclaimer"]
    else:
        s = AISummary(
            record_id=record.id,
            overview=summary_data["overview"],
            key_findings_json=json.dumps(summary_data["key_findings"]),
            recorded_measurements_json=json.dumps(summary_data["recorded_measurements"]),
            historical_context=summary_data["historical_context"],
            professional_review_notes=summary_data["professional_review_notes"],
            patient_friendly_explanation=summary_data["patient_friendly_explanation"],
            model_used=summary_data["model_used"],
            is_demo_mode=False,
            disclaimer=summary_data["disclaimer"],
        )
        db.add(s)

    db.commit()
    db.refresh(s)

    create_notification(
        db,
        user_id=record.patient.user_id,
        actor_user_id=current_user.id,
        notification_type="ai_summary_ready",
        title="AI Summary Generated",
        message=f"AI-assisted summary is ready for '{record.title}'.",
        related_record_id=record.id,
    )
    return {"summary": serialize_summary(s)}


@router.post("/chat")
def rag_assistant_chat(
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "patient":
        if not current_user.patient_profile:
            raise HTTPException(status_code=400, detail="Patient profile missing.")
        target_patient_id = current_user.patient_profile.id
    else:
        if payload.patient_id is None:
            raise HTTPException(status_code=400, detail="Doctors must select a patient_id to query patient records.")
        target_patient_id = payload.patient_id

    patient = verify_patient_access(db, current_user, target_patient_id)

    # Determine accessible record IDs BEFORE vector search
    accessible_records = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == patient.id, MedicalRecord.processing_status == "completed")
        .all()
    )
    if current_user.role == "doctor" and current_user.doctor_profile:
        perm = (
            db.query(RecordPermission)
            .filter(
                RecordPermission.patient_id == patient.id,
                RecordPermission.doctor_id == current_user.doctor_profile.id,
                RecordPermission.status == "active",
            )
            .first()
        )
        if not perm:
            raise HTTPException(status_code=403, detail="Access denied. Active sharing consent required.")
        if perm.scope and perm.scope not in {"full_history", "all", ""}:
            allowed_cats = {s.strip() for s in perm.scope.split(",") if s.strip()}
            accessible_records = [r for r in accessible_records if r.category in allowed_cats]

    allowed_record_ids = [r.id for r in accessible_records]

    # Real vector search with strict patient_id + allowed_record_ids pre-filtering
    retrieved = []
    if allowed_record_ids:
        query_vec = compute_embedding(payload.question)
        retrieved = get_vector_store().search(
            patient_id=patient.id,
            query_vector=query_vec,
            allowed_record_ids=allowed_record_ids,
            top_k=payload.top_k,
            db=db,
        )

    # Structured clinical context strictly scoped to patient (and permitted records for doctors)
    meas_q = db.query(MedicalMeasurement).filter(MedicalMeasurement.patient_id == patient.id)
    rx_q = db.query(Prescription).filter(Prescription.patient_id == patient.id)
    if current_user.role == "doctor":
        if allowed_record_ids:
            meas_q = meas_q.filter(MedicalMeasurement.record_id.in_(allowed_record_ids))
            rx_q = rx_q.filter(Prescription.record_id.in_(allowed_record_ids))
        else:
            meas_q = meas_q.filter(MedicalMeasurement.id == -1)
            rx_q = rx_q.filter(Prescription.id == -1)

    measurements = meas_q.order_by(MedicalMeasurement.recorded_at.desc()).limit(25).all()
    prescriptions = rx_q.order_by(Prescription.prescribed_date.desc()).limit(20).all()
    notes = (
        db.query(ClinicalNote)
        .filter(ClinicalNote.patient_id == patient.id)
        .order_by(ClinicalNote.created_at.desc())
        .limit(5)
        .all()
    )

    fact_lines = []
    for m in measurements:
        val_txt = (
            f"{int(m.systolic)}/{int(m.diastolic)}"
            if m.systolic is not None and m.diastolic is not None
            else str(m.value)
        )
        fact_lines.append(
            f"Measurement: {m.measurement_type} = {val_txt} {m.unit} on {m.recorded_at}"
            + (f" (Record #{m.record_id})" if m.record_id else "")
        )
    for rx in prescriptions:
        fact_lines.append(
            f"Medication: {rx.medication_name} {rx.dosage} {rx.frequency} (prescribed {rx.prescribed_date}, status: {rx.status})"
        )
    for n in notes:
        fact_lines.append(f"Clinical Note ({n.title}): {n.content[:200]}")

    patient_name = patient.user.full_name if patient.user else patient.patient_code
    response_payload = generate_rag_answer(
        question=payload.question,
        retrieved_chunks=retrieved,
        patient_name=patient_name,
        structured_context="\n".join(fact_lines),
        total_accessible_records=len(allowed_record_ids),
    )

    log_audit(
        db,
        user=current_user,
        action="AI_RAG_QUERY",
        resource_type="patient",
        resource_id=str(patient.id),
        patient_id=patient.id,
        details=f"RAG query ({len(retrieved)} chunks retrieved): {payload.question[:100]}",
    )
    return response_payload


@router.get("/sources/{record_id}")
def get_record_sources(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Medical record not found.")

    verify_patient_access(db, current_user, record.patient_id)

    chunks = (
        db.query(DocumentEmbedding)
        .filter(DocumentEmbedding.record_id == record.id)
        .order_by(DocumentEmbedding.chunk_index.asc())
        .all()
    )
    return {
        "record_id": record.id,
        "title": record.title,
        "record_date": record.record_date,
        "hospital_or_lab": record.hospital_or_lab,
        "ocr_engine": record.ocr_engine,
        "ocr_confidence": record.ocr_confidence,
        "chunk_count": len(chunks),
        "chunks": [
            {
                "chunk_index": c.chunk_index,
                "page_number": getattr(c, "page_number", 1) or 1,
                "token_count": c.token_count,
                "chunk_text": c.chunk_text,
            }
            for c in chunks
        ],
        "ai_summary": serialize_summary(record.ai_summary),
    }

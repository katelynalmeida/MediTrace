import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai_pipeline import (
    chunk_text,
    compute_embedding,
    extract_medical_entities,
    extract_text_from_file,
    generate_ai_summary,
    generate_rag_answer,
    retrieve_relevant_chunks,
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
    serialize_measurement,
    serialize_prescription,
    serialize_record,
    serialize_summary,
)

router = APIRouter(prefix="/api/ai", tags=["AI Processing & RAG"])


def _reindex_record_embeddings(db: Session, record: MedicalRecord, text: str):
    db.query(DocumentEmbedding).filter(DocumentEmbedding.record_id == record.id).delete()
    chunks = chunk_text(
        f"{record.title}\nDate: {record.record_date}\nFacility: {record.hospital_or_lab}\n\n{text}"
    )
    for idx, ch in enumerate(chunks):
        db.add(
            DocumentEmbedding(
                record_id=record.id,
                patient_id=record.patient_id,
                chunk_index=idx,
                chunk_text=ch,
                embedding_json=json.dumps(compute_embedding(ch)),
                token_count=len(ch.split()),
            )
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

    if payload.override_text is not None:
        raw_text = payload.override_text.strip()
        conf = 1.0
        engine = "manual-corrected"
    else:
        raw_text, conf, engine = extract_text_from_file(record.file_path, record.mime_type)

    record.raw_text = raw_text
    record.ocr_confidence = conf
    record.ocr_engine = engine
    record.processing_status = "completed"

    db.query(ExtractedEntity).filter(ExtractedEntity.record_id == record.id).delete()
    entities = extract_medical_entities(raw_text)
    saved_entities = []
    for e in entities:
        obj = ExtractedEntity(
            record_id=record.id,
            entity_type=e["entity_type"],
            entity_name=e["entity_name"],
            entity_value=e["entity_value"],
            unit=e["unit"],
            reference_range=e["reference_range"],
            confidence=e["confidence"],
            verified_by_user=False,
        )
        db.add(obj)
        saved_entities.append(obj)

    _reindex_record_embeddings(db, record, raw_text)
    db.commit()
    db.refresh(record)

    return {
        "record_id": record.id,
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

    if payload.entities:
        db.query(ExtractedEntity).filter(ExtractedEntity.record_id == record.id).delete()
        for item in payload.entities:
            db.add(
                ExtractedEntity(
                    record_id=record.id,
                    entity_type=item.entity_type,
                    entity_name=item.entity_name,
                    entity_value=item.entity_value,
                    unit=item.unit,
                    reference_range=item.reference_range,
                    confidence=1.0 if item.verified_by_user else 0.85,
                    verified_by_user=item.verified_by_user,
                )
            )

    record.review_status = payload.review_status
    db.commit()
    db.refresh(record)

    log_audit(
        db,
        user=current_user,
        action="EXTRACTED_DATA_VERIFIED",
        resource_type="medical_record",
        resource_id=str(record.id),
        patient_id=record.patient_id,
        details=f"Verified extracted text & {len(record.extracted_entities)} entities",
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

    if record.ai_summary and not payload.regenerate:
        return {"summary": serialize_summary(record.ai_summary)}

    entities = [
        {
            "entity_type": e.entity_type,
            "entity_name": e.entity_name,
            "entity_value": e.entity_value,
            "unit": e.unit,
            "reference_range": e.reference_range,
        }
        for e in record.extracted_entities
    ]
    if not entities and record.raw_text:
        entities = extract_medical_entities(record.raw_text)

    # Gather brief historical context from patient's other records
    other_count = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == record.patient_id, MedicalRecord.id != record.id)
        .count()
    )
    hist_note = f"Patient has {other_count} additional medical record(s) in MediTrace for comparison."

    summary_data = generate_ai_summary(
        record_title=record.title,
        category=record.category,
        record_date=record.record_date,
        hospital_or_lab=record.hospital_or_lab,
        raw_text=record.raw_text or "",
        entities=entities,
        patient_history_note=hist_note,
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
        s.is_demo_mode = summary_data["is_demo_mode"]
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
            is_demo_mode=summary_data["is_demo_mode"],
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

    # Fetch vector chunks strictly for this authorized patient
    emb_rows = (
        db.query(DocumentEmbedding, MedicalRecord)
        .join(MedicalRecord, DocumentEmbedding.record_id == MedicalRecord.id)
        .filter(DocumentEmbedding.patient_id == patient.id)
        .all()
    )

    chunk_dicts = []
    for emb, rec in emb_rows:
        try:
            vec = json.loads(emb.embedding_json)
        except Exception:
            vec = []
        chunk_dicts.append(
            {
                "id": emb.id,
                "record_id": rec.id,
                "record_title": rec.title,
                "record_category": rec.category,
                "record_date": rec.record_date,
                "hospital_or_lab": rec.hospital_or_lab,
                "chunk_index": emb.chunk_index,
                "chunk_text": emb.chunk_text,
                "embedding": vec,
            }
        )

    retrieved = retrieve_relevant_chunks(payload.question, chunk_dicts, top_k=payload.top_k)

    measurements = (
        db.query(MedicalMeasurement)
        .filter(MedicalMeasurement.patient_id == patient.id)
        .order_by(MedicalMeasurement.recorded_at.desc())
        .limit(12)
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
        .limit(5)
        .all()
    )

    structured_context = {
        "patient_name": patient.user.full_name if patient.user else "",
        "patient_code": patient.patient_code,
        "measurements": [serialize_measurement(m) for m in measurements],
        "prescriptions": [serialize_prescription(rx) for rx in prescriptions],
        "clinical_notes": [{"title": n.title, "content": n.content} for n in notes],
    }

    response_payload = generate_rag_answer(
        question=payload.question,
        user_role=current_user.role,
        retrieved_chunks=retrieved,
        structured_context=structured_context,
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
                "token_count": c.token_count,
                "chunk_text": c.chunk_text,
            }
            for c in chunks
        ],
        "ai_summary": serialize_summary(record.ai_summary),
    }

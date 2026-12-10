"""CLI script to re-chunk and re-embed all completed medical records into the vector store."""

from app.ai_pipeline import chunk_pages_and_text, compute_embeddings_batch, get_vector_store
from app.database import SessionLocal
from app.models import DocumentEmbedding, MedicalRecord


def reembed_all_records() -> int:
    db = SessionLocal()
    vector_store = get_vector_store()
    updated_records = 0
    try:
        records = db.query(MedicalRecord).filter(MedicalRecord.processing_status == "completed").all()
        for record in records:
            raw_text = (record.raw_text or "").strip()
            if not raw_text:
                vector_store.delete_record(record.id)
                continue

            chunks = chunk_pages_and_text(None, raw_text)
            if not chunks:
                continue

            vectors, emb_model = compute_embeddings_batch([c["chunk_text"] for c in chunks])
            db.query(DocumentEmbedding).filter(DocumentEmbedding.record_id == record.id).delete()
            for ch, vec in zip(chunks, vectors):
                db.add(
                    DocumentEmbedding(
                        record_id=record.id,
                        patient_id=record.patient_id,
                        chunk_index=ch["chunk_index"],
                        page_number=ch["page_number"],
                        chunk_text=ch["chunk_text"],
                        embedding_json=str(vec),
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
            updated_records += 1
        db.commit()
    finally:
        db.close()
    return updated_records


if __name__ == "__main__":
    count = reembed_all_records()
    print(f"Re-embedded {count} completed medical record(s) into the vector index.")

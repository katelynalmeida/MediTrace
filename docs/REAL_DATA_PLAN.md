# MediTrace Real-Data Pipeline Refactoring Plan

**Branch:** `fix/real-data-pipeline`  
**Target Workspace:** `/Users/katelyn/MediTrace`

This plan details every file to be deleted, created, or modified to convert MediTrace from a seeded demonstration app into a real, verifiable multimodal medical record intelligence platform with zero fabricated data.

---

## 1. Files to Delete / Remove from Runtime
- `backend/storage/meditrace.db` — remove pre-seeded SQLite database.
- `backend/storage/uploads/*` (preserving `.gitkeep`) — remove all synthetic demo PNG/CSV uploads.
- `backend/storage/vision_ocr` and `backend/storage/vision_ocr.swift` — remove macOS-only Swift Vision binary/source from the repository and OCR critical path.

---

## 2. Files to Create
- `docs/REAL_DATA_PLAN.md` — this implementation plan (written prior to code changes).
- `backend/app/seed_demo.py` — opt-in CLI script (`python -m app.seed_demo`) containing optional development demo seeding, completely decoupled from app startup and never imported by `app/main.py`.
- `backend/app/reembed.py` — CLI migration tool (`python -m app.reembed`) to re-chunk and re-embed processed records into the real vector index.
- `docs/VERIFICATION_REPORT.md` — end-to-end real-user verification results and pytest outputs.
- `docs/CODE_REVIEW_REPORT.md` — security, correctness, and CodeRabbit review summary.

---

## 3. Files to Modify

### Repository & Environment Configuration
- `.gitignore` — ensure `storage/*.db`, `backend/storage/*.db`, `backend/storage/uploads/*` (except `.gitkeep`), `backend/storage/vectors/*` (except `.gitkeep`), `.venv/`, `__pycache__/`, `node_modules/`, `dist/`, `.pytest_cache/` are ignored.
- `backend/.env.example` — set `ENABLE_DEMO_SEED=false`; document `LLM_PROVIDER` (`anthropic`, `openai`, `gemini`), `LLM_API_KEY`, `LLM_MODEL`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `VECTOR_DB_PATH`, `SIGNED_URL_TTL_SECONDS`.
- `backend/requirements.txt` — add `pymupdf` (cross-platform PDF page rasterization), `sqlite-vec` (local persistent vector index), and `sentence-transformers` (default local `all-MiniLM-L6-v2` embeddings).

### Backend (`backend/app/`)
- `backend/app/config.py` — change `ENABLE_DEMO_SEED` default to `False`; remove `"deterministic"` default in favor of configurable real LLM settings (`LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`) plus `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `VECTOR_DB_PATH`, `SIGNED_URL_TTL_SECONDS`.
- `backend/app/models.py` — add `file_hash`, `status_message`, `error_message`, `patient_name_warning` on `MedicalRecord`; add `page_number` on `ExtractedEntity`; add cascade delete rules across `MedicalRecord` children (`MedicalMeasurement`, `Prescription`, `ClinicalNote`, `ExtractedEntity`, `AISummary`, `DocumentEmbedding`) so deleting a record deletes all derived measurements, timeline entries, and vector chunks cleanly.
- `backend/app/database.py` — add `ensure_schema_columns()` idempotent startup check so existing SQLite tables receive new columns cleanly without runtime errors.
- `backend/app/schemas.py` — add `RecordStatusResponse`, per-entity confirm/edit/reject support in `VerifyExtractedRequest`, and strict Pydantic validation models (`LLMExtractedReport`, `LLMLabResult`, `LLMVital`, `LLMMedication`) for LLM JSON output.
- `backend/app/auth.py` — remove `?token=` query-string JWT support from `get_current_user`; add HMAC-SHA256 short-lived signed file URL generation (`create_signed_file_params`) and verification (`verify_signed_file_params`) with `hmac.compare_digest`.
- `backend/app/serializers.py` — remove `is_sample_demo` and `is_demo_mode` from API payloads; expose `status_message`, `error_message`, `file_hash`, `patient_name_warning`, `page_number`, `source_record_id`, and `verified_by_user`.
- `backend/app/main.py` — remove `seed_database` import and startup call; remove `demo_seed_enabled` from `/api/health`; invoke `ensure_schema_columns()` on startup.
- `backend/app/seed.py` — remove automatic startup seeding role (delegate/replace with opt-in `seed_demo.py`).
- `backend/app/ai_pipeline.py` — rebuild complete real extraction & RAG pipeline:
  1. Extraction fallback chain: native text (`pypdf` / `.txt` / `.csv` / `.json`) -> cross-platform OCR (PyMuPDF rasterization + RapidOCR / Tesseract, zero macOS dependency) -> primary structured LLM extraction (`LLMProviderClient` supporting `anthropic`, `openai`, `gemini`, including vision page inputs, `temperature=0`, strict JSON schema validated by Pydantic with 1 retry) -> regex fallback ONLY when unconfigured/failed (lower confidence).
  2. Strict grounding rule (`"Extract only what is explicitly written in the document. Use null for anything missing. Never infer or add values."`), prompt-injection delimiters treating document text as untrusted data, cross-checking extracted value strings against source text, per-value `(record_id, page_number, confidence, verified_by_user=False)`, and `patient_name_on_report` mismatch warning.
  3. Empty/low-confidence OCR produces `needs_review` / `failed` with zero fabricated text, summary, measurements, or embeddings.
  4. Real embeddings (`LLMProviderClient` or `sentence-transformers/all-MiniLM-L6-v2` locally) stored in `sqlite-vec` vector index (`backend/storage/vectors/vectors.db`), strictly pre-filtered by `patient_id` (and doctor `RecordPermission`) before vector search, combined with structured DB `MedicalMeasurement` + `Prescription` context, returning grounded LLM answers with `(record_id, title, record_date, page_number)` citations or `"I couldn't find this in your uploaded records."`.
- `backend/app/routers/records_router.py` — make `POST /api/records/upload` compute SHA-256 hash (returning duplicate warning if matching record exists for patient), persist file + `queued` record immediately, and run async background extraction (`queued` -> `processing` -> `completed` | `needs_review` | `failed`) with per-stage `try/except`; add `GET /api/records/{id}/status`, `POST /api/records/{id}/reprocess`, `GET /api/records/{id}/file-url`; update `GET /api/records/{id}/file` to require Bearer auth OR valid HMAC `?sig=&exp=&uid=`; auto-create measurements (BP, heart rate, glucose, hemoglobin, cholesterol, thyroid, creatinine, and any numeric lab parameter) with real report dates; cascade cleanup on delete.
- `backend/app/routers/ai_router.py` — update `/api/ai/verify` for per-entity Confirm / Edit / Reject (propagating edits/rejections to linked measurements); enforce strict patient/doctor access checks on chat, summarize, extract, and sources.
- `backend/app/routers/patients_router.py` & `backend/app/routers/clinical_router.py` — remove `is_sample_demo` from timeline/patient responses; support empty states and dynamic extracted measurement types across analytics/overview endpoints.
- `backend/tests/test_meditrace.py` — replace demo-account tests with real-pipeline tests covering empty states, async upload -> status -> extraction (mocked LLM), unreadable file failure handling, cross-patient retrieval isolation, doctor sharing access control, SHA-256 duplicate warning, delete cascade, and removal of `?token=` query auth.

### Frontend (`frontend/src/` — Sections 1 & 4 Only, Preserving UI Styling)
- `frontend/src/api/client.js` — remove `?token=` from `getRecordFileUrl`; add `fetchSignedRecordFileUrl`, `getRecordStatus`, `reprocessRecord`.
- `frontend/src/context/AuthContext.jsx` — add shared `dataVersion` + `invalidateData()` refresh state so uploads/edits/deletes auto-refresh all views.
- `frontend/src/components/Layout.jsx` — remove `"Local Demo Mode"` badge; react to `dataVersion`.
- `frontend/src/pages/LandingPage.jsx` — remove demo login shortcuts, hardcoded `"Arjun Mehta"` preview metrics, and synthetic-data claims.
- `frontend/src/pages/AuthPage.jsx` — remove `DEMO_ACCOUNTS`, `handleDemoFill`, `"Synthetic Demo Accounts"` box, and `"name@meditrace.demo"` placeholder.
- `frontend/src/pages/DashboardPage.jsx` — subscribe to `dataVersion`; render empty states (`"No records yet. Upload your first report"` + upload button), loading skeleton, and error state.
- `frontend/src/pages/RecordsPage.jsx` — immediately display queued upload card, poll `/api/records/{id}/status` every 2s until terminal, toast + `invalidateData()` on finish, surface duplicate / patient-name warnings, show failure/needs-review reason + Retry/Re-upload button, use signed file URLs, plus empty/loading/error states.
- `frontend/src/pages/CameraScannerPage.jsx` — async queued upload + 2s status polling + toast + `invalidateData()`, `"AI-extracted, please verify"` badge, per-entity Confirm / Edit / Reject via `/api/ai/verify`, Retry/Re-upload on failure.
- `frontend/src/components/DocumentViewerModal.jsx` — fetch signed file URL for preview/download; render honest status/error banner + Retry/Reprocess button; per-entity Confirm / Edit / Reject UI with `"AI-extracted, please verify"` badge; call `invalidateData()` after changes.
- `frontend/src/pages/AnalyticsPage.jsx` — remove `"Sample Demo"` / `hasDemoOnly` banner; chart real extracted lab/vital parameters dynamically; add empty/loading/error states and `dataVersion` refetch.
- `frontend/src/pages/TimelinePage.jsx` — remove `"Demo Data"` badge; add empty state + upload CTA, loading/error states, and `dataVersion` refetch.
- `frontend/src/pages/PatientsPage.jsx` — remove `"Synthetic Demo Profile"` badge; add empty/loading/error states and `dataVersion` refetch.
- `frontend/src/pages/AssistantPage.jsx` — show zero-records prompt guidance, render `(record_id, title, record_date, page_number)` citations, subscribe to `dataVersion`, add error states.
- `frontend/src/pages/NotificationsPage.jsx` — subscribe to `dataVersion`, add empty/loading/error states.

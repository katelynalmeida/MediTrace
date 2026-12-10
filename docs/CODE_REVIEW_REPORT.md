# MediTrace Code Review & Security Audit Report

**Branch:** `fix/real-data-pipeline`  
**Date:** 2026-12-10

---

## 1. CodeRabbit Availability Check
- Checked Antigravity CodeRabbit MCP `connection_status` after user sign-in: `authenticated: true` (`organizationName: "katelynalmeida"`, `region: "us"`).
- Checked local environment for CodeRabbit CLI (`which coderabbit`, `/opt/homebrew/bin/coderabbit`, `/usr/local/bin/coderabbit`, `~/.local/bin/coderabbit`): CLI binary is not installed (`NO_CODERABBIT_BIN`), and local reviews via the CodeRabbit plugin require an installed local `coderabbit` CLI (while hosted PR reviews require a pushed GitHub repository; `git remote -v` is empty).
- Completed a comprehensive manual senior-engineer & OWASP security review across `main..fix/real-data-pipeline` below. To also run automated CodeRabbit analysis, install the CodeRabbit CLI locally (`https://docs.coderabbit.ai/cli`) or push `fix/real-data-pipeline` to GitHub and open a pull request.

---

## 2. Findings & Fixes Applied During Review

| Severity | Component | Finding | Resolution |
| --- | --- | --- | --- |
| **Critical** | `backend/app/auth.py` & `frontend/src/api/client.js` | Raw JWT access tokens were passed via `?token=<jwt>` query parameters for document preview/download URLs, exposing bearer credentials in server logs and browser history. | Removed `request.query_params.get("token")` from `get_current_user`. Implemented short-lived HMAC-SHA256 signed file URLs (`GET /api/records/{id}/file-url` + `verify_signed_file_params` with `hmac.compare_digest`). Verified via `test_query_string_jwt_rejected_signed_url_accepted`. |
| **Critical** | `backend/app/ai_pipeline.py` & `backend/app/routers/ai_router.py` | Prompt-injection risk from untrusted OCR/PDF text and potential hallucination of lab/vital values not grounded in the document. | Added strict grounding system prompt, `<UNTRUSTED_DOCUMENT_TEXT>` / `<UNTRUSTED_RECORD_CONTEXT>` boundary guards, Pydantic schema validation with single JSON-fix retry, and source-text cross-checking (`_value_appears_in_source`) that drops ungrounded LLM extractions. |
| **Major** | `backend/app/routers/ai_router.py` & `ai_pipeline.py` | 256-dim `HashingVectorizer` over all DB rows in memory replaced with real vector indexing and pre-filtering. | Replaced with `all-MiniLM-L6-v2` (384-dim `sentence-transformers`) / provider embeddings + `sqlite-vec` persistent index (`VectorIndexStore`), strictly pre-filtered in SQL by `patient_id` and permitted `record_id` BEFORE similarity scoring. |
| **Major** | `backend/app/models.py` & `backend/app/routers/records_router.py` | Deleting a `MedicalRecord` left orphaned `MedicalMeasurement`, `Prescription`, `ClinicalNote`, and vector rows, causing deleted uploads to linger in Analytics & Timeline. | Added SQLAlchemy `cascade="all, delete-orphan"` relationships on `MedicalRecord` children plus `VectorIndexStore.delete_record()` cleanup on record deletion. |
| **Major** | `backend/app/routers/ai_router.py` | Rejecting the last remaining entity in `POST /api/ai/verify` (sending `entities: []` without `review_status="verified"`) skipped clearing the entity and its derived measurement. | Fixed check to `"entities" in payload.model_fields_set` so explicitly sending an empty list deletes the rejected entity and linked OCR measurements cleanly. |
| **Major** | `backend/app/routers/clinical_router.py` | Doctor role query on `/api/audit-logs` previously returned recent logs across all patients when unfiltered. | Scoped doctor `/api/audit-logs` strictly to `user_id == current_user.id` or `patient_id` in actively consented `RecordPermission` IDs. |
| **Minor** | `frontend/src/components/DocumentViewerModal.jsx` | Newly extracted `key_findings` and `recorded_measurements` structured objects needed defensive formatting alongside legacy string entries. | Updated rendering to format both `{label, value, reference_range}` objects and string items safely without runtime render errors. |

---

## 3. Post-Fix Verification Status
- `backend/.venv/bin/pytest -v`: **5 passed in 4.34s** (re-verified after final edit).
- `frontend`: `npm run build` succeeded cleanly (`✓ built in 1.27s`), zero leftover demo/token strings in `frontend/src/`.

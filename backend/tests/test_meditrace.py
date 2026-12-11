import io
import json
import os
import tempfile
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.ai_pipeline as ai_pipeline
import app.database as database_mod
import app.routers.records_router as records_router
from app.auth import create_access_token
from app.config import settings
from app.main import app


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    """Provide a fresh, completely empty SQLite DB, upload dir, and sqlite-vec store per test."""
    db_path = tmp_path / "test_meditrace.db"
    vec_path = tmp_path / "test_vectors.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)

    monkeypatch.setattr(database_mod, "engine", test_engine)
    monkeypatch.setattr(database_mod, "SessionLocal", TestSession)
    monkeypatch.setattr(settings, "VECTOR_DB_PATH", str(vec_path))
    monkeypatch.setattr(records_router, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[database_mod.get_db] = override_get_db
    database_mod.Base.metadata.create_all(bind=test_engine)
    database_mod.ensure_schema_columns(test_engine)

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()


def _register(client: TestClient, email: str, full_name: str, role: str = "patient", password: str = "StrongPass123!"):
    resp = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "role": role,
            "age": 30,
            "gender": "Female",
            "blood_group": "O+",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_blank_png_bytes() -> bytes:
    img = Image.new("RGB", (500, 500), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_empty_state_startup_and_no_demo_seed(isolated_env: TestClient):
    # Health must not advertise demo mode
    h = isolated_env.get("/api/health")
    assert h.status_code == 200
    assert "demo_seed_enabled" not in h.json()

    # Demo accounts must NOT exist in clean DB
    for demo_email in ("dr.sharma@meditrace.demo", "arjun.mehta@meditrace.demo"):
        login_res = isolated_env.post("/api/auth/login", json={"email": demo_email, "password": "Patient@123"})
        assert login_res.status_code == 401

    # New patient starts with completely empty states everywhere
    reg = _register(isolated_env, "alice@example.com", "Alice Walker")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    pid = reg["user"]["patient_profile"]["id"]

    overview = isolated_env.get("/api/dashboard/overview", headers=headers).json()
    assert overview["stats"]["total_records"] == 0
    assert overview["recent_records"] == []
    assert overview["latest_vitals"]["blood_pressure"] is None

    recs = isolated_env.get("/api/records", headers=headers).json()
    assert recs["records"] == []

    tl = isolated_env.get(f"/api/patients/{pid}/timeline", headers=headers).json()
    assert tl["timeline"] == []

    meas = isolated_env.get(f"/api/measurements/{pid}", headers=headers).json()
    assert meas["measurements"] == []

    chat = isolated_env.post("/api/ai/chat", json={"question": "What is my glucose?"}, headers=headers).json()
    assert "any uploaded medical records yet" in chat["answer"].lower()
    assert chat["sources"] == []


def test_upload_status_mocked_llm_verify_and_delete(isolated_env: TestClient, monkeypatch):
    reg = _register(isolated_env, "maya@example.com", "Maya Lin")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    pid = reg["user"]["patient_profile"]["id"]

    pdf_bytes = _make_pdf_bytes(
        "Apex Diagnostics Lab Report\n"
        "Report Date: 2026-03-14\n"
        "Patient Name: Jordan Doe\n"
        "Hemoglobin: 13.8 g/dL (Ref 12.0-16.0)\n"
        "Fasting Glucose: 114 mg/dL (Ref 70-99)\n"
        "Blood Pressure: 124/78 mmHg\n"
    )

    captured_prompts = []

    def fake_call_chat(self, system_prompt, user_prompt, temperature=0.0, json_mode=False, page_images=None):
        captured_prompts.append(user_prompt)
        if json_mode and "Parse the medical document" in user_prompt:
            # First attempt returns invalid JSON -> verifies retry once!
            if len(captured_prompts) == 1:
                return "NOT VALID JSON {{{", "mock:llm", None
            return (
                json.dumps(
                    {
                        "document_type": "lab_report",
                        "report_date": "2026-03-14",
                        "facility": "Apex Diagnostics",
                        "doctor_name": "Dr. Rao",
                        "patient_name_on_report": "Jordan Doe",
                        "lab_results": [
                            {"name": "Hemoglobin", "value": "13.8", "unit": "g/dL", "reference_range": "12.0-16.0", "flag": "Normal", "page": 1},
                            {"name": "Fasting Glucose", "value": "114", "unit": "mg/dL", "reference_range": "70-99", "flag": "High", "page": 1},
                            {"name": "TSH", "value": "99.9", "unit": "mIU/L", "reference_range": "0.4-4.5", "flag": "High", "page": 1},
                        ],
                        "vitals": [
                            {"type": "blood_pressure", "systolic": 124, "diastolic": 78, "unit": "mmHg", "page": 1}
                        ],
                        "medications": [],
                        "diagnoses_mentioned": [],
                        "impressions": "Slightly elevated fasting glucose.",
                        "advice_text": None,
                    }
                ),
                "mock:llm-v1",
                None,
            )
        return json.dumps({"overview": "Hemoglobin 13.8 g/dL, Fasting Glucose 114 mg/dL.", "patient_friendly_explanation": "Values extracted directly from Apex Diagnostics report."}), "mock:llm-v1", None

    monkeypatch.setattr(ai_pipeline.LLMProviderClient, "is_configured", property(lambda self: True))
    monkeypatch.setattr(ai_pipeline.LLMProviderClient, "call_chat", fake_call_chat)

    up_resp = isolated_env.post(
        "/api/records/upload",
        headers=headers,
        data={"title": "March Blood Panel", "category": "lab_report", "record_date": "2026-03-14"},
        files={"files": ("march_lab.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201, up_resp.text
    up_data = up_resp.json()
    rec_id = up_data["record"]["id"]
    assert up_data["record"]["processing_status"] == "queued"
    assert up_data["duplicate_warnings"] == []

    # Verify prompt injection delimiters were included in LLM prompt
    assert "<UNTRUSTED_DOCUMENT_TEXT>" in captured_prompts[0]

    # Status endpoint reflects completed background task
    st = isolated_env.get(f"/api/records/{rec_id}/status", headers=headers)
    assert st.status_code == 200
    assert st.json()["processing_status"] == "completed"
    assert "Jordan Doe" in st.json()["patient_name_warning"]

    detail = isolated_env.get(f"/api/records/{rec_id}", headers=headers).json()["record"]
    entity_names = {e["entity_name"]: e for e in detail["extracted_entities"]}
    assert "Hemoglobin" in entity_names
    assert "Fasting Glucose" in entity_names
    assert "TSH" not in entity_names  # Hallucinated 99.9 not in source text must be dropped!
    assert entity_names["Hemoglobin"]["verified_by_user"] is False
    assert entity_names["Hemoglobin"]["source_record_id"] == rec_id
    assert entity_names["Hemoglobin"]["page_number"] == 1

    # Duplicate SHA-256 warning on re-upload of identical file
    dup_resp = isolated_env.post(
        "/api/records/upload",
        headers=headers,
        data={"title": "March Blood Panel Copy", "category": "lab_report"},
        files={"files": ("march_lab.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_resp.status_code == 201
    assert len(dup_resp.json()["duplicate_warnings"]) == 1

    # Delete duplicate cleanly
    dup_id = dup_resp.json()["record"]["id"]
    isolated_env.delete(f"/api/records/{dup_id}", headers=headers)

    # Check auto-created measurements
    meas = isolated_env.get(f"/api/measurements/{pid}", headers=headers).json()["measurements"]
    m_types = {m["measurement_type"]: m for m in meas}
    assert "hemoglobin" in m_types and m_types["hemoglobin"]["value"] == 13.8
    assert "glucose" in m_types and m_types["glucose"]["value"] == 114.0
    assert "blood_pressure" in m_types and m_types["blood_pressure"]["systolic"] == 124.0

    # Verify / edit / reject entities via /api/ai/verify
    kept = [
        {
            "entity_type": "lab_value",
            "entity_name": "Hemoglobin",
            "entity_value": "13.9",
            "unit": "g/dL",
            "reference_range": "12.0-16.0",
            "page_number": 1,
            "verified_by_user": True,
            "action": "edit",
        },
        {
            "entity_type": "lab_value",
            "entity_name": "Fasting Glucose",
            "entity_value": "114",
            "unit": "mg/dL",
            "reference_range": "70-99",
            "page_number": 1,
            "verified_by_user": False,
            "action": "reject",
        },
    ]
    ver_res = isolated_env.post(
        "/api/ai/verify",
        headers=headers,
        json={"record_id": rec_id, "entities": kept, "review_status": "verified"},
    )
    assert ver_res.status_code == 200
    verified_ents = ver_res.json()["record"]["extracted_entities"]
    assert len(verified_ents) == 1
    assert verified_ents[0]["entity_value"] == "13.9"
    assert verified_ents[0]["verified_by_user"] is True

    # Delete original record -> cascade removes measurements & timeline entries
    del_res = isolated_env.delete(f"/api/records/{rec_id}", headers=headers)
    assert del_res.status_code == 200
    assert isolated_env.get(f"/api/measurements/{pid}", headers=headers).json()["measurements"] == []
    assert isolated_env.get(f"/api/patients/{pid}/timeline", headers=headers).json()["timeline"] == []


def test_blank_image_needs_review_no_fake_data(isolated_env: TestClient):
    reg = _register(isolated_env, "blank@example.com", "Blank Tester")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    pid = reg["user"]["patient_profile"]["id"]

    blank_png = _make_blank_png_bytes()
    up = isolated_env.post(
        "/api/records/upload",
        headers=headers,
        data={"title": "Blank Photo", "category": "lab_report"},
        files={"files": ("blank.png", blank_png, "image/png")},
    )
    assert up.status_code == 201
    rid = up.json()["record"]["id"]

    st = isolated_env.get(f"/api/records/{rid}/status", headers=headers).json()
    assert st["processing_status"] == "needs_review"
    assert st["entity_count"] == 0
    assert st["has_summary"] is False

    det = isolated_env.get(f"/api/records/{rid}", headers=headers).json()["record"]
    assert det["raw_text"] == ""
    assert det["ai_summary"] is None
    assert isolated_env.get(f"/api/measurements/{pid}", headers=headers).json()["measurements"] == []

    # Summarizing an unreadable doc must fail honestly
    sum_res = isolated_env.post("/api/ai/summarize", headers=headers, json={"record_id": rid})
    assert sum_res.status_code == 400

    # Reprocess endpoint re-queues cleanly
    rep = isolated_env.post(f"/api/records/{rid}/reprocess", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["processing_status"] == "queued"


def test_cross_patient_isolation_and_doctor_sharing(isolated_env: TestClient):
    p1 = _register(isolated_env, "p1@example.com", "Patient One")
    p2 = _register(isolated_env, "p2@example.com", "Patient Two")
    doc = _register(isolated_env, "doc@example.com", "Dr. Strange", role="doctor")

    h1 = {"Authorization": f"Bearer {p1['access_token']}"}
    h2 = {"Authorization": f"Bearer {p2['access_token']}"}
    hd = {"Authorization": f"Bearer {doc['access_token']}"}
    p1_id = p1["user"]["patient_profile"]["id"]
    doc_id = doc["user"]["doctor_profile"]["id"]

    p1_pdf = _make_pdf_bytes("City Diagnostics\nFasting Glucose: 142 mg/dL\nMetformin 500 mg daily\n")
    up1 = isolated_env.post(
        "/api/records/upload",
        headers=h1,
        data={"title": "P1 Glucose Panel", "category": "lab_report", "record_date": "2026-04-02"},
        files={"files": ("p1.pdf", p1_pdf, "application/pdf")},
    )
    p1_rec_id = up1.json()["record"]["id"]

    # Patient 2 cannot access Patient 1 record or measurements or leak in RAG chat
    assert isolated_env.get(f"/api/records/{p1_rec_id}", headers=h2).status_code == 403
    assert isolated_env.get(f"/api/measurements/{p1_id}", headers=h2).status_code == 403
    chat_p2 = isolated_env.post("/api/ai/chat", headers=h2, json={"question": "What was Fasting Glucose 142?"}).json()
    assert "142" not in chat_p2["answer"]
    assert chat_p2["sources"] == []

    # Doctor before sharing has zero access
    assert isolated_env.get("/api/patients", headers=hd).json()["patients"] == []
    assert isolated_env.get(f"/api/records/{p1_rec_id}", headers=hd).status_code == 403

    # Patient 1 grants consent to Doctor
    grant = isolated_env.post(
        "/api/sharing/grant",
        headers=h1,
        json={"doctor_id": doc_id, "scope": "full_history"},
    )
    assert grant.status_code == 201

    doc_pats = isolated_env.get("/api/patients", headers=hd).json()["patients"]
    assert len(doc_pats) == 1 and doc_pats[0]["id"] == p1_id
    assert isolated_env.get(f"/api/records/{p1_rec_id}", headers=hd).status_code == 200

    doc_chat = isolated_env.post(
        "/api/ai/chat",
        headers=hd,
        json={"question": "What is the patient's Fasting Glucose?", "patient_id": p1_id},
    ).json()
    assert "142" in doc_chat["answer"]
    assert len(doc_chat["sources"]) >= 1
    assert doc_chat["sources"][0]["record_id"] == p1_rec_id

    # Revoke access -> blocked again
    perm_id = grant.json()["permission"]["id"]
    assert isolated_env.delete(f"/api/sharing/revoke/{perm_id}", headers=h1).status_code == 200
    assert isolated_env.get(f"/api/records/{p1_rec_id}", headers=hd).status_code == 403


def test_query_string_jwt_rejected_signed_url_accepted(isolated_env: TestClient):
    p1 = _register(isolated_env, "sec@example.com", "Security User")
    token = p1["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    pdf_bytes = _make_pdf_bytes("Confidential Medical Report\nHemoglobin: 14.2 g/dL\n")
    up = isolated_env.post(
        "/api/records/upload",
        headers=headers,
        data={"title": "Security Report", "category": "lab_report"},
        files={"files": ("sec.pdf", pdf_bytes, "application/pdf")},
    )
    rec_id = up.json()["record"]["id"]

    # Query-string ?token=<jwt> MUST be rejected with 401
    q_resp = isolated_env.get(f"/api/records/{rec_id}/file?token={token}")
    assert q_resp.status_code == 401

    # Mint short-lived HMAC signed URL using Bearer header
    url_res = isolated_env.get(f"/api/records/{rec_id}/file-url", headers=headers)
    assert url_res.status_code == 200
    signed_url = url_res.json()["url"]
    assert "sig=" in signed_url and "exp=" in signed_url

    # Valid signed URL works without Bearer header
    ok_resp = isolated_env.get(signed_url)
    assert ok_resp.status_code == 200
    assert ok_resp.content.startswith(b"%PDF")
    assert ok_resp.headers["content-type"].startswith("application/pdf")

    # Tampered signature fails with 401
    bad_url = signed_url[:-4] + "0000"
    assert isolated_env.get(bad_url).status_code == 401


def test_pdf_uploaded_as_octet_stream_serves_inline_pdf(isolated_env: TestClient):
    p1 = _register(isolated_env, "mime@example.com", "Mime User")
    headers = {"Authorization": f"Bearer {p1['access_token']}"}
    pdf_bytes = _make_pdf_bytes("Lab Report - N1217435\nPlatelet Count: 1.75 Lakhs/cumm\n")
    up = isolated_env.post(
        "/api/records/upload",
        headers=headers,
        data={"title": "Lab Report - N1217435", "category": "lab_report"},
        files={"files": ("report.pdf", pdf_bytes, "application/octet-stream")},
    )
    assert up.status_code == 201
    rec_id = up.json()["record"]["id"]
    signed_url = isolated_env.get(f"/api/records/{rec_id}/file-url", headers=headers).json()["url"]
    resp = isolated_env.get(signed_url)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/pdf")
    assert "inline" in resp.headers.get("content-disposition", "")

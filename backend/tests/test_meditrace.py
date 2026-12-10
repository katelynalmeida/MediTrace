import io
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app


def _make_test_prescription_png() -> bytes:
    img = Image.new("RGB", (800, 400), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((30, 30), "MEDITRACE TEST CLINIC", fill=(0, 0, 0))
    draw.text((30, 80), "Patient: Arjun Mehta", fill=(0, 0, 0))
    draw.text((30, 120), "Blood Pressure: 130/82 mmHg", fill=(0, 0, 0))
    draw.text((30, 160), "Heart Rate: 75 bpm", fill=(0, 0, 0))
    draw.text((30, 200), "Rx: Metformin 500mg twice daily", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_full_meditrace_clinical_and_patient_workflow():
    with TestClient(app) as client:
        # 1. Health check
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        # 2. Doctor login (Dr. Ananya Sharma)
        doc_login = client.post(
            "/api/auth/login",
            json={"email": "dr.sharma@meditrace.demo", "password": "Doctor@123"},
        )
        assert doc_login.status_code == 200
        doc_token = doc_login.json()["access_token"]
        doc_headers = {"Authorization": f"Bearer {doc_token}"}

        # 3. Doctor dashboard & patients
        dash = client.get("/api/dashboard/overview", headers=doc_headers)
        assert dash.status_code == 200
        assert dash.json()["stats"]["total_patients"] >= 3

        patients = client.get("/api/patients?search=Arjun", headers=doc_headers)
        assert patients.status_code == 200
        arjun = patients.json()["patients"][0]
        arjun_id = arjun["id"]

        # 4. Chronological timeline & structured report
        timeline = client.get(f"/api/patients/{arjun_id}/timeline", headers=doc_headers)
        assert timeline.status_code == 200
        assert len(timeline.json()["timeline"]) >= 4

        report = client.get(f"/api/patients/{arjun_id}/report", headers=doc_headers)
        assert report.status_code == 200
        assert "MediTrace Structured Clinical Summary" in report.json()["report"]["report_title"]

        # 5. Upload a text medical document & test OCR/NLP/Summary/RAG
        sample_report_text = (
            b"City Heart Diagnostics\nDate: 2026-12-01\n"
            b"Blood Pressure: 124/78 mmHg\nHeart Rate: 72 bpm\n"
            b"Fasting Blood Glucose: 118 mg/dL\n"
            b"Medication: Telmisartan 40mg once daily\n"
            b"Finding: Improved glycemic and blood pressure response.\n"
        )
        upload = client.post(
            "/api/records/upload",
            headers=doc_headers,
            data={
                "patient_id": str(arjun_id),
                "title": "December Follow-Up Panel",
                "category": "lab_report",
                "record_date": "2026-12-01",
                "hospital_or_lab": "City Heart Diagnostics",
                "run_ai": "true",
            },
            files=[("files", ("dec_panel.txt", sample_report_text, "text/plain"))],
        )
        assert upload.status_code == 201
        rec = upload.json()["record"]
        rec_id = rec["id"]
        assert rec["processing_status"] == "completed"
        assert rec["has_summary"] is True
        assert any(e["entity_name"] == "Telmisartan" for e in rec["extracted_entities"])

        # 6. Verify extracted text & entities
        verify = client.post(
            "/api/ai/verify",
            headers=doc_headers,
            json={
                "record_id": rec_id,
                "raw_text": rec["raw_text"],
                "entities": rec["extracted_entities"],
                "review_status": "verified",
            },
        )
        assert verify.status_code == 200
        assert verify.json()["record"]["review_status"] == "verified"

        # 7. Upload PNG scan & check image preview endpoint
        png_bytes = _make_test_prescription_png()
        img_up = client.post(
            "/api/records/upload",
            headers=doc_headers,
            data={
                "patient_id": str(arjun_id),
                "title": "Camera Scan Rx",
                "category": "prescription",
                "record_date": "2026-12-02",
                "run_ai": "true",
            },
            files=[("files", ("scan_rx.png", png_bytes, "image/png"))],
        )
        assert img_up.status_code == 201
        img_id = img_up.json()["record"]["id"]
        preview = client.get(f"/api/records/{img_id}/file", headers=doc_headers)
        assert preview.status_code == 200

        # 8. RAG Chat + Sources
        chat = client.post(
            "/api/ai/chat",
            headers=doc_headers,
            json={"patient_id": arjun_id, "question": "What does Telmisartan and his latest glucose show?"},
        )
        assert chat.status_code == 200
        assert len(chat.json()["sources"]) >= 1

        sources = client.get(f"/api/ai/sources/{rec_id}", headers=doc_headers)
        assert sources.status_code == 200
        assert sources.json()["chunk_count"] >= 1

        # 9. Test RBAC isolation: Dr. Patel does NOT have Arjun's consent yet
        patel_login = client.post(
            "/api/auth/login",
            json={"email": "dr.patel@meditrace.demo", "password": "Doctor@123"},
        )
        patel_headers = {"Authorization": f"Bearer {patel_login.json()['access_token']}"}
        blocked = client.get(f"/api/patients/{arjun_id}", headers=patel_headers)
        assert blocked.status_code == 403

        # 10. Patient logs in, views simplified summary, grants & revokes consent to Dr. Patel
        pat_login = client.post(
            "/api/auth/login",
            json={"email": "arjun.mehta@meditrace.demo", "password": "Patient@123"},
        )
        assert pat_login.status_code == 200
        pat_headers = {"Authorization": f"Bearer {pat_login.json()['access_token']}"}

        grant = client.post(
            "/api/sharing/grant",
            headers=pat_headers,
            json={"doctor_code": "MT-DR-102", "scope": "full_history", "notes": "Endocrinology consult"},
        )
        assert grant.status_code == 201
        perm_id = grant.json()["permission"]["id"]

        allowed_now = client.get(f"/api/patients/{arjun_id}", headers=patel_headers)
        assert allowed_now.status_code == 200

        revoke = client.delete(f"/api/sharing/revoke/{perm_id}", headers=pat_headers)
        assert revoke.status_code == 200

        blocked_again = client.get(f"/api/patients/{arjun_id}", headers=patel_headers)
        assert blocked_again.status_code == 403

        # Cleanup created test records so demo DB remains tidy
        client.delete(f"/api/records/{rec_id}", headers=doc_headers)
        client.delete(f"/api/records/{img_id}", headers=doc_headers)

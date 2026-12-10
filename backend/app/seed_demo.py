import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import Session

from app.ai_pipeline import (
    chunk_text,
    compute_embedding,
    extract_medical_entities,
    generate_ai_summary,
)
from app.auth import hash_password
from app.config import UPLOAD_DIR
from app.models import (
    AISummary,
    Appointment,
    AuditLog,
    ClinicalNote,
    Doctor,
    DocumentEmbedding,
    ExtractedEntity,
    MedicalMeasurement,
    MedicalRecord,
    Notification,
    Patient,
    Prescription,
    RecordPermission,
    User,
)


def _create_document_image(filename: str, title: str, header_sub: str, lines: list[str], accent=(13, 148, 136)) -> Path:
    """Create a crisp synthetic medical document PNG on disk for viewing and OCR."""
    path = UPLOAD_DIR / filename
    width, height = 960, 1180
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 28)
        font_sub = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 18)
        font_body = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 19)
        font_small = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 14)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = font_title
        font_body = font_title
        font_small = font_title

    # Header bar
    draw.rectangle([(0, 0), (width, 110)], fill=(15, 23, 42))
    draw.rectangle([(0, 110), (width, 118)], fill=accent)
    draw.text((40, 24), title, fill=(255, 255, 255), font=font_title)
    draw.text((40, 64), header_sub, fill=(203, 213, 225), font=font_sub)

    # Document border
    draw.rectangle([(28, 140), (width - 28, height - 60)], outline=(203, 213, 225), width=2)

    y = 170
    for line in lines:
        if line.startswith("---"):
            draw.line([(48, y + 8), (width - 48, y + 8)], fill=(226, 232, 240), width=2)
            y += 26
            continue
        is_heading = line.isupper() and len(line) < 48
        color = (15, 23, 42) if is_heading else (51, 65, 85)
        draw.text((48, y), line, fill=color, font=font_sub if is_heading else font_body)
        y += 34

    draw.text(
        (48, height - 42),
        "SYNTHETIC DEMONSTRATION RECORD — MEDITRACE ACADEMIC SHOWCASE (NON-CLINICAL)",
        fill=(100, 116, 139),
        font=font_small,
    )
    img.save(path, format="PNG")
    return path


def _create_ecg_image(filename: str, patient_name: str, date_str: str) -> Path:
    """Create a synthetic ECG grid & waveform image for multimodal imaging demonstration."""
    path = UPLOAD_DIR / filename
    width, height = 1080, 680
    img = Image.new("RGB", (width, height), (255, 250, 250))
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
        font_body = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
    except Exception:
        font_title = ImageFont.load_default()
        font_body = font_title

    # ECG Grid
    for x in range(0, width, 20):
        color = (254, 202, 202) if x % 100 == 0 else (254, 226, 226)
        draw.line([(x, 90), (x, height - 90)], fill=color, width=1)
    for y in range(90, height - 90, 20):
        color = (254, 202, 202) if (y - 90) % 100 == 0 else (254, 226, 226)
        draw.line([(0, y), (width, y)], fill=color, width=1)

    draw.rectangle([(0, 0), (width, 88)], fill=(15, 23, 42))
    draw.text((28, 18), f"12-Lead ECG Tracing (Lead II Strip) — {patient_name}", fill=(255, 255, 255), font=font_title)
    draw.text((28, 52), f"Date: {date_str} | Speed: 25 mm/s | Gain: 10 mm/mV | Heart Rate: 76 bpm", fill=(148, 163, 184), font=font_body)

    # Synthetic P-QRS-T waveform
    for row_idx, base_y in enumerate([210, 360, 500]):
        pts = []
        for x in range(30, width - 30, 2):
            phase = ((x + row_idx * 45) % 140) / 140.0
            dy = 0.0
            if 0.12 <= phase < 0.22:
                dy = -12 * math.sin((phase - 0.12) / 0.10 * math.pi)
            elif 0.28 <= phase < 0.32:
                dy = 10 * ((phase - 0.28) / 0.04)
            elif 0.32 <= phase < 0.36:
                dy = -72 * math.sin((phase - 0.32) / 0.04 * math.pi)
            elif 0.36 <= phase < 0.40:
                dy = 22 * math.sin((phase - 0.36) / 0.04 * math.pi)
            elif 0.50 <= phase < 0.68:
                dy = -18 * math.sin((phase - 0.50) / 0.18 * math.pi)
            pts.append((x, base_y + dy))
        draw.line(pts, fill=(15, 23, 42), width=3)

    draw.rectangle([(0, height - 88), (width, height)], fill=(248, 250, 252))
    draw.text(
        (28, height - 68),
        "Impression: Normal Sinus Rhythm, Heart Rate 76 bpm. No acute ST-segment deviation noted (Synthetic Demo Trace).",
        fill=(30, 41, 59),
        font=font_body,
    )
    draw.text(
        (28, height - 38),
        "SYNTHETIC DEMONSTRATION RECORD — FOR CLINICAL WORKFLOW VISUALIZATION ONLY",
        fill=(100, 116, 139),
        font=font_body,
    )
    img.save(path, format="PNG")
    return path


def _create_xray_placeholder(filename: str, patient_name: str, date_str: str) -> Path:
    """Create a synthetic diagnostic radiology reference card image."""
    path = UPLOAD_DIR / filename
    width, height = 840, 840
    img = Image.new("RGB", (width, height), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
        font_body = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
    except Exception:
        font_title = ImageFont.load_default()
        font_body = font_title

    # Stylized synthetic thoracic silhouette for non-diagnostic demonstration
    draw.ellipse([(180, 170), (390, 560)], outline=(148, 163, 184), fill=(30, 41, 59), width=3)
    draw.ellipse([(450, 170), (660, 560)], outline=(148, 163, 184), fill=(30, 41, 59), width=3)
    draw.rectangle([(400, 120), (440, 620)], fill=(71, 85, 105))
    for rib_y in range(210, 500, 55):
        draw.arc([(195, rib_y), (385, rib_y + 70)], start=160, end=360, fill=(100, 116, 139), width=3)
        draw.arc([(455, rib_y), (645, rib_y + 70)], start=180, end=20, fill=(100, 116, 139), width=3)

    draw.text((28, 24), f"Chest Radiograph (PA View) — {patient_name}", fill=(241, 245, 249), font=font_title)
    draw.text((28, 56), f"Study Date: {date_str} | Modality: CR / Digital X-Ray | R / L Markers", fill=(148, 163, 184), font=font_body)
    draw.text((28, 760), "Radiologist Note: Lung fields appear clear. Cardiomediastinal silhouette within normal limits.", fill=(226, 232, 240), font=font_body)
    draw.text((28, 792), "SYNTHETIC PLACEHOLDER IMAGE — NO AUTOMATED DIAGNOSTIC MODEL APPLIED", fill=(20, 184, 166), font=font_body)
    img.save(path, format="PNG")
    return path


def _index_record(db: Session, record: MedicalRecord, raw_text: str, patient_context: str = ""):
    record.raw_text = raw_text
    record.processing_status = "completed"
    db.flush()

    entities_data = extract_medical_entities(raw_text)
    for e in entities_data:
        db.add(
            ExtractedEntity(
                record_id=record.id,
                entity_type=e["entity_type"],
                entity_name=e["entity_name"],
                entity_value=e["entity_value"],
                unit=e["unit"],
                reference_range=e["reference_range"],
                confidence=e["confidence"],
                verified_by_user=True,
            )
        )

    summary_data = generate_ai_summary(
        record_title=record.title,
        category=record.category,
        record_date=record.record_date,
        hospital_or_lab=record.hospital_or_lab,
        raw_text=raw_text,
        entities=entities_data,
        patient_history_note=patient_context,
    )
    db.add(
        AISummary(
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
    )

    chunks = chunk_text(f"{record.title}\nDate: {record.record_date}\nFacility: {record.hospital_or_lab}\n\n{raw_text}")
    for idx, ch in enumerate(chunks):
        emb = compute_embedding(ch)
        db.add(
            DocumentEmbedding(
                record_id=record.id,
                patient_id=record.patient_id,
                chunk_index=idx,
                chunk_text=ch,
                embedding_json=json.dumps(emb),
                token_count=len(ch.split()),
            )
        )


def seed_database(db: Session):
    if db.query(User).count() > 0:
        return

    now = datetime.now(timezone.utc)

    # 1. Doctors
    doc1_user = User(
        email="dr.sharma@meditrace.demo",
        password_hash=hash_password("Doctor@123"),
        full_name="Dr. Ananya Sharma",
        role="doctor",
        phone="+91-98100-44120",
        avatar_color="#0f766e",
    )
    doc2_user = User(
        email="dr.patel@meditrace.demo",
        password_hash=hash_password("Doctor@123"),
        full_name="Dr. Vikram Patel",
        role="doctor",
        phone="+91-98200-55190",
        avatar_color="#1d4ed8",
    )
    db.add_all([doc1_user, doc2_user])
    db.flush()

    doc1 = Doctor(
        user_id=doc1_user.id,
        doctor_code="MT-DR-101",
        specialization="Cardiology & Internal Medicine",
        hospital_name="MediTrace Memorial Hospital",
        department="Cardiology",
        license_number="MCI-IND-44892",
        experience_years=12,
        bio="Senior Consultant Cardiologist focused on preventive cardiology, hypertension, and longitudinal metabolic care.",
        contact_phone="+91-98100-44120",
    )
    doc2 = Doctor(
        user_id=doc2_user.id,
        doctor_code="MT-DR-102",
        specialization="Endocrinology & Metabolic Health",
        hospital_name="City Care Specialty Clinic",
        department="Endocrinology",
        license_number="MCI-IND-51903",
        experience_years=9,
        bio="Endocrinologist specializing in diabetes management, thyroid disorders, and preventive screenings.",
        contact_phone="+91-98200-55190",
    )
    db.add_all([doc1, doc2])
    db.flush()

    # 2. Synthetic Patients
    p1_user = User(
        email="arjun.mehta@meditrace.demo",
        password_hash=hash_password("Patient@123"),
        full_name="Arjun Mehta",
        role="patient",
        phone="+91-98450-11203",
        avatar_color="#0284c7",
    )
    p2_user = User(
        email="priya.nair@meditrace.demo",
        password_hash=hash_password("Patient@123"),
        full_name="Priya Nair",
        role="patient",
        phone="+91-98450-22304",
        avatar_color="#0d9488",
    )
    p3_user = User(
        email="rohan.kapoor@meditrace.demo",
        password_hash=hash_password("Patient@123"),
        full_name="Rohan Kapoor",
        role="patient",
        phone="+91-98450-33405",
        avatar_color="#2563eb",
    )
    db.add_all([p1_user, p2_user, p3_user])
    db.flush()

    p1 = Patient(
        user_id=p1_user.id,
        patient_code="MT-PT-1001",
        date_of_birth="1972-04-18",
        age=54,
        gender="Male",
        blood_group="B+",
        height_cm=174.0,
        weight_kg=81.5,
        allergies_json=json.dumps(["Penicillin (mild rash)"]),
        chronic_conditions_json=json.dumps(["Essential Hypertension", "Type 2 Diabetes Mellitus"]),
        emergency_contact="Meera Mehta (+91-98450-11999)",
        address="Bengaluru, KA",
        is_sample_demo=True,
    )
    p2 = Patient(
        user_id=p2_user.id,
        patient_code="MT-PT-1002",
        date_of_birth="1988-09-12",
        age=38,
        gender="Female",
        blood_group="O+",
        height_cm=163.0,
        weight_kg=60.0,
        allergies_json=json.dumps(["Sulfonamides"]),
        chronic_conditions_json=json.dumps(["Mild Persistent Asthma", "Vitamin D Deficiency"]),
        emergency_contact="Karthik Nair (+91-98450-22999)",
        address="Kochi, KL",
        is_sample_demo=True,
    )
    p3 = Patient(
        user_id=p3_user.id,
        patient_code="MT-PT-1003",
        date_of_birth="1964-11-03",
        age=62,
        gender="Male",
        blood_group="A+",
        height_cm=170.0,
        weight_kg=74.0,
        allergies_json=json.dumps(["No Known Drug Allergies"]),
        chronic_conditions_json=json.dumps(["Primary Hypothyroidism", "Borderline Hypertension"]),
        emergency_contact="Neha Kapoor (+91-98450-33999)",
        address="Pune, MH",
        is_sample_demo=True,
    )
    db.add_all([p1, p2, p3])
    db.flush()

    # 3. Consent-based Sharing Permissions
    db.add_all([
        RecordPermission(
            patient_id=p1.id,
            doctor_id=doc1.id,
            granted_by_user_id=p1_user.id,
            scope="full_history",
            status="active",
            notes="Primary cardiologist review consent",
        ),
        RecordPermission(
            patient_id=p2.id,
            doctor_id=doc1.id,
            granted_by_user_id=p2_user.id,
            scope="full_history",
            status="active",
            notes="Routine cardio-pulmonary follow-up",
        ),
        RecordPermission(
            patient_id=p3.id,
            doctor_id=doc1.id,
            granted_by_user_id=p3_user.id,
            scope="full_history",
            status="active",
            notes="Cardiology consultation access",
        ),
        RecordPermission(
            patient_id=p3.id,
            doctor_id=doc2.id,
            granted_by_user_id=p3_user.id,
            scope="full_history",
            status="active",
            notes="Endocrinology care access",
        ),
    ])
    db.flush()

    # 4. Seed Synthetic Medical Records (Real files on disk)
    # --- Patient 1: Arjun Mehta ---
    arjun_lab_text = (
        "APOLLO DIAGNOSTICS & CLINICAL LABS\n"
        "Patient Name: Arjun Mehta | Patient ID: MT-PT-1001 | Age/Sex: 54Y / Male\n"
        "Report Date: 2026-10-18\n"
        "TEST PANEL: Comprehensive Metabolic, Lipid & Glycemic Profile\n"
        "---\n"
        "Fasting Blood Glucose: 138 mg/dL (Ref: 70-99 mg/dL) - Elevated\n"
        "HbA1c: 6.9 % (Ref: < 5.7 %) - Borderline glycemic control\n"
        "Total Cholesterol: 196 mg/dL (Ref: < 200 mg/dL)\n"
        "LDL Cholesterol: 118 mg/dL (Ref: < 100 mg/dL) - Mildly elevated\n"
        "HDL Cholesterol: 44 mg/dL (Ref: > 40 mg/dL)\n"
        "Triglycerides: 162 mg/dL (Ref: < 150 mg/dL)\n"
        "Serum Creatinine: 1.0 mg/dL (Ref: 0.7-1.3 mg/dL)\n"
        "Hemoglobin: 14.2 g/dL (Ref: 13.5-17.5 g/dL)\n"
        "Vitals at collection: Blood Pressure: 134/84 mmHg, Heart Rate: 76 bpm\n"
        "Impression: Improved glycemic trend compared to prior HbA1c 7.3%. LDL mildly above target for Type 2 Diabetes.\n"
        "Recommendation: Continue Metformin 500mg and Atorvastatin 10mg; follow-up with Cardiology."
    )
    arjun_lab_img = _create_document_image(
        "arjun_lab_report_oct2026.png",
        "Diagnostic Laboratory Report",
        "Apollo Diagnostics & Clinical Labs | Report ID: LAB-2026-8841",
        arjun_lab_text.splitlines()[1:],
    )
    rec1 = MedicalRecord(
        patient_id=p1.id,
        uploaded_by_user_id=p1_user.id,
        title="Metabolic, Lipid & HbA1c Panel",
        category="lab_report",
        record_date="2026-10-18",
        hospital_or_lab="Apollo Diagnostics & Clinical Labs",
        document_type="image",
        modality="unstructured",
        file_name=arjun_lab_img.name,
        file_path=str(arjun_lab_img),
        file_size=arjun_lab_img.stat().st_size,
        mime_type="image/png",
        processing_status="completed",
        review_status="verified",
        ocr_confidence=0.95,
        ocr_engine="seeded-ocr-verified",
        is_sample_demo=True,
    )
    db.add(rec1)
    _index_record(db, rec1, arjun_lab_text, "Prior HbA1c recorded 3 months earlier was 7.3%.")

    arjun_rx_text = (
        "MEDITRACE MEMORIAL HOSPITAL — OUTPATIENT PRESCRIPTION\n"
        "Patient: Arjun Mehta (MT-PT-1001) | Date: 2026-10-24\n"
        "Doctor: Dr. Ananya Sharma, MD (Cardiology)\n"
        "Allergies: Penicillin\n"
        "Diagnosis: Essential Hypertension, Type 2 Diabetes Mellitus\n"
        "---\n"
        "Rx 1: Metformin 500mg — 1 tablet twice daily after meals (90 days)\n"
        "Rx 2: Amlodipine 5mg — 1 tablet once daily in the morning (90 days)\n"
        "Rx 3: Atorvastatin 10mg — 1 tablet once daily at bedtime (90 days)\n"
        "Recorded Vitals: BP: 132/82 mmHg | Heart Rate: 74 bpm\n"
        "Notes: Low-sodium DASH diet, 30 min brisk walk daily, repeat lipid & HbA1c in 12 weeks."
    )
    arjun_rx_img = _create_document_image(
        "arjun_cardiology_rx_oct2026.png",
        "Outpatient Cardiology Prescription",
        "MediTrace Memorial Hospital | Dr. Ananya Sharma, MD",
        arjun_rx_text.splitlines()[1:],
        accent=(37, 99, 235),
    )
    rec2 = MedicalRecord(
        patient_id=p1.id,
        uploaded_by_user_id=doc1_user.id,
        title="Cardiology Follow-Up Prescription",
        category="prescription",
        record_date="2026-10-24",
        hospital_or_lab="MediTrace Memorial Hospital",
        document_type="image",
        modality="unstructured",
        file_name=arjun_rx_img.name,
        file_path=str(arjun_rx_img),
        file_size=arjun_rx_img.stat().st_size,
        mime_type="image/png",
        processing_status="completed",
        review_status="verified",
        ocr_confidence=0.96,
        ocr_engine="seeded-ocr-verified",
        is_sample_demo=True,
    )
    db.add(rec2)
    _index_record(db, rec2, arjun_rx_text, "Medication regimen stabilized following October 2026 lab review.")

    arjun_ecg_img = _create_ecg_image("arjun_ecg_nov2026.png", "Arjun Mehta (MT-PT-1001)", "2026-11-12")
    arjun_ecg_text = (
        "12-Lead Electrocardiogram (ECG) Report — Arjun Mehta (MT-PT-1001)\n"
        "Facility: MediTrace Memorial Hospital — Cardiac Diagnostics\n"
        "Date: 2026-11-12\n"
        "Heart Rate: 76 bpm | Rhythm: Normal Sinus Rhythm\n"
        "PR Interval: 162 ms | QRS Duration: 88 ms | QTc: 412 ms\n"
        "Blood Pressure prior to test: 128/80 mmHg\n"
        "Clinical Finding: Normal Sinus Rhythm. No acute ST-T changes or conduction abnormalities detected."
    )
    rec3 = MedicalRecord(
        patient_id=p1.id,
        uploaded_by_user_id=doc1_user.id,
        title="12-Lead Resting ECG & Rhythm Strip",
        category="ecg",
        record_date="2026-11-12",
        hospital_or_lab="MediTrace Memorial Hospital",
        document_type="image",
        modality="medical_image",
        file_name=arjun_ecg_img.name,
        file_path=str(arjun_ecg_img),
        file_size=arjun_ecg_img.stat().st_size,
        mime_type="image/png",
        processing_status="completed",
        review_status="pending_review",
        ocr_confidence=0.92,
        ocr_engine="seeded-ocr-verified",
        is_sample_demo=True,
    )
    db.add(rec3)
    _index_record(db, rec3, arjun_ecg_text, "Routine annual cardiac screening for hypertension patient.")

    # Signal CSV for Arjun (time-series ECG/vitals signal demonstration)
    ecg_csv_path = UPLOAD_DIR / "arjun_vitals_signal_nov2026.csv"
    ecg_csv_content = (
        "timestamp,systolic_bp_mmHg,diastolic_bp_mmHg,heart_rate_bpm,fasting_glucose_mg_dL,spo2_percent\n"
        "2026-08-10,144,92,82,156,97\n"
        "2026-09-05,138,88,79,148,98\n"
        "2026-10-18,134,84,76,138,98\n"
        "2026-11-12,128,80,74,126,99\n"
    )
    ecg_csv_path.write_text(ecg_csv_content, encoding="utf-8")
    rec4 = MedicalRecord(
        patient_id=p1.id,
        uploaded_by_user_id=p1_user.id,
        title="Home BP & Glucose Telemetry Export (CSV)",
        category="vitals_log",
        record_date="2026-11-12",
        hospital_or_lab="Home Monitoring Log",
        document_type="signal",
        modality="signal",
        file_name=ecg_csv_path.name,
        file_path=str(ecg_csv_path),
        file_size=ecg_csv_path.stat().st_size,
        mime_type="text/csv",
        processing_status="completed",
        review_status="verified",
        ocr_confidence=1.0,
        ocr_engine="direct-csv",
        is_sample_demo=True,
    )
    db.add(rec4)
    _index_record(
        db,
        rec4,
        "Time-series Home Health Telemetry Log (Aug-Nov 2026):\n" + ecg_csv_content + "\nObservation: Steady downward improvement in Systolic BP from 144 to 128 mmHg and Fasting Glucose from 156 to 126 mg/dL.",
        "Tracks home blood pressure and fasting glucose progression.",
    )

    # --- Patient 2: Priya Nair ---
    priya_lab_text = (
        "COASTAL DIAGNOSTIC CENTRE — PULMONARY & CBC REPORT\n"
        "Patient: Priya Nair | ID: MT-PT-1002 | Date: 2026-10-29\n"
        "Allergies: Sulfonamides\n"
        "---\n"
        "Hemoglobin: 12.6 g/dL (Ref: 12.0-15.5 g/dL)\n"
        "WBC Count: 6,800 /uL (Ref: 4,000-11,000 /uL)\n"
        "Oxygen Saturation (SpO2): 98 % (Ref: 95-100 %)\n"
        "Blood Pressure: 114/74 mmHg | Heart Rate: 72 bpm\n"
        "Spirometry FEV1/FVC: 78% (Mild airway reversibility noted)\n"
        "Prescription Reference: Salbutamol 100mcg inhaler PRN for wheezing.\n"
        "Assessment: Well-controlled Mild Persistent Asthma. Maintain trigger avoidance."
    )
    priya_lab_img = _create_document_image(
        "priya_pulmonary_cbc_oct2026.png",
        "Pulmonary & Hematology Report",
        "Coastal Diagnostic Centre | Patient: Priya Nair (MT-PT-1002)",
        priya_lab_text.splitlines()[1:],
    )
    rec5 = MedicalRecord(
        patient_id=p2.id,
        uploaded_by_user_id=p2_user.id,
        title="CBC & Pulmonary Function Report",
        category="lab_report",
        record_date="2026-10-29",
        hospital_or_lab="Coastal Diagnostic Centre",
        document_type="image",
        modality="unstructured",
        file_name=priya_lab_img.name,
        file_path=str(priya_lab_img),
        file_size=priya_lab_img.stat().st_size,
        mime_type="image/png",
        processing_status="completed",
        review_status="verified",
        ocr_confidence=0.94,
        ocr_engine="seeded-ocr-verified",
        is_sample_demo=True,
    )
    db.add(rec5)
    _index_record(db, rec5, priya_lab_text)

    priya_xray_img = _create_xray_placeholder("priya_chest_xray_nov2026.png", "Priya Nair (MT-PT-1002)", "2026-11-05")
    priya_xray_text = (
        "Chest Radiograph (PA View) — Priya Nair (MT-PT-1002)\n"
        "Facility: MediTrace Memorial Hospital — Radiology\n"
        "Date: 2026-11-05\n"
        "Finding: Lung fields appear clear. No focal consolidation or pleural effusion. Cardiomediastinal silhouette normal."
    )
    rec6 = MedicalRecord(
        patient_id=p2.id,
        uploaded_by_user_id=doc1_user.id,
        title="Chest X-Ray (PA View) Radiology Report",
        category="imaging",
        record_date="2026-11-05",
        hospital_or_lab="MediTrace Memorial Hospital",
        document_type="image",
        modality="medical_image",
        file_name=priya_xray_img.name,
        file_path=str(priya_xray_img),
        file_size=priya_xray_img.stat().st_size,
        mime_type="image/png",
        processing_status="completed",
        review_status="pending_review",
        ocr_confidence=0.91,
        ocr_engine="seeded-ocr-verified",
        is_sample_demo=True,
    )
    db.add(rec6)
    _index_record(db, rec6, priya_xray_text)

    # --- Patient 3: Rohan Kapoor ---
    rohan_lab_text = (
        "CITY CARE SPECIALTY CLINIC — THYROID & RENAL PANEL\n"
        "Patient: Rohan Kapoor | ID: MT-PT-1003 | Date: 2026-11-15\n"
        "---\n"
        "TSH: 3.2 mIU/L (Ref: 0.4-4.0 mIU/L) — Within target range\n"
        "Serum Creatinine: 0.95 mg/dL (Ref: 0.7-1.3 mg/dL)\n"
        "Fasting Blood Glucose: 102 mg/dL (Ref: 70-99 mg/dL)\n"
        "Blood Pressure: 126/80 mmHg | Heart Rate: 68 bpm\n"
        "Current Medication: Levothyroxine 50mcg once daily before breakfast.\n"
        "Clinical Observation: Euthyroid on current Levothyroxine 50mcg dose. Continue annual monitoring."
    )
    rohan_lab_img = _create_document_image(
        "rohan_thyroid_panel_nov2026.png",
        "Thyroid & Renal Function Panel",
        "City Care Specialty Clinic | Dr. Vikram Patel, MD",
        rohan_lab_text.splitlines()[1:],
        accent=(37, 99, 235),
    )
    rec7 = MedicalRecord(
        patient_id=p3.id,
        uploaded_by_user_id=doc2_user.id,
        title="Thyroid (TSH) & Renal Panel",
        category="lab_report",
        record_date="2026-11-15",
        hospital_or_lab="City Care Specialty Clinic",
        document_type="image",
        modality="unstructured",
        file_name=rohan_lab_img.name,
        file_path=str(rohan_lab_img),
        file_size=rohan_lab_img.stat().st_size,
        mime_type="image/png",
        processing_status="completed",
        review_status="verified",
        ocr_confidence=0.95,
        ocr_engine="seeded-ocr-verified",
        is_sample_demo=True,
    )
    db.add(rec7)
    _index_record(db, rec7, rohan_lab_text)

    # 5. Structured Medical Measurements (for Analytics Charts)
    measurements = [
        # Arjun Mehta (BP, HR, Glucose, HbA1c trend)
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="blood_pressure", systolic=144, diastolic=92, unit="mmHg", source="sample_demo", recorded_at="2026-08-10", notes="Baseline visit", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="blood_pressure", systolic=138, diastolic=88, unit="mmHg", source="sample_demo", recorded_at="2026-09-05", notes="After starting Amlodipine 5mg", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec1.id, measurement_type="blood_pressure", systolic=134, diastolic=84, unit="mmHg", source="ocr_extracted", recorded_at="2026-10-18", notes="Lab collection reading", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec3.id, measurement_type="blood_pressure", systolic=128, diastolic=80, unit="mmHg", source="sample_demo", recorded_at="2026-11-12", notes="Pre-ECG reading", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="heart_rate", value=82, unit="bpm", source="sample_demo", recorded_at="2026-08-10", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="heart_rate", value=79, unit="bpm", source="sample_demo", recorded_at="2026-09-05", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec1.id, measurement_type="heart_rate", value=76, unit="bpm", source="ocr_extracted", recorded_at="2026-10-18", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec3.id, measurement_type="heart_rate", value=74, unit="bpm", source="sample_demo", recorded_at="2026-11-12", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="blood_glucose", value=156, unit="mg/dL", source="sample_demo", recorded_at="2026-08-10", notes="Fasting", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="blood_glucose", value=148, unit="mg/dL", source="sample_demo", recorded_at="2026-09-05", notes="Fasting", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec1.id, measurement_type="blood_glucose", value=138, unit="mg/dL", source="ocr_extracted", recorded_at="2026-10-18", notes="Fasting lab", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec4.id, measurement_type="blood_glucose", value=126, unit="mg/dL", source="sample_demo", recorded_at="2026-11-12", notes="Fasting home log", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, measurement_type="hba1c", value=7.3, unit="%", source="sample_demo", recorded_at="2026-07-15", is_sample_demo=True),
        MedicalMeasurement(patient_id=p1.id, record_id=rec1.id, measurement_type="hba1c", value=6.9, unit="%", source="ocr_extracted", recorded_at="2026-10-18", is_sample_demo=True),

        # Priya Nair
        MedicalMeasurement(patient_id=p2.id, measurement_type="blood_pressure", systolic=118, diastolic=76, unit="mmHg", source="sample_demo", recorded_at="2026-09-10", is_sample_demo=True),
        MedicalMeasurement(patient_id=p2.id, record_id=rec5.id, measurement_type="blood_pressure", systolic=114, diastolic=74, unit="mmHg", source="ocr_extracted", recorded_at="2026-10-29", is_sample_demo=True),
        MedicalMeasurement(patient_id=p2.id, measurement_type="heart_rate", value=75, unit="bpm", source="sample_demo", recorded_at="2026-09-10", is_sample_demo=True),
        MedicalMeasurement(patient_id=p2.id, record_id=rec5.id, measurement_type="heart_rate", value=72, unit="bpm", source="ocr_extracted", recorded_at="2026-10-29", is_sample_demo=True),
        MedicalMeasurement(patient_id=p2.id, record_id=rec5.id, measurement_type="spo2", value=98, unit="%", source="ocr_extracted", recorded_at="2026-10-29", is_sample_demo=True),

        # Rohan Kapoor
        MedicalMeasurement(patient_id=p3.id, measurement_type="blood_pressure", systolic=132, diastolic=84, unit="mmHg", source="sample_demo", recorded_at="2026-09-20", is_sample_demo=True),
        MedicalMeasurement(patient_id=p3.id, record_id=rec7.id, measurement_type="blood_pressure", systolic=126, diastolic=80, unit="mmHg", source="ocr_extracted", recorded_at="2026-11-15", is_sample_demo=True),
        MedicalMeasurement(patient_id=p3.id, record_id=rec7.id, measurement_type="heart_rate", value=68, unit="bpm", source="ocr_extracted", recorded_at="2026-11-15", is_sample_demo=True),
        MedicalMeasurement(patient_id=p3.id, record_id=rec7.id, measurement_type="blood_glucose", value=102, unit="mg/dL", source="ocr_extracted", recorded_at="2026-11-15", is_sample_demo=True),
    ]
    db.add_all(measurements)

    # 6. Prescriptions
    prescriptions = [
        Prescription(patient_id=p1.id, doctor_id=doc1.id, record_id=rec2.id, medication_name="Metformin", dosage="500 mg", frequency="Twice daily after meals", duration="90 days", prescribed_date="2026-10-24", prescribing_doctor="Dr. Ananya Sharma", hospital_name="MediTrace Memorial Hospital", instructions="Take with breakfast and dinner.", status="active", is_sample_demo=True),
        Prescription(patient_id=p1.id, doctor_id=doc1.id, record_id=rec2.id, medication_name="Amlodipine", dosage="5 mg", frequency="Once daily (morning)", duration="90 days", prescribed_date="2026-10-24", prescribing_doctor="Dr. Ananya Sharma", hospital_name="MediTrace Memorial Hospital", instructions="Monitor home blood pressure weekly.", status="active", is_sample_demo=True),
        Prescription(patient_id=p1.id, doctor_id=doc1.id, record_id=rec2.id, medication_name="Atorvastatin", dosage="10 mg", frequency="Once daily (bedtime)", duration="90 days", prescribed_date="2026-10-24", prescribing_doctor="Dr. Ananya Sharma", hospital_name="MediTrace Memorial Hospital", instructions="Repeat lipid profile in 3 months.", status="active", is_sample_demo=True),
        Prescription(patient_id=p2.id, doctor_id=doc1.id, record_id=rec5.id, medication_name="Salbutamol Inhaler", dosage="100 mcg", frequency="As needed (PRN)", duration="Ongoing", prescribed_date="2026-10-29", prescribing_doctor="Dr. Ananya Sharma", hospital_name="MediTrace Memorial Hospital", instructions="2 puffs for shortness of breath or pre-exercise.", status="active", is_sample_demo=True),
        Prescription(patient_id=p3.id, doctor_id=doc2.id, record_id=rec7.id, medication_name="Levothyroxine", dosage="50 mcg", frequency="Once daily (empty stomach)", duration="180 days", prescribed_date="2026-11-15", prescribing_doctor="Dr. Vikram Patel", hospital_name="City Care Specialty Clinic", instructions="Take 30-45 minutes before breakfast with water.", status="active", is_sample_demo=True),
    ]
    db.add_all(prescriptions)

    # 7. Clinical Notes
    notes = [
        ClinicalNote(
            patient_id=p1.id,
            doctor_id=doc1.id,
            record_id=rec1.id,
            title="Glycemic & BP Trajectory Review",
            note_type="report_review",
            content="Patient demonstrates consistent reduction in systolic BP (144 -> 128 mmHg) and fasting glucose (156 -> 126 mg/dL) over 3 months. Continue current regimen and reinforce lifestyle adherence.",
        ),
        ClinicalNote(
            patient_id=p2.id,
            doctor_id=doc1.id,
            record_id=rec5.id,
            title="Asthma Symptom Control Check",
            note_type="follow_up",
            content="SpO2 stable at 98% on room air. Minimal rescue inhaler usage over the last 30 days.",
        ),
    ]
    db.add_all(notes)

    # 8. Upcoming Appointments
    appointments = [
        Appointment(doctor_id=doc1.id, patient_id=p1.id, title="Cardiology & Lipid Follow-up", scheduled_at=(now + timedelta(days=2)).strftime("%Y-%m-%d 10:30"), status="scheduled", location="Room 304, Cardiology Wing"),
        Appointment(doctor_id=doc1.id, patient_id=p2.id, title="Pulmonary Spirometry Review", scheduled_at=(now + timedelta(days=4)).strftime("%Y-%m-%d 14:00"), status="scheduled", location="Telehealth Video Consult"),
        Appointment(doctor_id=doc1.id, patient_id=p3.id, title="Annual Cardiovascular Screening", scheduled_at=(now + timedelta(days=6)).strftime("%Y-%m-%d 11:15"), status="scheduled", location="Room 302, Cardiology Wing"),
    ]
    db.add_all(appointments)

    # 9. Notifications
    db.add_all([
        Notification(
            user_id=doc1_user.id,
            actor_user_id=p1_user.id,
            notification_type="record_uploaded",
            title="New Telemetry Log Uploaded",
            message="Arjun Mehta (MT-PT-1001) uploaded Home BP & Glucose Telemetry Export (CSV).",
            related_record_id=rec4.id,
            is_read=False,
        ),
        Notification(
            user_id=doc1_user.id,
            actor_user_id=p2_user.id,
            notification_type="ai_summary_ready",
            title="Pending Review: Chest X-Ray & ECG",
            message="2 diagnostic imaging/ECG records are queued for clinician verification.",
            related_record_id=rec3.id,
            is_read=False,
        ),
        Notification(
            user_id=p1_user.id,
            actor_user_id=doc1_user.id,
            notification_type="clinical_note_added",
            title="Clinical Note Added by Dr. Ananya Sharma",
            message="Dr. Ananya Sharma added a clinical review note on your Metabolic, Lipid & HbA1c Panel.",
            related_record_id=rec1.id,
            is_read=False,
        ),
        Notification(
            user_id=p1_user.id,
            actor_user_id=p1_user.id,
            notification_type="ai_summary_ready",
            title="AI Summary Ready",
            message="Simplified explanation generated for your Metabolic, Lipid & HbA1c Panel.",
            related_record_id=rec1.id,
            is_read=True,
        ),
    ])

    # 10. Audit Log
    db.add(
        AuditLog(
            user_id=doc1_user.id,
            user_role="doctor",
            action="DEMO_ENVIRONMENT_INITIALIZED",
            resource_type="system",
            resource_id="seed",
            details="Initialized synthetic demonstration patients, doctors, and multimodal medical records.",
        )
    )

    db.commit()


import sys
from app.database import Base, SessionLocal, ensure_schema_columns, engine

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    db = SessionLocal()
    try:
        seed_database(db)
        print("Demo seed completed (opt-in CLI).")
    finally:
        db.close()

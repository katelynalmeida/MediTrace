import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np
from PIL import Image
from pypdf import PdfReader
from sklearn.feature_extraction.text import HashingVectorizer

from app.config import STORAGE_DIR, settings

_VECTORIZER = HashingVectorizer(
    n_features=256,
    alternate_sign=False,
    norm="l2",
    ngram_range=(1, 2),
    lowercase=True,
)

VISION_SWIFT_SRC = r'''
import Foundation
import Vision
import AppKit

let args = CommandLine.arguments
if args.count < 2 {
    fputs("Usage: vision_ocr <image_path>\n", stderr)
    exit(1)
}
let path = args[1]
guard let image = NSImage(contentsOfFile: path),
      let tiff = image.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: tiff),
      let cgImage = bitmap.cgImage else {
    fputs("Failed to load image\n", stderr)
    exit(2)
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true

let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
do {
    try handler.perform([request])
    let observations = request.results ?? []
    var lines: [String] = []
    var totalConf: Float = 0
    for obs in observations {
        if let top = obs.topCandidates(1).first {
            lines.append(top.string)
            totalConf += top.confidence
        }
    }
    let avgConf = observations.isEmpty ? 0.0 : Double(totalConf) / Double(observations.count)
    let payload: [String: Any] = [
        "text": lines.joined(separator: "\n"),
        "confidence": avgConf
    ]
    let jsonData = try JSONSerialization.data(withJSONObject: payload, options: [])
    if let out = String(data: jsonData, encoding: .utf8) {
        print(out)
    }
} catch {
    fputs("OCR error: \(error)\n", stderr)
    exit(3)
}
'''

_VISION_BIN_PATH = STORAGE_DIR / "vision_ocr"


def _ensure_macos_vision_ocr() -> Optional[Path]:
    if os.uname().sysname != "Darwin":
        return None
    if _VISION_BIN_PATH.exists() and os.access(_VISION_BIN_PATH, os.X_OK):
        return _VISION_BIN_PATH
    swiftc = shutil.which("swiftc")
    if not swiftc:
        return None
    src_path = STORAGE_DIR / "vision_ocr.swift"
    try:
        src_path.write_text(VISION_SWIFT_SRC, encoding="utf-8")
        res = subprocess.run(
            [swiftc, str(src_path), "-o", str(_VISION_BIN_PATH)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode == 0 and _VISION_BIN_PATH.exists():
            return _VISION_BIN_PATH
    except Exception:
        return None
    return None


def extract_text_from_file(file_path: str, mime_type: str = "") -> Tuple[str, float, str]:
    """
    Extract text from PDF, image, text, CSV, or JSON medical files.
    Returns (extracted_text, confidence_0_to_1, engine_used).
    """
    path = Path(file_path)
    if not path.exists():
        return ("", 0.0, "file_missing")

    ext = path.suffix.lower()

    if ext == ".pdf":
        try:
            reader = PdfReader(str(path))
            pages = []
            for idx, page in enumerate(reader.pages):
                txt = page.extract_text() or ""
                if txt.strip():
                    pages.append(f"[Page {idx + 1}]\n{txt.strip()}")
            joined = "\n\n".join(pages).strip()
            if joined:
                return (joined, 0.98, "pypdf-text")
            return (
                "Scanned PDF detected with no embedded text layer. Please upload page images or use the Camera Scanner for OCR.",
                0.15,
                "pypdf-no-text-layer",
            )
        except Exception as exc:
            return (f"PDF read error: {exc}", 0.0, "pypdf-error")

    if ext in {".txt", ".csv", ".json"}:
        try:
            content = path.read_text(encoding="utf-8", errors="ignore").strip()
            if ext == ".json":
                try:
                    parsed = json.loads(content)
                    content = json.dumps(parsed, indent=2)
                except Exception:
                    pass
            return (content, 1.0, f"direct-{ext.lstrip('.')}")
        except Exception as exc:
            return (f"Text read error: {exc}", 0.0, "text-error")

    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        try:
            with Image.open(path) as img:
                width, height = img.size
                img_mode = img.mode
        except Exception as exc:
            return (f"Invalid image file: {exc}", 0.0, "pillow-error")

        # 1. Try Tesseract OCR if binary is installed
        if shutil.which("tesseract"):
            try:
                import pytesseract

                with Image.open(path) as img:
                    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
                    text = pytesseract.image_to_string(img).strip()
                    confs = [
                        float(c)
                        for c in data.get("conf", [])
                        if str(c).replace(".", "", 1).lstrip("-").isdigit() and float(c) >= 0
                    ]
                    avg_conf = (sum(confs) / len(confs) / 100.0) if confs else (0.85 if text else 0.0)
                    if text:
                        return (text, round(min(max(avg_conf, 0.0), 1.0), 3), "pytesseract")
            except Exception:
                pass

        # 2. Try RapidOCR (ONNX neural OCR — pure Python, cross-platform)
        try:
            from rapidocr_onnxruntime import RapidOCR

            ocr_engine = getattr(extract_text_from_file, "_rapidocr", None)
            if ocr_engine is None:
                ocr_engine = RapidOCR()
                extract_text_from_file._rapidocr = ocr_engine
            result, _ = ocr_engine(str(path))
            if result:
                lines = [item[1] for item in result if len(item) >= 2 and item[1]]
                scores = [float(item[2]) for item in result if len(item) >= 3]
                txt = "\n".join(lines).strip()
                avg_conf = (sum(scores) / len(scores)) if scores else 0.85
                if txt:
                    return (txt, round(min(max(avg_conf, 0.0), 1.0), 3), "rapidocr-onnx")
        except Exception:
            pass

        # 3. Try native macOS Vision OCR
        vision_bin = _ensure_macos_vision_ocr()
        if vision_bin:
            try:
                res = subprocess.run(
                    [str(vision_bin), str(path)],
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                if res.returncode == 0 and res.stdout.strip():
                    payload = json.loads(res.stdout.strip())
                    txt = (payload.get("text") or "").strip()
                    conf = float(payload.get("confidence") or 0.0)
                    if txt:
                        return (txt, round(min(max(conf, 0.0), 1.0), 3), "apple-vision-ocr")
            except Exception:
                pass

        # 3. Honest fallback when no OCR engine extracted text
        return (
            f"Diagnostic/Document Image ({width}x{height}px, {img_mode}). No embedded text detected automatically; manual verification or clinical annotation recommended.",
            0.0,
            "image-metadata-only",
        )

    return ("Unsupported file format for automated text extraction.", 0.0, "unsupported")


def clean_medical_text(text: str) -> str:
    if not text:
        return ""
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned.strip()


def extract_medical_entities(text: str) -> List[Dict[str, Any]]:
    """
    Deterministic clinical NLP entity extractor for medical measurements,
    medications, conditions, allergies, test names, dates, and hospitals.
    Only extracts items explicitly present in the provided text.
    """
    if not text:
        return []

    entities: List[Dict[str, Any]] = []
    seen = set()

    def add_entity(
        entity_type: str,
        entity_name: str,
        entity_value: str = "",
        unit: str = "",
        reference_range: str = "",
        confidence: float = 0.88,
    ):
        key = (entity_type, entity_name.lower(), entity_value.lower())
        if key in seen:
            return
        seen.add(key)
        entities.append(
            {
                "entity_type": entity_type,
                "entity_name": entity_name.strip(),
                "entity_value": entity_value.strip(),
                "unit": unit.strip(),
                "reference_range": reference_range.strip(),
                "confidence": round(confidence, 2),
            }
        )

    # Blood pressure
    for m in re.finditer(
        r"(?:blood\s*pressure|bp)\s*[:\-]?\s*(\d{2,3})\s*/\s*(\d{2,3})\s*(mmhg)?",
        text,
        re.IGNORECASE,
    ):
        add_entity(
            "measurement",
            "Blood Pressure",
            f"{m.group(1)}/{m.group(2)}",
            "mmHg",
            "< 120/80 mmHg",
            0.94,
        )

    # Heart rate / Pulse
    for m in re.finditer(
        r"(?:heart\s*rate|pulse|hr)\s*[:\-]?\s*(\d{2,3})\s*(bpm|/min)?",
        text,
        re.IGNORECASE,
    ):
        add_entity(
            "measurement",
            "Heart Rate",
            m.group(1),
            "bpm",
            "60-100 bpm",
            0.92,
        )

    # Blood glucose / Fasting / PP
    for m in re.finditer(
        r"(?:fasting\s*(?:blood\s*)?(?:glucose|sugar)|blood\s*(?:glucose|sugar)|random\s*glucose|ppbs|fbs)\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(mg/dL|mmol/L)?",
        text,
        re.IGNORECASE,
    ):
        add_entity(
            "measurement",
            "Blood Glucose",
            m.group(1),
            m.group(2) or "mg/dL",
            "70-99 mg/dL (fasting)",
            0.91,
        )

    # HbA1c
    for m in re.finditer(
        r"(?:hba1c|a1c|glycated\s*hemoglobin)\s*[:\-]?\s*(\d{1,2}(?:\.\d+)?)\s*%?",
        text,
        re.IGNORECASE,
    ):
        add_entity(
            "measurement",
            "HbA1c",
            m.group(1),
            "%",
            "< 5.7%",
            0.93,
        )

    # SpO2
    for m in re.finditer(
        r"(?:spo2|oxygen\s*saturation|o2\s*sat)\s*[:\-]?\s*(\d{2,3})\s*%?",
        text,
        re.IGNORECASE,
    ):
        add_entity(
            "measurement",
            "Oxygen Saturation (SpO2)",
            m.group(1),
            "%",
            "95-100%",
            0.91,
        )

    # Lipid / CBC / Renal lab values
    lab_patterns = [
        (r"(?:total\s*cholesterol)\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(mg/dL)?", "Total Cholesterol", "mg/dL", "< 200 mg/dL"),
        (r"(?:ldl(?:\s*cholesterol)?)\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(mg/dL)?", "LDL Cholesterol", "mg/dL", "< 100 mg/dL"),
        (r"(?:hdl(?:\s*cholesterol)?)\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(mg/dL)?", "HDL Cholesterol", "mg/dL", "> 40 mg/dL"),
        (r"(?:triglycerides)\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(mg/dL)?", "Triglycerides", "mg/dL", "< 150 mg/dL"),
        (r"(?:hemoglobin|hb)\s*[:\-]?\s*(\d{1,2}(?:\.\d+)?)\s*(g/dL)?", "Hemoglobin", "g/dL", "12.0-17.5 g/dL"),
        (r"(?:serum\s*creatinine|creatinine)\s*[:\-]?\s*(\d(?:\.\d+)?)\s*(mg/dL)?", "Serum Creatinine", "mg/dL", "0.6-1.3 mg/dL"),
        (r"(?:tsh|thyroid\s*stimulating\s*hormone)\s*[:\-]?\s*(\d{1,2}(?:\.\d+)?)\s*(mIU/L|uIU/mL)?", "TSH", "mIU/L", "0.4-4.0 mIU/L"),
    ]
    for pat, name, default_unit, ref in lab_patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            add_entity("test_result", name, m.group(1), m.group(2) or default_unit, ref, 0.90)

    # Medications with dosages
    for m in re.finditer(
        r"\b([A-Z][a-zA-Z]{3,24})\s+(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|IU))\b",
        text,
    ):
        drug = m.group(1)
        if drug.lower() not in {"date", "page", "report", "patient", "total", "range", "normal", "sample"}:
            add_entity("medication", drug, m.group(2), "", "", 0.89)

    known_meds = [
        "Metformin", "Amlodipine", "Atorvastatin", "Lisinopril", "Losartan",
        "Aspirin", "Clopidogrel", "Salbutamol", "Budesonide", "Levothyroxine",
        "Insulin", "Omeprazole", "Pantoprazole", "Rosuvastatin", "Azithromycin",
        "Amoxicillin", "Paracetamol", "Glimepiride", "Telmisartan",
    ]
    for med in known_meds:
        if re.search(rf"\b{med}\b", text, re.IGNORECASE):
            # Only add generic mention if not already added with dosage
            if not any(e["entity_type"] == "medication" and e["entity_name"].lower() == med.lower() for e in entities):
                add_entity("medication", med, "Mentioned in record", "", "", 0.84)

    # Medical conditions
    known_conditions = [
        "Hypertension", "Type 2 Diabetes", "Diabetes Mellitus", "Hyperlipidemia",
        "Dyslipidemia", "Asthma", "Hypothyroidism", "Anemia", "Sinus Rhythm",
        "Sinus Tachycardia", "Arrhythmia", "Coronary Artery Disease", "Osteoarthritis",
        "Migraine", "Bronchitis", "Vitamin D Deficiency",
    ]
    for cond in known_conditions:
        if re.search(rf"\b{re.escape(cond)}\b", text, re.IGNORECASE):
            add_entity("condition", cond, "Documented in text", "", "", 0.87)

    # Allergies
    for m in re.finditer(r"allerg(?:y|ies|ic\s+to)\s*[:\-]\s*([^\n\.]+)", text, re.IGNORECASE):
        raw_val = m.group(1).strip()
        if raw_val and "none" not in raw_val.lower() and "nkda" not in raw_val.lower():
            add_entity("allergy", "Documented Allergy", raw_val, "", "", 0.90)

    # Diagnostic Test Names
    test_keywords = [
        "Complete Blood Count", "CBC", "Lipid Panel", "Comprehensive Metabolic Panel",
        "HbA1c", "Electrocardiogram", "ECG", "Chest X-Ray", "MRI", "CT Scan",
        "Thyroid Function Test", "Renal Function Test", "Liver Function Test",
    ]
    for kw in test_keywords:
        if re.search(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE):
            add_entity("test_name", kw, "Referenced", "", "", 0.86)

    # Dates
    for m in re.finditer(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b", text):
        add_entity("date", "Document Date", m.group(1), "", "", 0.85)
        break

    # Hospital / Lab names
    for m in re.finditer(
        r"([A-Z][A-Za-z0-9&'\- ]{2,45}(?:Hospital|Medical Center|Clinic|Diagnostics|Laboratory|Labs|Heart Institute))",
        text,
    ):
        add_entity("hospital", "Facility", m.group(1).strip(), "", "", 0.86)
        break

    return entities


def chunk_text(text: str, chunk_size: int = 380, overlap: int = 70) -> List[str]:
    cleaned = clean_medical_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        if end < len(cleaned):
            newline_pos = cleaned.rfind("\n", start + chunk_size // 2, end)
            period_pos = cleaned.rfind(". ", start + chunk_size // 2, end)
            split_pos = max(newline_pos, period_pos)
            if split_pos > start + 50:
                end = split_pos + 1
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks


def compute_embedding(text: str) -> List[float]:
    if not text.strip():
        return [0.0] * 256
    vec = _VECTORIZER.transform([text]).toarray()[0]
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return [round(float(x), 6) for x in vec]


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def _call_external_llm(system_prompt: str, user_prompt: str) -> Optional[str]:
    provider = (settings.LLM_PROVIDER or "deterministic").lower().strip()
    api_key = (settings.LLM_API_KEY or "").strip()
    if provider == "deterministic" or not api_key:
        return None

    try:
        if provider == "openai":
            model = settings.LLM_MODEL or "gpt-4o-mini"
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                },
                timeout=20.0,
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"]
        elif provider == "gemini":
            model = settings.LLM_MODEL or "gemini-2.0-flash"
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                json={
                    "contents": [
                        {"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
                    ]
                },
                timeout=20.0,
            )
            if resp.status_code == 200:
                candidates = resp.json().get("candidates", [])
                if candidates:
                    return candidates[0]["content"]["parts"][0]["text"]
    except Exception:
        return None
    return None


def generate_ai_summary(
    record_title: str,
    category: str,
    record_date: str,
    hospital_or_lab: str,
    raw_text: str,
    entities: List[Dict[str, Any]],
    patient_history_note: str = "",
) -> Dict[str, Any]:
    """
    Generate structured clinical summary + simplified patient-friendly explanation.
    Strictly grounded in extracted document content and entities.
    """
    measurements = [
        f"{e['entity_name']}: {e['entity_value']} {e.get('unit', '')}".strip()
        + (f" (Ref: {e['reference_range']})" if e.get("reference_range") else "")
        for e in entities
        if e["entity_type"] in {"measurement", "test_result"}
    ]
    meds = [
        f"{e['entity_name']} {e['entity_value']}".strip()
        for e in entities
        if e["entity_type"] == "medication"
    ]
    conditions = [
        e["entity_name"] for e in entities if e["entity_type"] == "condition"
    ]
    allergies = [
        e["entity_value"] or e["entity_name"]
        for e in entities
        if e["entity_type"] == "allergy"
    ]

    # Try external LLM if explicitly configured
    llm_answer = _call_external_llm(
        "You are MediTrace Clinical Intelligence Assistant. Summarize the provided medical record accurately without inventing any facts. Include a patient-friendly explanation.",
        f"Title: {record_title}\nCategory: {category}\nDate: {record_date}\nFacility: {hospital_or_lab}\n\nExtracted Text:\n{raw_text[:3000]}",
    )

    lines = [ln.strip() for ln in (raw_text or "").splitlines() if len(ln.strip()) > 12]
    key_findings: List[str] = []
    for ln in lines:
        low = ln.lower()
        if any(
            kw in low
            for kw in (
                "impression",
                "finding",
                "elevated",
                "normal",
                "diagnosis",
                "assessment",
                "recommendation",
                "plan",
                "result",
                "note",
                "rhythm",
                "borderline",
            )
        ):
            key_findings.append(ln[:220])
        if len(key_findings) >= 5:
            break

    if not key_findings:
        key_findings = [ln[:200] for ln in lines[:3]] or [
            "Document stored and indexed. No structured diagnostic findings detected in plain text."
        ]

    if llm_answer:
        overview = llm_answer[:900]
        model_used = f"{settings.LLM_PROVIDER}:{settings.LLM_MODEL or 'configured'}"
        is_demo = False
    else:
        facility_part = f" from {hospital_or_lab}" if hospital_or_lab else ""
        overview = (
            f"Summary of '{record_title}' ({category.replace('_', ' ')}, dated {record_date}{facility_part}). "
        )
        if measurements:
            overview += f"Recorded {len(measurements)} numeric measurement(s)/lab result(s). "
        if meds:
            overview += f"References {len(meds)} medication(s): {', '.join(meds[:4])}. "
        if conditions:
            overview += f"Documented clinical terms include: {', '.join(conditions[:4])}."
        if not measurements and not meds and not conditions:
            overview += "Text has been indexed for search and clinical review."
        model_used = "MediTrace-NLP-Deterministic-v1 (Local Demo Mode)"
        is_demo = True

    review_notes_parts = []
    if any("elevated" in f.lower() or "high" in f.lower() or "borderline" in f.lower() for f in key_findings):
        review_notes_parts.append(
            "One or more findings in the text mention elevated or borderline values; clinician correlation is recommended."
        )
    if allergies:
        review_notes_parts.append(f"Allergy note detected: {', '.join(allergies)}.")
    if not review_notes_parts:
        review_notes_parts.append(
            "Verify OCR-extracted values against the original document image/PDF before updating active treatment plans."
        )

    # Simplified patient-friendly explanation
    patient_parts = [
        f"This document is your {category.replace('_', ' ')} recorded on {record_date}"
        + (f" at {hospital_or_lab}." if hospital_or_lab else ".")
    ]
    if measurements:
        patient_parts.append(
            "Key numbers listed in this report: " + "; ".join(measurements[:5]) + "."
        )
    if meds:
        patient_parts.append(
            "Medications mentioned in this document: " + ", ".join(meds[:5]) + "."
        )
    patient_parts.append(
        "Please discuss these results with your doctor so they can interpret them alongside your full health history."
    )

    return {
        "overview": overview.strip(),
        "key_findings": key_findings,
        "recorded_measurements": measurements,
        "historical_context": patient_history_note
        or "Linked to the patient's chronological MediTrace timeline for longitudinal comparison.",
        "professional_review_notes": " ".join(review_notes_parts),
        "patient_friendly_explanation": " ".join(patient_parts),
        "model_used": model_used,
        "is_demo_mode": is_demo,
        "disclaimer": (
            "AI-generated summary for clinical support and patient comprehension only. "
            "Not a medical diagnosis. Always verify with a qualified healthcare professional."
        ),
    }


def retrieve_relevant_chunks(
    question: str,
    chunk_rows: List[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    if not chunk_rows or not question.strip():
        return []

    q_vec = compute_embedding(question)
    q_tokens = set(re.findall(r"[a-z0-9]{3,}", question.lower()))

    scored: List[Dict[str, Any]] = []
    for row in chunk_rows:
        emb = row.get("embedding") or []
        sim = cosine_similarity(q_vec, emb)
        c_tokens = set(re.findall(r"[a-z0-9]{3,}", row["chunk_text"].lower()))
        overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1)
        combined = 0.65 * sim + 0.35 * overlap
        if combined > 0.05:
            scored.append({**row, "score": round(float(combined), 4)})

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def generate_rag_answer(
    question: str,
    user_role: str,
    retrieved_chunks: List[Dict[str, Any]],
    structured_context: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Generate a grounded RAG answer strictly from retrieved patient chunks and
    structured measurements/prescriptions. Never fabricates missing information.
    """
    if not retrieved_chunks and not structured_context.get("measurements") and not structured_context.get("prescriptions"):
        return {
            "answer": (
                "I could not find relevant information in the currently available medical records for this patient. "
                "Please upload or share the relevant report before asking about it."
            ),
            "sources": [],
            "model_used": "MediTrace-RAG-Deterministic-v1 (Demo Mode)",
            "is_demo_mode": True,
            "disclaimer": "Responses are grounded strictly in accessible records and require clinician verification.",
        }

    # Build source references deduplicated by record_id while preserving highest score
    sources_map: Dict[int, Dict[str, Any]] = {}
    for ch in retrieved_chunks:
        rid = ch["record_id"]
        if rid not in sources_map or ch["score"] > sources_map[rid]["score"]:
            sources_map[rid] = {
                "record_id": rid,
                "title": ch["record_title"],
                "category": ch["record_category"],
                "record_date": ch["record_date"],
                "hospital_or_lab": ch.get("hospital_or_lab", ""),
                "excerpt": ch["chunk_text"][:220] + ("..." if len(ch["chunk_text"]) > 220 else ""),
                "score": ch["score"],
            }
    sources = sorted(sources_map.values(), key=lambda x: x["score"], reverse=True)

    context_blocks = "\n\n".join(
        [
            f"[Source: {c['record_title']} ({c['record_date']})]\n{c['chunk_text']}"
            for c in retrieved_chunks
        ]
    )

    llm_reply = _call_external_llm(
        (
            "You are MediTrace RAG Medical Record Assistant. Answer ONLY using the provided patient record excerpts "
            "and structured data. Do not diagnose or invent missing facts. If information is missing, state that clearly. "
            f"Tailor tone for a {user_role}."
        ),
        f"Question: {question}\n\nRetrieved Context:\n{context_blocks}\n\nStructured Snapshot:\n{json.dumps(structured_context, default=str)[:1800]}",
    )

    if llm_reply:
        return {
            "answer": llm_reply,
            "sources": sources,
            "model_used": f"{settings.LLM_PROVIDER}:{settings.LLM_MODEL or 'configured'}",
            "is_demo_mode": False,
            "disclaimer": "AI-assisted record synthesis. Always verify with a qualified healthcare professional.",
        }

    # Deterministic grounded RAG synthesis
    q_low = question.lower()
    sections: List[str] = []

    if any(k in q_low for k in ["medication", "medicine", "drug", "prescription", "tablet", "taking"]):
        rx_list = structured_context.get("prescriptions", [])
        if rx_list:
            rx_lines = [
                f"- **{rx['medication_name']}** {rx['dosage']} — {rx['frequency']} (Prescribed {rx['prescribed_date']}, Status: {rx['status']})"
                for rx in rx_list
            ]
            sections.append("**Recorded Medications:**\n" + "\n".join(rx_lines))
        else:
            sections.append("No active or historical prescriptions are currently stored in the structured medication list.")

    if any(k in q_low for k in ["blood pressure", "bp", "heart rate", "glucose", "sugar", "vital", "measurement", "trend", "change"]):
        ms_list = structured_context.get("measurements", [])
        if ms_list:
            ms_lines = []
            for m in ms_list[:8]:
                val = (
                    f"{int(m['systolic'])}/{int(m['diastolic'])}"
                    if m.get("systolic") is not None and m.get("diastolic") is not None
                    else f"{m.get('value')}"
                )
                ms_lines.append(
                    f"- **{m['measurement_type'].replace('_', ' ').title()}**: {val} {m['unit']} (Recorded: {m['recorded_at']})"
                )
            sections.append("**Recorded Health Measurements:**\n" + "\n".join(ms_lines))
        else:
            sections.append("No numeric health measurements are recorded yet.")

    if retrieved_chunks:
        findings = []
        for idx, ch in enumerate(retrieved_chunks[:3], start=1):
            snippet = " ".join(ch["chunk_text"].splitlines())[:240]
            findings.append(
                f"{idx}. **{ch['record_title']}** ({ch['record_date']}): \"{snippet}\""
            )
        heading = (
            "**Plain-Language Explanation Based on Your Records:**"
            if user_role == "patient"
            else "**Relevant Clinical Excerpts from Patient Records:**"
        )
        sections.append(heading + "\n" + "\n".join(findings))
    elif not sections:
        sections.append(
            "Information answering that specific question was not found in the uploaded medical documents for this patient."
        )

    if user_role == "patient" and any(k in q_low for k in ["mean", "explain", "simple", "term"]):
        sections.append(
            "**Simple Guidance:** Reference ranges in lab reports help your doctor see whether numbers are within typical healthy limits. "
            "Always confirm what these numbers mean for your personal health with your physician."
        )

    answer_text = "\n\n".join(sections)
    return {
        "answer": answer_text,
        "sources": sources,
        "model_used": "MediTrace-RAG-Deterministic-v1 (Local Demo Mode)",
        "is_demo_mode": True,
        "disclaimer": (
            "Response synthesized strictly from authorized MediTrace records in Demo Mode. "
            "Not a medical diagnosis; consult a qualified healthcare professional."
        ),
    }

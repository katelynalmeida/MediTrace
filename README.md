# MediTrace — Multimodal AI-Powered Medical Record Intelligence & Clinical Decision Support System

**MediTrace** is a full-stack healthcare technology platform built with **React + Vite**, **FastAPI**, **SQLAlchemy (SQLite / PostgreSQL-compatible)**, and a modular **OCR + Clinical NLP + Vector RAG** intelligence pipeline.

> **Clinical Safety Notice:** MediTrace is a clinical decision support and medical information organization platform. It does not independently diagnose diseases, prescribe medications, or replace licensed medical judgment. All AI summaries and RAG answers require verification by a qualified healthcare professional.

---

## Key Features

- **Role-Based Portals (Doctor & Patient):** Separate dashboards, workflows, and permissions for clinicians and patients.
- **Multimodal Medical Record Management:** Supports structured vitals, unstructured PDFs/notes, medical images (X-ray, ECG, scanned prescriptions), and CSV/JSON telemetry signals.
- **Smart Camera Scanner & Enhancement Studio:** Browser `getUserMedia` live preview, front/rear camera switching, torch control (when hardware-supported), boundary guide + scanning animation, file-upload fallback, manual crop presets, 90° rotation, brightness/contrast/grayscale/sharpen controls, before/after comparison, and editable OCR verification.
- **OCR, NLP & RAG Pipeline:**
  - Text extraction via `pypdf`, `pytesseract` (when Tesseract is installed), and native macOS Vision OCR fallback.
  - Deterministic clinical NLP extraction for vitals, lab metrics, medications, conditions, allergies, dates, and facilities.
  - Chunking + L2-normalized vector embeddings stored in `document_embeddings` for patient-authorized cosine-similarity Retrieval-Augmented Generation (RAG) with clickable source citations.
  - Configurable LLM provider (`deterministic` zero-cost demo mode by default, or `openai` / `gemini` via `.env`).
- **Chronological Health Timeline & Document Viewer:** Interactive timeline with filters and split-pane viewer with zoom, rotation, image adjustments, extracted entities, and AI summary tabs.
- **Longitudinal Health Analytics:** Recharts visualizations for Blood Pressure, Heart Rate, Blood Glucose, and record distribution, clearly distinguishing sample demonstration data from newly recorded entries.
- **Consent-Based Sharing & Audit Trail:** Patients grant or revoke doctor access per clinician, receive access notifications, and maintain a security audit log.

---

## Project Structure

```
MediTrace/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, lifespan DB init & seeding
│   │   ├── config.py            # Environment & storage configuration
│   │   ├── database.py          # SQLAlchemy engine & session dependency
│   │   ├── models.py            # 14 relational entities (Users, Patients, Doctors, Records, etc.)
│   │   ├── auth.py              # bcrypt hashing, JWT auth, RBAC & consent enforcement
│   │   ├── schemas.py           # Pydantic request validation schemas
│   │   ├── serializers.py       # Shared response serializers & notification helper
│   │   ├── ai_pipeline.py       # OCR, NLP entity extraction, embeddings, RAG & summarization
│   │   ├── seed.py              # Synthetic demo users, records, ECG/X-ray images & vitals
│   │   └── routers/             # Modular API routers (auth, patients, records, ai, clinical)
│   ├── tests/
│   │   └── test_meditrace.py    # End-to-end API & RBAC integration tests
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── api/client.js        # API client & authenticated file URL helper
    │   ├── context/AuthContext.jsx
    │   ├── components/          # Layout, MediTraceLogo, DocumentViewerModal, ToastContainer
    │   └── pages/               # Landing, Auth, Dashboard, Patients, Records, Scanner, Timeline, Assistant, Analytics, Notifications, Settings
    ├── package.json
    └── vite.config.js
```

---

## Local Setup & Run Instructions

### 1. Backend Setup (Python 3.12+)

> Note: On this macOS host, the virtual environment was created with Python 3.13 (`/usr/local/bin/python3`) because Homebrew's `python@3.12` bottle has a `libexpat` symbol mismatch (`_XML_SetAllocTrackerActivationThreshold`) on macOS 26.2. All backend dependencies and code are fully compatible with Python 3.12 and 3.13.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Backend API docs will be available at `http://127.0.0.1:8000/docs`.

### 2. Frontend Setup (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

### 3. Run Automated Tests

```bash
cd backend
./.venv/bin/pytest -v
```

---

## Synthetic Demonstration Credentials

All seeded records use purely fictional demonstration data:

| Role | Name | Email | Password | Code |
| :--- | :--- | :--- | :--- | :--- |
| **Doctor** | Dr. Ananya Sharma | `dr.sharma@meditrace.demo` | `Doctor@123` | `MT-DR-101` |
| **Doctor** | Dr. Vikram Patel | `dr.patel@meditrace.demo` | `Doctor@123` | `MT-DR-102` |
| **Patient** | Arjun Mehta | `arjun.mehta@meditrace.demo` | `Patient@123` | `MT-PT-1001` |
| **Patient** | Priya Nair | `priya.nair@meditrace.demo` | `Patient@123` | `MT-PT-1002` |
| **Patient** | Rohan Kapoor | `rohan.kapoor@meditrace.demo` | `Patient@123` | `MT-PT-1003` |

---

## 15-Step Panel Demonstration Flow

1. Open the **MediTrace Landing Page** (`http://localhost:5173`).
2. Click **Launch Doctor Demo Portal** (or sign in as `dr.sharma@meditrace.demo`).
3. Inspect the **Doctor Dashboard** KPIs, upcoming appointments, and recent uploads.
4. Open **Patients** and select **Arjun Mehta (`MT-PT-1001`)**.
5. View his **Health Timeline** chronologically and filter by category or hospital.
6. Open an existing **Metabolic, Lipid & HbA1c Panel** or **12-Lead ECG** in the **Document Viewer** (test zoom, rotation, contrast/grayscale).
7. Navigate to **Camera Scanner** (or **Medical Records** upload).
8. Capture a document via live camera (or upload photo fallback), apply crop/contrast/grayscale enhancements, and run **Confirm Scan & Run OCR Extraction**.
9. Inspect and edit the **Extracted OCR Text & Medical Entities**, then click **Save & Mark Verified**.
10. View the **AI-Assisted Summary** with clinical disclaimer.
11. Open **AI Medical Assistant** and ask a question about the patient's medications or blood pressure.
12. Click a **Cited Source Record** under the RAG response to inspect the source document.
13. Sign out and click **Launch Patient Demo Portal** (Arjun Mehta).
14. Review the **Patient Dashboard** vitals and **Simple Explanation for You** cards.
15. Open **Settings & Sharing**, grant consent to **Dr. Vikram Patel (`MT-DR-102`)**, and demonstrate 1-click **Revoke Access**.

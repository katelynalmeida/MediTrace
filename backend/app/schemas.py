from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=255)
    role: str = Field(..., pattern="^(doctor|patient)$")
    phone: str = ""
    # Doctor optional fields
    specialization: str = "Internal Medicine"
    hospital_name: str = "MediTrace Clinical Center"
    department: str = "General Medicine"
    license_number: str = ""
    experience_years: int = 5
    # Patient optional fields
    date_of_birth: str = ""
    age: int = 30
    gender: str = "Unspecified"
    blood_group: str = "O+"


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    # Doctor fields
    specialization: Optional[str] = None
    hospital_name: Optional[str] = None
    department: Optional[str] = None
    bio: Optional[str] = None
    # Patient fields
    age: Optional[int] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    allergies: Optional[List[str]] = None
    chronic_conditions: Optional[List[str]] = None
    emergency_contact: Optional[str] = None
    address: Optional[str] = None


# --- Patients ---
class PatientCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2)
    email: str = Field(..., min_length=4)
    password: str = Field(default="Patient@123", min_length=6)
    phone: str = ""
    date_of_birth: str = ""
    age: int = 35
    gender: str = "Unspecified"
    blood_group: str = "O+"
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    allergies: List[str] = []
    chronic_conditions: List[str] = []
    emergency_contact: str = ""
    address: str = ""


class PatientUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    allergies: Optional[List[str]] = None
    chronic_conditions: Optional[List[str]] = None
    emergency_contact: Optional[str] = None
    address: Optional[str] = None


# --- Measurements ---
class MeasurementCreateRequest(BaseModel):
    patient_id: int
    measurement_type: str
    systolic: Optional[float] = None
    diastolic: Optional[float] = None
    value: Optional[float] = None
    unit: str = ""
    recorded_at: str
    notes: str = ""
    source: str = "manual"


# --- Clinical Notes & Prescriptions ---
class ClinicalNoteCreateRequest(BaseModel):
    patient_id: int
    record_id: Optional[int] = None
    title: str = Field(..., min_length=2)
    note_type: str = "consultation"
    content: str = Field(..., min_length=2)


class PrescriptionCreateRequest(BaseModel):
    patient_id: int
    record_id: Optional[int] = None
    medication_name: str = Field(..., min_length=2)
    dosage: str = ""
    frequency: str = ""
    duration: str = ""
    prescribed_date: str
    instructions: str = ""
    status: str = "active"


# --- AI ---
class AIExtractRequest(BaseModel):
    record_id: int
    override_text: Optional[str] = None


class EntityVerificationItem(BaseModel):
    id: Optional[int] = None
    entity_type: str
    entity_name: str
    entity_value: str = ""
    unit: str = ""
    reference_range: str = ""
    page_number: int = 1
    verified_by_user: bool = True
    action: str = "confirm"  # confirm | edit | reject


class VerifyExtractedRequest(BaseModel):
    record_id: int
    raw_text: Optional[str] = None
    entities: List[EntityVerificationItem] = []
    review_status: str = "verified"


class LLMLabResult(BaseModel):
    name: str
    value: Optional[str] = None
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    flag: Optional[str] = None
    page: Optional[int] = 1


class LLMVital(BaseModel):
    type: str
    value: Optional[float] = None
    systolic: Optional[float] = None
    diastolic: Optional[float] = None
    unit: Optional[str] = None
    page: Optional[int] = 1


class LLMMedication(BaseModel):
    name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration: Optional[str] = None
    page: Optional[int] = 1


class LLMExtractedReport(BaseModel):
    document_type: Optional[str] = None
    report_date: Optional[str] = None
    facility: Optional[str] = None
    doctor_name: Optional[str] = None
    patient_name_on_report: Optional[str] = None
    lab_results: List[LLMLabResult] = Field(default_factory=list)
    vitals: List[LLMVital] = Field(default_factory=list)
    medications: List[LLMMedication] = Field(default_factory=list)
    diagnoses_mentioned: List[str] = Field(default_factory=list)
    impressions: Optional[str] = None
    advice_text: Optional[str] = None


class AISummarizeRequest(BaseModel):
    record_id: int
    regenerate: bool = False


class AIChatRequest(BaseModel):
    question: str = Field(..., min_length=2)
    patient_id: Optional[int] = None
    top_k: int = 5


# --- Sharing ---
class GrantPermissionRequest(BaseModel):
    doctor_id: Optional[int] = None
    doctor_email: Optional[str] = None
    doctor_code: Optional[str] = None
    scope: str = "full_history"
    notes: str = ""


# --- Records ---
class RecordReviewUpdateRequest(BaseModel):
    review_status: str = Field(..., pattern="^(pending_review|verified|needs_attention)$")
    title: Optional[str] = None
    category: Optional[str] = None
    hospital_or_lab: Optional[str] = None

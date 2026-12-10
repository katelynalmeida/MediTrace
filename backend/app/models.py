from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, index=True)  # "doctor" | "patient"
    phone = Column(String(50), default="")
    avatar_color = Column(String(32), default="#0d9488")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    patient_profile = relationship("Patient", back_populates="user", uselist=False)
    doctor_profile = relationship("Doctor", back_populates="user", uselist=False)


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    patient_code = Column(String(64), unique=True, index=True, nullable=False)
    date_of_birth = Column(String(32), default="")
    age = Column(Integer, default=30)
    gender = Column(String(32), default="Unspecified")
    blood_group = Column(String(16), default="Unknown")
    height_cm = Column(Float, nullable=True)
    weight_kg = Column(Float, nullable=True)
    allergies_json = Column(Text, default="[]")
    chronic_conditions_json = Column(Text, default="[]")
    emergency_contact = Column(String(255), default="")
    address = Column(String(255), default="")
    is_sample_demo = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="patient_profile")
    records = relationship("MedicalRecord", back_populates="patient", cascade="all, delete-orphan")
    measurements = relationship("MedicalMeasurement", back_populates="patient", cascade="all, delete-orphan")
    prescriptions = relationship("Prescription", back_populates="patient", cascade="all, delete-orphan")
    clinical_notes = relationship("ClinicalNote", back_populates="patient", cascade="all, delete-orphan")
    permissions = relationship("RecordPermission", back_populates="patient", cascade="all, delete-orphan")


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    doctor_code = Column(String(64), unique=True, index=True, nullable=False)
    specialization = Column(String(128), default="General Medicine")
    hospital_name = Column(String(255), default="MediTrace Clinical Center")
    department = Column(String(128), default="Internal Medicine")
    license_number = Column(String(128), default="")
    experience_years = Column(Integer, default=5)
    bio = Column(Text, default="")
    contact_phone = Column(String(50), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="doctor_profile")
    clinical_notes = relationship("ClinicalNote", back_populates="doctor")
    permissions = relationship("RecordPermission", back_populates="doctor")


class MedicalRecord(Base):
    __tablename__ = "medical_records"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    uploaded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    record_date = Column(String(32), nullable=False)
    hospital_or_lab = Column(String(255), default="")
    document_type = Column(String(32), default="pdf")  # pdf, image, text, signal
    modality = Column(String(32), default="unstructured")  # structured, unstructured, medical_image, signal
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer, default=0)
    mime_type = Column(String(128), default="application/octet-stream")
    processing_status = Column(String(32), default="queued")  # queued, processing, completed, needs_review, failed
    review_status = Column(String(32), default="pending_review")  # pending_review, verified, needs_attention
    status_message = Column(String(500), default="")
    error_message = Column(Text, default="")
    file_hash = Column(String(64), nullable=True, index=True)
    patient_name_warning = Column(String(500), default="")
    raw_text = Column(Text, default="")
    ocr_confidence = Column(Float, default=0.0)
    ocr_engine = Column(String(64), default="none")
    is_sample_demo = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    patient = relationship("Patient", back_populates="records")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_user_id])
    extracted_entities = relationship("ExtractedEntity", back_populates="record", cascade="all, delete-orphan")
    ai_summary = relationship("AISummary", back_populates="record", uselist=False, cascade="all, delete-orphan")
    embeddings = relationship("DocumentEmbedding", back_populates="record", cascade="all, delete-orphan")
    measurements = relationship("MedicalMeasurement", back_populates="record", cascade="all, delete-orphan")
    prescriptions = relationship("Prescription", back_populates="record", cascade="all, delete-orphan")
    clinical_notes = relationship("ClinicalNote", back_populates="record", cascade="all, delete-orphan")


class MedicalMeasurement(Base):
    __tablename__ = "medical_measurements"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    record_id = Column(Integer, ForeignKey("medical_records.id"), nullable=True)
    measurement_type = Column(String(64), nullable=False, index=True)
    systolic = Column(Float, nullable=True)
    diastolic = Column(Float, nullable=True)
    value = Column(Float, nullable=True)
    unit = Column(String(32), default="")
    source = Column(String(64), default="manual")
    recorded_at = Column(String(32), nullable=False)
    notes = Column(Text, default="")
    is_sample_demo = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    patient = relationship("Patient", back_populates="measurements")
    record = relationship("MedicalRecord", back_populates="measurements")


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=True)
    record_id = Column(Integer, ForeignKey("medical_records.id"), nullable=True)
    medication_name = Column(String(255), nullable=False)
    dosage = Column(String(128), default="")
    frequency = Column(String(128), default="")
    duration = Column(String(128), default="")
    prescribed_date = Column(String(32), nullable=False)
    prescribing_doctor = Column(String(255), default="")
    hospital_name = Column(String(255), default="")
    instructions = Column(Text, default="")
    status = Column(String(32), default="active")
    is_sample_demo = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    patient = relationship("Patient", back_populates="prescriptions")
    record = relationship("MedicalRecord", back_populates="prescriptions")


class ClinicalNote(Base):
    __tablename__ = "clinical_notes"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    record_id = Column(Integer, ForeignKey("medical_records.id"), nullable=True)
    title = Column(String(255), nullable=False)
    note_type = Column(String(64), default="consultation")
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    patient = relationship("Patient", back_populates="clinical_notes")
    doctor = relationship("Doctor", back_populates="clinical_notes")
    record = relationship("MedicalRecord", back_populates="clinical_notes")


class ExtractedEntity(Base):
    __tablename__ = "extracted_entities"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("medical_records.id"), index=True, nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_name = Column(String(255), nullable=False)
    entity_value = Column(String(255), default="")
    unit = Column(String(64), default="")
    reference_range = Column(String(128), default="")
    page_number = Column(Integer, default=1)
    confidence = Column(Float, default=0.85)
    verified_by_user = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    record = relationship("MedicalRecord", back_populates="extracted_entities")


class AISummary(Base):
    __tablename__ = "ai_summaries"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("medical_records.id"), unique=True, nullable=False)
    overview = Column(Text, nullable=False)
    key_findings_json = Column(Text, default="[]")
    recorded_measurements_json = Column(Text, default="[]")
    historical_context = Column(Text, default="")
    professional_review_notes = Column(Text, default="")
    patient_friendly_explanation = Column(Text, default="")
    model_used = Column(String(128), default="MediTrace-NLP-Deterministic-v1")
    is_demo_mode = Column(Boolean, default=True)
    disclaimer = Column(
        Text,
        default="AI-generated summary for informational and clinical support only. Requires verification by a qualified healthcare professional.",
    )
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    record = relationship("MedicalRecord", back_populates="ai_summary")


class DocumentEmbedding(Base):
    __tablename__ = "document_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("medical_records.id"), index=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    chunk_index = Column(Integer, default=0)
    page_number = Column(Integer, default=1)
    chunk_text = Column(Text, nullable=False)
    embedding_json = Column(Text, nullable=False)
    token_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    record = relationship("MedicalRecord", back_populates="embeddings")


class RecordPermission(Base):
    __tablename__ = "record_permissions"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), index=True, nullable=False)
    granted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    scope = Column(String(64), default="full_history")
    status = Column(String(32), default="active")  # active | revoked
    notes = Column(Text, default="")
    granted_at = Column(DateTime(timezone=True), default=utcnow)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    patient = relationship("Patient", back_populates="permissions")
    doctor = relationship("Doctor", back_populates="permissions")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    notification_type = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    related_record_id = Column(Integer, nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    user_role = Column(String(32), default="")
    action = Column(String(128), nullable=False)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), default="")
    patient_id = Column(Integer, nullable=True)
    details = Column(Text, default="")
    ip_address = Column(String(64), default="127.0.0.1")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), index=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    scheduled_at = Column(String(64), nullable=False)
    status = Column(String(32), default="scheduled")
    location = Column(String(255), default="Outpatient Clinic")
    created_at = Column(DateTime(timezone=True), default=utcnow)

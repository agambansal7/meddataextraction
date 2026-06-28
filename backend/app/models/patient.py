"""Patient and Document models for clinical data."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Enum as SQLEnum, JSON, LargeBinary
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class PatientStatus(str, enum.Enum):
    """Patient extraction status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    EXTRACTED = "extracted"
    REVIEW_NEEDED = "review_needed"
    REVIEWED = "reviewed"
    EXPORTED = "exported"


class DocumentType(str, enum.Enum):
    """Clinical document types."""
    CLINICAL_NOTE = "clinical_note"
    DISCHARGE_SUMMARY = "discharge_summary"
    OPERATIVE_NOTE = "operative_note"
    PROGRESS_NOTE = "progress_note"
    CONSULTATION = "consultation"
    LAB_RESULT = "lab_result"
    IMAGING_REPORT = "imaging_report"
    PATHOLOGY_REPORT = "pathology_report"
    PROCEDURE_NOTE = "procedure_note"
    H_AND_P = "history_and_physical"
    OTHER = "other"


class Patient(Base):
    """Patient record for a study."""

    __tablename__ = "patients"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    study_id = Column(UUID(as_uuid=True), ForeignKey("studies.id"), nullable=False)

    # Patient identifiers (stored encrypted in production)
    mrn = Column(String(100))  # Medical Record Number
    fhir_patient_id = Column(String(255))  # FHIR Patient resource ID
    study_id_number = Column(String(100))  # De-identified study ID

    # Demographics (optional, for cohort verification)
    birth_date = Column(DateTime)
    gender = Column(String(20))

    # Status tracking
    status = Column(SQLEnum(PatientStatus), default=PatientStatus.PENDING)
    notes = Column(Text)

    # FHIR metadata
    fhir_data = Column(JSON)  # Cached structured FHIR data

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    study = relationship("Study", back_populates="patients")
    documents = relationship("PatientDocument", back_populates="patient", cascade="all, delete-orphan")
    extractions = relationship("Extraction", back_populates="patient", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Patient {self.study_id_number or self.mrn}>"


class PatientDocument(Base):
    """Clinical document associated with a patient."""

    __tablename__ = "patient_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id"), nullable=False)

    # Document metadata
    document_type = Column(SQLEnum(DocumentType), default=DocumentType.CLINICAL_NOTE)
    title = Column(String(500))
    document_date = Column(DateTime)
    author = Column(String(255))
    department = Column(String(255))

    # Content
    content_text = Column(Text)  # Extracted text content
    content_raw = Column(LargeBinary)  # Original file (PDF, etc.)
    content_format = Column(String(50))  # pdf, txt, ccda, fhir

    # FHIR reference
    fhir_document_reference_id = Column(String(255))

    # Processing status
    is_processed = Column(String(50), default="pending")  # pending, processing, completed, failed
    processing_error = Column(Text)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    patient = relationship("Patient", back_populates="documents")

    def __repr__(self):
        return f"<PatientDocument {self.document_type.value}: {self.title}>"

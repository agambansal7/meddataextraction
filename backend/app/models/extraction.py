"""Extraction models for tracking data extraction results."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Float, Boolean, ForeignKey, Enum as SQLEnum, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class ExtractionStatus(str, enum.Enum):
    """Extraction job status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    REVIEW_NEEDED = "review_needed"


class ReviewDecision(str, enum.Enum):
    """Review decision types."""
    APPROVED = "approved"
    CORRECTED = "corrected"
    REJECTED = "rejected"


class Extraction(Base):
    """Extraction job for a patient."""

    __tablename__ = "extractions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id"), nullable=False)

    # Status tracking
    status = Column(SQLEnum(ExtractionStatus), default=ExtractionStatus.PENDING)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)

    # Quality metrics
    overall_confidence = Column(Float)
    variables_extracted = Column(JSON)  # Count by status
    error_message = Column(Text)

    # Processing metadata
    model_used = Column(String(100))  # e.g., "claude-3-sonnet-20240229"
    tokens_used = Column(JSON)  # {"input": x, "output": y}
    processing_time_ms = Column(Float)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    patient = relationship("Patient", back_populates="extractions")
    values = relationship("ExtractionValue", back_populates="extraction", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Extraction {self.id} - {self.status.value}>"


class ExtractionValue(Base):
    """Individual extracted value for a variable."""

    __tablename__ = "extraction_values"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    extraction_id = Column(UUID(as_uuid=True), ForeignKey("extractions.id"), nullable=False)
    variable_id = Column(UUID(as_uuid=True), ForeignKey("variables.id"), nullable=False)

    # Extracted value
    value = Column(Text)  # The extracted value as string
    value_normalized = Column(Text)  # Normalized/cleaned value
    value_coded = Column(JSON)  # For coded values (ICD, SNOMED, etc.)

    # Confidence and evidence
    confidence = Column(Float)  # 0.0 to 1.0
    evidence_text = Column(Text)  # Source text that supports this value
    evidence_location = Column(JSON)  # Document ID, page, position

    # Validation
    is_valid = Column(Boolean)  # Passes validation rules
    validation_errors = Column(JSON)  # List of validation issues

    # Review status
    needs_review = Column(Boolean, default=False)
    is_reviewed = Column(Boolean, default=False)
    reviewed_value = Column(Text)  # Corrected value if any

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    extraction = relationship("Extraction", back_populates="values")
    variable = relationship("Variable", back_populates="extraction_values")
    reviews = relationship("ExtractionReview", back_populates="extraction_value", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ExtractionValue {self.variable_id}: {self.value}>"


class ExtractionReview(Base):
    """Review record for an extraction value."""

    __tablename__ = "extraction_reviews"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    extraction_value_id = Column(UUID(as_uuid=True), ForeignKey("extraction_values.id"), nullable=False)
    reviewer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # Review details
    decision = Column(SQLEnum(ReviewDecision), nullable=False)
    original_value = Column(Text)
    corrected_value = Column(Text)
    review_notes = Column(Text)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    extraction_value = relationship("ExtractionValue", back_populates="reviews")
    reviewer = relationship("User", back_populates="reviews")

    def __repr__(self):
        return f"<ExtractionReview {self.decision.value}>"

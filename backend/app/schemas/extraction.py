"""Schemas for Extraction operations."""
from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field

from app.models.extraction import ExtractionStatus, ReviewDecision


class ExtractionRequest(BaseModel):
    """Request to start extraction for patients."""
    patient_ids: List[UUID] = Field(..., min_length=1)
    variable_ids: Optional[List[UUID]] = None  # None means all variables
    force_reextract: bool = False


class ExtractionValueResponse(BaseModel):
    """Response for a single extracted value."""
    id: UUID
    variable_id: UUID
    variable_name: str
    value: Optional[str]
    value_normalized: Optional[str]
    confidence: Optional[float]
    evidence_text: Optional[str]
    evidence_location: Optional[Dict[str, Any]]
    is_valid: Optional[bool]
    validation_errors: Optional[List[str]]
    needs_review: bool
    is_reviewed: bool
    reviewed_value: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ExtractionResponse(BaseModel):
    """Response for an extraction job."""
    id: UUID
    patient_id: UUID
    status: ExtractionStatus
    overall_confidence: Optional[float]
    variables_extracted: Optional[Dict[str, int]]
    error_message: Optional[str]
    model_used: Optional[str]
    tokens_used: Optional[Dict[str, int]]
    processing_time_ms: Optional[float]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime
    values: List[ExtractionValueResponse] = []

    class Config:
        from_attributes = True


class ReviewRequest(BaseModel):
    """Request to review an extraction value."""
    decision: ReviewDecision
    corrected_value: Optional[str] = None
    review_notes: Optional[str] = None


class BulkExtractionRequest(BaseModel):
    """Request for bulk extraction."""
    study_id: UUID
    patient_filter: Optional[Dict[str, Any]] = None  # Filter criteria
    variable_ids: Optional[List[UUID]] = None
    batch_size: int = Field(default=10, ge=1, le=100)


class ExtractionProgressResponse(BaseModel):
    """Response for extraction progress."""
    total_patients: int
    completed: int
    in_progress: int
    failed: int
    pending: int
    estimated_completion: Optional[datetime]

"""Extraction API endpoints."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.models.study import Study
from app.models.patient import Patient
from app.models.extraction import Extraction, ExtractionValue, ExtractionStatus, ExtractionReview, ReviewDecision
from app.services.extraction.engine import ExtractionEngine
from app.schemas.extraction import (
    ExtractionRequest,
    ExtractionResponse,
    ExtractionValueResponse,
    ReviewRequest,
)

router = APIRouter()


class ExtractionJobResponse(BaseModel):
    """Response for extraction job."""
    job_id: str
    status: str
    message: str
    patient_count: int


@router.post("/start", response_model=ExtractionJobResponse)
async def start_extraction(
    request: ExtractionRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Start extraction for specified patients.

    This is an async operation - extractions run in the background.
    """
    # Verify patient access
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id.in_(request.patient_ids))
    )
    patients = result.scalars().all()

    # Filter to patients user owns
    valid_patients = [
        p for p in patients
        if p.study.owner_id == current_user.id
    ]

    if not valid_patients:
        raise HTTPException(status_code=404, detail="No valid patients found")

    # Create extraction engine
    engine = ExtractionEngine(db)

    # Queue extractions in background
    async def run_extractions():
        for patient in valid_patients:
            try:
                await engine.extract_patient(
                    patient.id,
                    request.variable_ids,
                    request.force_reextract,
                )
            except Exception as e:
                # Log error but continue with other patients
                import structlog
                logger = structlog.get_logger()
                logger.error("Extraction failed", patient_id=patient.id, error=str(e))

    background_tasks.add_task(run_extractions)

    return ExtractionJobResponse(
        job_id="background",
        status="started",
        message=f"Extraction started for {len(valid_patients)} patients",
        patient_count=len(valid_patients),
    )


@router.post("/extract-single/{patient_id}", response_model=ExtractionResponse)
async def extract_single_patient(
    patient_id: UUID,
    variable_ids: Optional[List[UUID]] = None,
    force_reextract: bool = False,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Run extraction for a single patient synchronously.

    Returns the extraction results immediately.
    """
    # Verify patient access
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Run extraction
    engine = ExtractionEngine(db)
    extraction = await engine.extract_patient(
        patient_id,
        variable_ids,
        force_reextract,
    )

    # Load values
    result = await db.execute(
        select(Extraction)
        .options(selectinload(Extraction.values).selectinload(ExtractionValue.variable))
        .where(Extraction.id == extraction.id)
    )
    extraction = result.scalar_one()

    return _extraction_to_response(extraction)


@router.get("/{extraction_id}", response_model=ExtractionResponse)
async def get_extraction(
    extraction_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get extraction by ID."""
    result = await db.execute(
        select(Extraction)
        .options(
            selectinload(Extraction.values).selectinload(ExtractionValue.variable),
            selectinload(Extraction.patient).selectinload(Patient.study),
        )
        .where(Extraction.id == extraction_id)
    )
    extraction = result.scalar_one_or_none()

    if not extraction or extraction.patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Extraction not found")

    return _extraction_to_response(extraction)


@router.get("/patient/{patient_id}", response_model=List[ExtractionResponse])
async def get_patient_extractions(
    patient_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all extractions for a patient."""
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    result = await db.execute(
        select(Extraction)
        .options(selectinload(Extraction.values).selectinload(ExtractionValue.variable))
        .where(Extraction.patient_id == patient_id)
        .order_by(Extraction.created_at.desc())
    )
    extractions = result.scalars().all()

    return [_extraction_to_response(e) for e in extractions]


@router.get("/study/{study_id}/status")
async def get_study_extraction_status(
    study_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get extraction status summary for a study."""
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    # Get patient counts by status
    result = await db.execute(
        select(Patient)
        .where(Patient.study_id == study_id)
    )
    patients = result.scalars().all()

    status_counts = {}
    for p in patients:
        status_counts[p.status.value] = status_counts.get(p.status.value, 0) + 1

    # Get extraction metrics
    result = await db.execute(
        select(Extraction)
        .options(selectinload(Extraction.patient))
        .where(Extraction.patient.has(study_id=study_id))
    )
    extractions = result.scalars().all()

    completed = sum(1 for e in extractions if e.status == ExtractionStatus.COMPLETED)
    avg_confidence = None
    if extractions:
        confidences = [e.overall_confidence for e in extractions if e.overall_confidence]
        if confidences:
            avg_confidence = sum(confidences) / len(confidences)

    return {
        "total_patients": len(patients),
        "patient_status": status_counts,
        "extractions_completed": completed,
        "average_confidence": avg_confidence,
    }


# Review endpoints

@router.post("/values/{value_id}/review")
async def review_extraction_value(
    value_id: UUID,
    review: ReviewRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit a review for an extraction value."""
    result = await db.execute(
        select(ExtractionValue)
        .options(
            selectinload(ExtractionValue.extraction)
            .selectinload(Extraction.patient)
            .selectinload(Patient.study)
        )
        .where(ExtractionValue.id == value_id)
    )
    value = result.scalar_one_or_none()

    if not value or value.extraction.patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Extraction value not found")

    # Create review record
    review_record = ExtractionReview(
        extraction_value_id=value_id,
        reviewer_id=current_user.id,
        decision=review.decision,
        original_value=value.value,
        corrected_value=review.corrected_value,
        review_notes=review.review_notes,
    )
    db.add(review_record)

    # Update value
    value.is_reviewed = True
    value.needs_review = False
    if review.decision == ReviewDecision.CORRECTED and review.corrected_value:
        value.reviewed_value = review.corrected_value

    await db.commit()

    return {"status": "reviewed", "value_id": str(value_id)}


@router.get("/study/{study_id}/needs-review")
async def get_values_needing_review(
    study_id: UUID,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get extraction values that need review for a study."""
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    result = await db.execute(
        select(ExtractionValue)
        .options(
            selectinload(ExtractionValue.variable),
            selectinload(ExtractionValue.extraction).selectinload(Extraction.patient),
        )
        .where(
            ExtractionValue.needs_review == True,
            ExtractionValue.extraction.has(
                Extraction.patient.has(study_id=study_id)
            ),
        )
        .limit(limit)
    )
    values = result.scalars().all()

    return [
        {
            "id": str(v.id),
            "patient_id": str(v.extraction.patient_id),
            "patient_study_id": v.extraction.patient.study_id_number,
            "variable_name": v.variable.name,
            "variable_display_name": v.variable.display_name,
            "value": v.value,
            "confidence": v.confidence,
            "evidence_text": v.evidence_text,
            "validation_errors": v.validation_errors,
        }
        for v in values
    ]


def _extraction_to_response(extraction: Extraction) -> ExtractionResponse:
    """Convert Extraction model to response schema."""
    values = []
    for v in extraction.values:
        values.append(ExtractionValueResponse(
            id=v.id,
            variable_id=v.variable_id,
            variable_name=v.variable.name if v.variable else "unknown",
            value=v.value,
            value_normalized=v.value_normalized,
            confidence=v.confidence,
            evidence_text=v.evidence_text,
            evidence_location=v.evidence_location,
            is_valid=v.is_valid,
            validation_errors=v.validation_errors,
            needs_review=v.needs_review,
            is_reviewed=v.is_reviewed,
            reviewed_value=v.reviewed_value,
            created_at=v.created_at,
        ))

    return ExtractionResponse(
        id=extraction.id,
        patient_id=extraction.patient_id,
        status=extraction.status,
        overall_confidence=extraction.overall_confidence,
        variables_extracted=extraction.variables_extracted,
        error_message=extraction.error_message,
        model_used=extraction.model_used,
        tokens_used=extraction.tokens_used,
        processing_time_ms=extraction.processing_time_ms,
        started_at=extraction.started_at,
        completed_at=extraction.completed_at,
        created_at=extraction.created_at,
        values=values,
    )

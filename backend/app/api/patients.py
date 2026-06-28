"""Patient management API endpoints."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.models.study import Study
from app.models.patient import Patient, PatientDocument, PatientStatus, DocumentType

router = APIRouter()


class PatientCreate(BaseModel):
    """Schema for creating a patient."""
    study_id: UUID
    mrn: Optional[str] = None
    study_id_number: Optional[str] = None
    fhir_patient_id: Optional[str] = None


class PatientResponse(BaseModel):
    """Schema for patient response."""
    id: UUID
    study_id: UUID
    mrn: Optional[str]
    study_id_number: Optional[str]
    fhir_patient_id: Optional[str]
    status: PatientStatus
    document_count: int = 0

    class Config:
        from_attributes = True


class DocumentResponse(BaseModel):
    """Schema for document response."""
    id: UUID
    document_type: DocumentType
    title: Optional[str]
    document_date: Optional[str]
    content_preview: Optional[str]
    is_processed: str

    class Config:
        from_attributes = True


@router.get("/", response_model=List[PatientResponse])
async def list_patients(
    study_id: UUID,
    status_filter: Optional[PatientStatus] = None,
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List patients for a study."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    query = select(Patient).where(Patient.study_id == study_id)
    if status_filter:
        query = query.where(Patient.status == status_filter)

    query = query.options(selectinload(Patient.documents)).offset(skip).limit(limit)
    result = await db.execute(query)
    patients = result.scalars().all()

    return [
        PatientResponse(
            id=p.id,
            study_id=p.study_id,
            mrn=p.mrn,
            study_id_number=p.study_id_number,
            fhir_patient_id=p.fhir_patient_id,
            status=p.status,
            document_count=len(p.documents),
        )
        for p in patients
    ]


@router.post("/", response_model=PatientResponse, status_code=201)
async def create_patient(
    patient_data: PatientCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new patient."""
    # Verify study access
    result = await db.execute(
        select(Study).where(
            Study.id == patient_data.study_id,
            Study.owner_id == current_user.id
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    patient = Patient(**patient_data.model_dump())
    db.add(patient)
    await db.commit()
    await db.refresh(patient)

    return PatientResponse(
        id=patient.id,
        study_id=patient.study_id,
        mrn=patient.mrn,
        study_id_number=patient.study_id_number,
        fhir_patient_id=patient.fhir_patient_id,
        status=patient.status,
        document_count=0,
    )


@router.post("/bulk", response_model=List[PatientResponse], status_code=201)
async def create_patients_bulk(
    study_id: UUID,
    patients_data: List[PatientCreate],
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create multiple patients at once."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    patients = []
    for p_data in patients_data:
        patient = Patient(**p_data.model_dump(), study_id=study_id)
        db.add(patient)
        patients.append(patient)

    await db.commit()

    for p in patients:
        await db.refresh(p)

    return [
        PatientResponse(
            id=p.id,
            study_id=p.study_id,
            mrn=p.mrn,
            study_id_number=p.study_id_number,
            fhir_patient_id=p.fhir_patient_id,
            status=p.status,
            document_count=0,
        )
        for p in patients
    ]


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a patient by ID."""
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.documents), selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    return PatientResponse(
        id=patient.id,
        study_id=patient.study_id,
        mrn=patient.mrn,
        study_id_number=patient.study_id_number,
        fhir_patient_id=patient.fhir_patient_id,
        status=patient.status,
        document_count=len(patient.documents),
    )


@router.delete("/{patient_id}", status_code=204)
async def delete_patient(
    patient_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a patient."""
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    await db.delete(patient)
    await db.commit()


# Document endpoints

@router.get("/{patient_id}/documents", response_model=List[DocumentResponse])
async def list_documents(
    patient_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List documents for a patient."""
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    result = await db.execute(
        select(PatientDocument).where(PatientDocument.patient_id == patient_id)
    )
    documents = result.scalars().all()

    return [
        DocumentResponse(
            id=d.id,
            document_type=d.document_type,
            title=d.title,
            document_date=d.document_date.isoformat() if d.document_date else None,
            content_preview=d.content_text[:200] if d.content_text else None,
            is_processed=d.is_processed,
        )
        for d in documents
    ]


@router.post("/{patient_id}/documents/upload")
async def upload_document(
    patient_id: UUID,
    file: UploadFile = File(...),
    document_type: DocumentType = Form(DocumentType.CLINICAL_NOTE),
    title: Optional[str] = Form(None),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a document for a patient."""
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Read file content
    content = await file.read()
    content_text = None

    # Extract text based on file type
    if file.content_type == "application/pdf":
        try:
            import pdfplumber
            import io
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                content_text = "\n\n".join(
                    page.extract_text() or "" for page in pdf.pages
                )
        except Exception as e:
            content_text = f"[PDF extraction failed: {str(e)}]"
    elif file.content_type in ["text/plain", "text/html"]:
        content_text = content.decode("utf-8", errors="ignore")

    document = PatientDocument(
        patient_id=patient_id,
        document_type=document_type,
        title=title or file.filename,
        content_text=content_text,
        content_raw=content,
        content_format=file.content_type,
        is_processed="completed" if content_text else "pending",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    return {
        "id": str(document.id),
        "title": document.title,
        "document_type": document.document_type,
        "is_processed": document.is_processed,
        "content_length": len(content_text) if content_text else 0,
    }


@router.post("/{patient_id}/documents/text")
async def add_text_document(
    patient_id: UUID,
    document_type: DocumentType,
    title: str,
    content: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a text document directly."""
    result = await db.execute(
        select(Patient)
        .options(selectinload(Patient.study))
        .where(Patient.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient or patient.study.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Patient not found")

    document = PatientDocument(
        patient_id=patient_id,
        document_type=document_type,
        title=title,
        content_text=content,
        content_format="text/plain",
        is_processed="completed",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    return {
        "id": str(document.id),
        "title": document.title,
        "document_type": document.document_type,
        "content_length": len(content),
    }

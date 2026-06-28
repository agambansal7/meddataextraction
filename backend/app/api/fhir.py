"""FHIR integration API endpoints."""
from typing import List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.models.study import Study
from app.models.patient import Patient, PatientDocument, DocumentType
from app.services.fhir.epic import EpicFHIRClient, EpicSandboxClient
from app.services.fhir.bulk_export import BulkExportService

router = APIRouter()


class FHIRConnectionConfig(BaseModel):
    """FHIR connection configuration."""
    base_url: str
    client_id: Optional[str] = None
    use_sandbox: bool = True


class PatientSearchRequest(BaseModel):
    """Request to search for patients."""
    study_id: UUID
    mrn: Optional[str] = None
    name: Optional[str] = None
    birthdate: Optional[str] = None


class BulkExportRequest(BaseModel):
    """Request to start bulk export."""
    study_id: UUID
    resource_types: Optional[List[str]] = None
    since: Optional[datetime] = None


@router.post("/test-connection")
async def test_fhir_connection(
    config: FHIRConnectionConfig,
    current_user: User = Depends(get_current_active_user),
):
    """Test FHIR server connection."""
    try:
        if config.use_sandbox:
            async with EpicSandboxClient() as client:
                # Try to get capability statement
                response = await client._request("GET", "metadata")
                return {
                    "status": "connected",
                    "server": response.get("software", {}).get("name", "Unknown"),
                    "fhir_version": response.get("fhirVersion", "Unknown"),
                }
        else:
            async with EpicFHIRClient(
                base_url=config.base_url,
                client_id=config.client_id,
            ) as client:
                response = await client._request("GET", "metadata")
                return {
                    "status": "connected",
                    "server": response.get("software", {}).get("name", "Unknown"),
                    "fhir_version": response.get("fhirVersion", "Unknown"),
                }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
        }


@router.post("/search-patients")
async def search_patients_fhir(
    request: PatientSearchRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Search for patients in FHIR server."""
    # Verify study access
    result = await db.execute(
        select(Study).where(
            Study.id == request.study_id,
            Study.owner_id == current_user.id
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    try:
        async with EpicSandboxClient() as client:
            patients = await client.search_patients(
                identifier=request.mrn,
                name=request.name,
                birthdate=request.birthdate,
            )

            return {
                "count": len(patients),
                "patients": [
                    {
                        "id": p.id,
                        "name": _get_patient_name(p),
                        "birthDate": p.birthDate.isoformat() if p.birthDate else None,
                        "gender": p.gender,
                        "identifier": _get_mrn(p),
                    }
                    for p in patients[:50]  # Limit results
                ],
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"FHIR search failed: {str(e)}")


@router.post("/import-patient")
async def import_patient_from_fhir(
    study_id: UUID,
    fhir_patient_id: str,
    import_documents: bool = True,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Import a patient and their documents from FHIR."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    try:
        async with EpicSandboxClient() as client:
            # Get patient
            fhir_patient = await client.get_patient(fhir_patient_id)

            # Create patient record
            patient = Patient(
                study_id=study_id,
                fhir_patient_id=fhir_patient_id,
                mrn=_get_mrn(fhir_patient),
                birth_date=fhir_patient.birthDate,
                gender=fhir_patient.gender,
                fhir_data={
                    "patient": fhir_patient.dict(),
                },
            )
            db.add(patient)
            await db.flush()

            documents_imported = 0

            if import_documents:
                # Get documents
                doc_refs = await client.get_patient_documents(fhir_patient_id)

                for doc_ref in doc_refs[:20]:  # Limit documents
                    content = await client.get_document_content(doc_ref)

                    if content:
                        doc = PatientDocument(
                            patient_id=patient.id,
                            fhir_document_reference_id=doc_ref.id,
                            document_type=_map_fhir_doc_type(doc_ref),
                            title=doc_ref.description or "Clinical Document",
                            document_date=doc_ref.date,
                            content_text=content,
                            content_format="text/plain",
                            is_processed="completed",
                        )
                        db.add(doc)
                        documents_imported += 1

                # Get structured data
                conditions = await client.get_patient_conditions(fhir_patient_id)
                observations = await client.get_patient_observations(fhir_patient_id)

                patient.fhir_data["conditions"] = [c.dict() for c in conditions[:50]]
                patient.fhir_data["observations"] = [o.dict() for o in observations[:100]]

            await db.commit()
            await db.refresh(patient)

            return {
                "status": "success",
                "patient_id": str(patient.id),
                "documents_imported": documents_imported,
            }

    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"FHIR import failed: {str(e)}")


@router.post("/bulk-export/start")
async def start_bulk_export(
    request: BulkExportRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Start a FHIR bulk export job."""
    # Verify study access
    result = await db.execute(
        select(Study).where(
            Study.id == request.study_id,
            Study.owner_id == current_user.id
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    # Note: Bulk export typically requires backend services auth
    # This is a simplified implementation for demonstration
    return {
        "status": "not_implemented",
        "message": "Bulk export requires SMART Backend Services authentication. "
                   "Please use the sandbox search and import endpoints for testing.",
    }


@router.get("/sandbox/sample-patients")
async def get_sandbox_sample_patients(
    count: int = 10,
    current_user: User = Depends(get_current_active_user),
):
    """Get sample patients from Epic sandbox for testing."""
    try:
        async with EpicSandboxClient() as client:
            patients = await client.get_sample_patients(count)

            return {
                "count": len(patients),
                "patients": [
                    {
                        "id": p.id,
                        "name": _get_patient_name(p),
                        "birthDate": p.birthDate.isoformat() if p.birthDate else None,
                        "gender": p.gender,
                    }
                    for p in patients
                ],
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get sample patients: {str(e)}")


def _get_patient_name(patient) -> str:
    """Extract patient name from FHIR Patient resource."""
    if patient.name:
        name = patient.name[0]
        given = " ".join(name.given) if name.given else ""
        family = name.family or ""
        return f"{given} {family}".strip()
    return "Unknown"


def _get_mrn(patient) -> Optional[str]:
    """Extract MRN from FHIR Patient resource."""
    if patient.identifier:
        for id in patient.identifier:
            if id.type and id.type.coding:
                for coding in id.type.coding:
                    if coding.code == "MR":
                        return id.value
            # Fallback - check system
            if id.system and "mrn" in id.system.lower():
                return id.value
    return None


def _map_fhir_doc_type(doc_ref) -> DocumentType:
    """Map FHIR DocumentReference type to our DocumentType."""
    if doc_ref.type and doc_ref.type.coding:
        for coding in doc_ref.type.coding:
            code = coding.code or ""
            code_lower = code.lower()

            if "discharge" in code_lower:
                return DocumentType.DISCHARGE_SUMMARY
            elif "operative" in code_lower or "surgery" in code_lower:
                return DocumentType.OPERATIVE_NOTE
            elif "progress" in code_lower:
                return DocumentType.PROGRESS_NOTE
            elif "consult" in code_lower:
                return DocumentType.CONSULTATION
            elif "lab" in code_lower:
                return DocumentType.LAB_RESULT
            elif "radiology" in code_lower or "imaging" in code_lower:
                return DocumentType.IMAGING_REPORT
            elif "pathology" in code_lower:
                return DocumentType.PATHOLOGY_REPORT
            elif "history" in code_lower and "physical" in code_lower:
                return DocumentType.H_AND_P

    return DocumentType.CLINICAL_NOTE

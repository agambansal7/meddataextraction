"""Export API endpoints."""
from typing import List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
import io

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.models.study import Study, Variable
from app.models.patient import Patient
from app.models.extraction import Extraction, ExtractionValue
from app.services.export.excel import ExcelExporter
from app.services.export.redcap import REDCapExporter

router = APIRouter()


class REDCapConfig(BaseModel):
    """REDCap configuration for export."""
    api_url: str
    api_token: str
    record_id_field: str = "record_id"
    field_mapping: Optional[dict] = None


class ExportRequest(BaseModel):
    """Request for data export."""
    study_id: UUID
    patient_ids: Optional[List[UUID]] = None
    include_evidence: bool = False


@router.post("/excel")
async def export_to_excel(
    request: ExportRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Export study data to Excel file."""
    # Load study with variables
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == request.study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    # Load patients
    query = select(Patient).where(Patient.study_id == study.id)
    if request.patient_ids:
        query = query.where(Patient.id.in_(request.patient_ids))

    result = await db.execute(query)
    patients = result.scalars().all()

    # Load extractions
    patient_ids = [p.id for p in patients]
    result = await db.execute(
        select(Extraction)
        .options(selectinload(Extraction.values))
        .where(Extraction.patient_id.in_(patient_ids))
    )
    extractions = result.scalars().all()

    # Convert to dicts for export
    study_dict = {
        "name": study.name,
        "description": study.description,
        "protocol_number": study.protocol_number,
        "irb_number": study.irb_number,
        "disease_area": study.disease_area,
        "study_type": study.study_type,
    }

    variables_dict = [
        {
            "id": str(v.id),
            "name": v.name,
            "display_name": v.display_name,
            "variable_type": v.variable_type.value,
            "required": v.required,
            "description": v.description,
            "allowed_values": v.allowed_values,
            "min_value": v.min_value,
            "max_value": v.max_value,
            "unit": v.unit,
        }
        for v in study.variables
    ]

    patients_dict = [
        {
            "id": str(p.id),
            "study_id_number": p.study_id_number,
            "mrn": p.mrn,
        }
        for p in patients
    ]

    extractions_dict = [
        {
            "patient_id": str(e.patient_id),
            "status": e.status.value,
            "values": [
                {
                    "variable_id": str(v.variable_id),
                    "variable_name": next(
                        (var.name for var in study.variables if var.id == v.variable_id),
                        "unknown"
                    ),
                    "value": v.value,
                    "reviewed_value": v.reviewed_value,
                    "confidence": v.confidence,
                    "evidence_text": v.evidence_text,
                    "needs_review": v.needs_review,
                    "validation_errors": v.validation_errors,
                }
                for v in e.values
            ],
        }
        for e in extractions
    ]

    # Generate Excel
    exporter = ExcelExporter()
    excel_bytes = exporter.export_study_data(
        study_dict,
        patients_dict,
        variables_dict,
        extractions_dict,
        include_evidence=request.include_evidence,
    )

    # Return as download
    filename = f"{study.name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.xlsx"

    return StreamingResponse(
        io.BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.post("/redcap")
async def export_to_redcap(
    request: ExportRequest,
    redcap_config: REDCapConfig,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Export study data to REDCap."""
    # Load study
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == request.study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    # Load patients
    query = select(Patient).where(Patient.study_id == study.id)
    if request.patient_ids:
        query = query.where(Patient.id.in_(request.patient_ids))

    result = await db.execute(query)
    patients = result.scalars().all()

    # Load extractions
    patient_ids = [p.id for p in patients]
    result = await db.execute(
        select(Extraction)
        .options(selectinload(Extraction.values).selectinload(ExtractionValue.variable))
        .where(Extraction.patient_id.in_(patient_ids))
    )
    extractions = result.scalars().all()

    # Build patient -> extraction map
    extraction_map = {e.patient_id: e for e in extractions}

    # Prepare data for REDCap
    export_data = []
    for patient in patients:
        extraction = extraction_map.get(patient.id)
        if not extraction:
            continue

        export_data.append({
            "study_id": patient.study_id_number or str(patient.id),
            "patient_id": str(patient.id),
            "values": [
                {
                    "variable_name": v.variable.name if v.variable else "unknown",
                    "value": v.reviewed_value or v.value,
                }
                for v in extraction.values
            ],
        })

    # Export to REDCap
    async with REDCapExporter(
        api_url=redcap_config.api_url,
        api_token=redcap_config.api_token,
    ) as exporter:
        result = await exporter.export_extraction_results(
            export_data,
            record_id_field=redcap_config.record_id_field,
            field_mapping=redcap_config.field_mapping,
        )

    return {
        "status": "success",
        "records_exported": result.get("count", 0),
        "message": f"Exported {result.get('count', 0)} records to REDCap",
    }


@router.post("/redcap/validate")
async def validate_redcap_mapping(
    study_id: UUID,
    redcap_config: REDCapConfig,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Validate variable to REDCap field mapping."""
    # Load study variables
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    variable_names = [v.name for v in study.variables]

    # Validate against REDCap
    async with REDCapExporter(
        api_url=redcap_config.api_url,
        api_token=redcap_config.api_token,
    ) as exporter:
        validation = await exporter.validate_field_mapping(
            variable_names,
            redcap_config.field_mapping,
        )

    return validation


@router.get("/csv/{study_id}")
async def export_to_csv(
    study_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Export study data to CSV file."""
    # Load study with variables
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    # Load patients
    result = await db.execute(
        select(Patient).where(Patient.study_id == study.id)
    )
    patients = result.scalars().all()

    # Load extractions
    patient_ids = [p.id for p in patients]
    result = await db.execute(
        select(Extraction)
        .options(selectinload(Extraction.values))
        .where(Extraction.patient_id.in_(patient_ids))
    )
    extractions = result.scalars().all()

    # Build CSV
    import csv
    from io import StringIO

    output = StringIO()
    writer = csv.writer(output)

    # Header
    headers = ["patient_id", "study_id_number"]
    for var in study.variables:
        headers.append(var.name)
    writer.writerow(headers)

    # Build extraction map
    extraction_map = {e.patient_id: e for e in extractions}

    # Data rows
    for patient in patients:
        row = [str(patient.id), patient.study_id_number or ""]

        extraction = extraction_map.get(patient.id)
        if extraction:
            value_map = {v.variable_id: v for v in extraction.values}
            for var in study.variables:
                val = value_map.get(var.id)
                if val:
                    row.append(val.reviewed_value or val.value or "")
                else:
                    row.append("")
        else:
            row.extend([""] * len(study.variables))

        writer.writerow(row)

    # Return as download
    csv_content = output.getvalue()
    filename = f"{study.name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.csv"

    return StreamingResponse(
        io.BytesIO(csv_content.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

"""Main extraction engine that orchestrates the extraction pipeline."""
import asyncio
import structlog
from typing import List, Dict, Any, Optional
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models.patient import Patient, PatientDocument, PatientStatus
from app.models.study import Study, Variable
from app.models.extraction import (
    Extraction,
    ExtractionValue,
    ExtractionStatus,
)
from app.services.extraction.claude_extractor import ClaudeExtractor
from app.services.extraction.deidentification import DeidentificationService
from app.services.extraction.validator import ExtractionValidator

logger = structlog.get_logger()
settings = get_settings()


class ExtractionEngine:
    """
    Orchestrates the clinical data extraction pipeline.

    Pipeline:
    1. Load patient documents
    2. De-identify text (optional, for API calls)
    3. Extract structured data from FHIR
    4. Extract data from clinical notes using Claude
    5. Validate extractions
    6. Verify low-confidence extractions
    7. Store results
    """

    def __init__(
        self,
        db: AsyncSession,
        claude_extractor: Optional[ClaudeExtractor] = None,
        deidentifier: Optional[DeidentificationService] = None,
    ):
        self.db = db
        self.claude = claude_extractor or ClaudeExtractor()
        self.deidentifier = deidentifier or DeidentificationService()
        self.validator = ExtractionValidator()

    async def extract_patient(
        self,
        patient_id: UUID,
        variable_ids: Optional[List[UUID]] = None,
        force_reextract: bool = False,
        verify_low_confidence: bool = True,
    ) -> Extraction:
        """
        Extract all variables for a patient.

        Args:
            patient_id: Patient to extract data for
            variable_ids: Specific variables to extract (None = all)
            force_reextract: Re-extract even if already done
            verify_low_confidence: Run verification on low-confidence extractions

        Returns:
            Extraction record with all values
        """
        # Load patient with documents
        result = await self.db.execute(
            select(Patient)
            .options(
                selectinload(Patient.documents),
                selectinload(Patient.study).selectinload(Study.variables),
            )
            .where(Patient.id == patient_id)
        )
        patient = result.scalar_one_or_none()

        if not patient:
            raise ValueError(f"Patient {patient_id} not found")

        study = patient.study
        variables = study.variables

        # Filter variables if specified
        if variable_ids:
            variables = [v for v in variables if v.id in variable_ids]

        if not variables:
            raise ValueError("No variables to extract")

        # Check for existing extraction
        if not force_reextract:
            existing = await self.db.execute(
                select(Extraction)
                .where(
                    Extraction.patient_id == patient_id,
                    Extraction.status == ExtractionStatus.COMPLETED,
                )
            )
            if existing.scalar_one_or_none():
                logger.info("Skipping patient with existing extraction", patient_id=patient_id)
                return existing.scalar_one()

        # Create extraction record
        extraction = Extraction(
            patient_id=patient_id,
            status=ExtractionStatus.IN_PROGRESS,
            started_at=datetime.utcnow(),
        )
        self.db.add(extraction)
        await self.db.flush()

        logger.info(
            "Starting extraction",
            patient_id=patient_id,
            extraction_id=extraction.id,
            num_variables=len(variables),
            num_documents=len(patient.documents),
        )

        try:
            # Update patient status
            patient.status = PatientStatus.IN_PROGRESS
            await self.db.flush()

            # Combine all document text
            combined_text = self._combine_documents(patient.documents)

            # Extract from FHIR structured data first
            fhir_values = await self._extract_from_fhir(patient, variables)

            # Determine which variables still need NLP extraction
            fhir_extracted = {v["variable_name"] for v in fhir_values if v["value"] not in ["NOT_FOUND", None]}
            nlp_variables = [v for v in variables if v.name not in fhir_extracted]

            # Extract from clinical notes using Claude
            nlp_values = []
            if nlp_variables and combined_text:
                # De-identify text before sending to API
                deidentified_text, phi_map = self.deidentifier.deidentify(combined_text)

                # Build patient context from FHIR data
                patient_context = self._build_patient_context(patient, fhir_values)

                # Extract using Claude
                claude_result = await self.claude.extract(
                    nlp_variables,
                    deidentified_text,
                    patient_context,
                )

                # Re-identify the results
                for ext in claude_result.get("extractions", []):
                    if ext.get("evidence"):
                        ext["evidence"] = self.deidentifier.reidentify(
                            ext["evidence"], phi_map
                        )
                    nlp_values.append(ext)

                extraction.model_used = claude_result.get("model")
                extraction.tokens_used = claude_result.get("tokens")

            # Combine FHIR and NLP extractions
            all_values = fhir_values + nlp_values

            # Verify low-confidence extractions
            if verify_low_confidence:
                for val in all_values:
                    confidence = val.get("confidence", 0)
                    if 0.7 <= confidence < settings.extraction_require_review_below:
                        var = next((v for v in variables if v.name == val["variable_name"]), None)
                        if var and var.required:
                            val = await self.claude.verify_extraction(
                                val, var, combined_text
                            )

            # Store extraction values
            extraction_values = []
            for val in all_values:
                var = next((v for v in variables if v.name == val["variable_name"]), None)
                if not var:
                    continue

                confidence = val.get("confidence", 0)
                needs_review = (
                    confidence < settings.extraction_require_review_below
                    and val.get("value") not in ["NOT_FOUND", "NOT_APPLICABLE"]
                )

                ev = ExtractionValue(
                    extraction_id=extraction.id,
                    variable_id=var.id,
                    value=val.get("value"),
                    value_normalized=val.get("value_normalized"),
                    confidence=confidence,
                    evidence_text=val.get("evidence"),
                    evidence_location={"section": val.get("evidence_location")},
                    is_valid=val.get("is_valid", True),
                    validation_errors=val.get("validation_errors"),
                    needs_review=needs_review,
                )
                self.db.add(ev)
                extraction_values.append(ev)

            # Calculate overall metrics
            confidences = [v.confidence for v in extraction_values if v.confidence]
            extraction.overall_confidence = (
                sum(confidences) / len(confidences) if confidences else 0
            )
            extraction.variables_extracted = {
                "total": len(extraction_values),
                "found": sum(1 for v in extraction_values if v.value not in ["NOT_FOUND", "NOT_APPLICABLE", None]),
                "needs_review": sum(1 for v in extraction_values if v.needs_review),
                "valid": sum(1 for v in extraction_values if v.is_valid),
            }
            extraction.completed_at = datetime.utcnow()
            extraction.processing_time_ms = (
                extraction.completed_at - extraction.started_at
            ).total_seconds() * 1000
            extraction.status = ExtractionStatus.COMPLETED

            # Update patient status
            if any(v.needs_review for v in extraction_values):
                patient.status = PatientStatus.REVIEW_NEEDED
            else:
                patient.status = PatientStatus.EXTRACTED

            await self.db.commit()

            logger.info(
                "Extraction completed",
                patient_id=patient_id,
                extraction_id=extraction.id,
                variables_found=extraction.variables_extracted["found"],
                overall_confidence=extraction.overall_confidence,
                processing_time_ms=extraction.processing_time_ms,
            )

            return extraction

        except Exception as e:
            logger.error(
                "Extraction failed",
                patient_id=patient_id,
                extraction_id=extraction.id,
                error=str(e),
            )
            extraction.status = ExtractionStatus.FAILED
            extraction.error_message = str(e)
            extraction.completed_at = datetime.utcnow()
            patient.status = PatientStatus.PENDING
            await self.db.commit()
            raise

    def _combine_documents(self, documents: List[PatientDocument]) -> str:
        """Combine multiple documents into a single text for extraction."""
        combined_parts = []

        # Sort by date if available
        sorted_docs = sorted(
            documents,
            key=lambda d: d.document_date or datetime.min,
            reverse=True,
        )

        for doc in sorted_docs:
            if not doc.content_text:
                continue

            header = f"\n{'='*60}\n"
            header += f"DOCUMENT: {doc.document_type.value.upper()}\n"
            if doc.title:
                header += f"TITLE: {doc.title}\n"
            if doc.document_date:
                header += f"DATE: {doc.document_date.strftime('%Y-%m-%d')}\n"
            if doc.author:
                header += f"AUTHOR: {doc.author}\n"
            header += f"{'='*60}\n\n"

            combined_parts.append(header + doc.content_text)

        return "\n\n".join(combined_parts)

    async def _extract_from_fhir(
        self,
        patient: Patient,
        variables: List[Variable],
    ) -> List[Dict[str, Any]]:
        """Extract values from structured FHIR data."""
        results = []
        fhir_data = patient.fhir_data or {}

        for var in variables:
            value = None
            evidence = None
            confidence = 0.0

            # Map common variable types to FHIR paths
            var_lower = var.name.lower()

            # Demographics
            if var_lower in ["age", "patient_age"]:
                if patient.birth_date:
                    from datetime import date
                    today = date.today()
                    age = today.year - patient.birth_date.year
                    if today.month < patient.birth_date.month or (
                        today.month == patient.birth_date.month and today.day < patient.birth_date.day
                    ):
                        age -= 1
                    value = age
                    confidence = 1.0
                    evidence = f"Birth date: {patient.birth_date.strftime('%Y-%m-%d')}"

            elif var_lower in ["gender", "sex"]:
                if patient.gender:
                    value = patient.gender
                    confidence = 1.0
                    evidence = "Patient demographic data"

            elif var_lower in ["birth_date", "dob", "date_of_birth"]:
                if patient.birth_date:
                    value = patient.birth_date.strftime("%Y-%m-%d")
                    confidence = 1.0
                    evidence = "Patient demographic data"

            # Lab values from FHIR observations
            elif "observations" in fhir_data:
                for obs in fhir_data["observations"]:
                    code = obs.get("code", {}).get("text", "").lower()
                    if var_lower in code or code in var_lower:
                        value = obs.get("valueQuantity", {}).get("value")
                        if value is not None:
                            confidence = 0.95
                            evidence = f"FHIR Observation: {obs.get('code', {}).get('text')}"
                            break

            # Conditions from FHIR
            elif "conditions" in fhir_data:
                for cond in fhir_data["conditions"]:
                    code_text = cond.get("code", {}).get("text", "").lower()
                    if var_lower in code_text:
                        value = True
                        confidence = 0.95
                        evidence = f"FHIR Condition: {cond.get('code', {}).get('text')}"
                        break

            results.append({
                "variable_name": var.name,
                "value": value if value is not None else "NOT_FOUND",
                "value_normalized": str(value) if value is not None else None,
                "confidence": confidence,
                "evidence": evidence or "",
                "evidence_location": "FHIR structured data",
                "source": "fhir",
            })

        return results

    def _build_patient_context(
        self,
        patient: Patient,
        fhir_values: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Build patient context from known data."""
        context = {}

        # Add demographics
        if patient.birth_date:
            context["birth_date"] = patient.birth_date.strftime("%Y-%m-%d")
        if patient.gender:
            context["gender"] = patient.gender

        # Add FHIR-extracted values
        for val in fhir_values:
            if val.get("value") and val["value"] != "NOT_FOUND":
                context[val["variable_name"]] = val["value"]

        return context

    async def extract_batch(
        self,
        patient_ids: List[UUID],
        variable_ids: Optional[List[UUID]] = None,
        concurrency: int = 5,
    ) -> Dict[str, Any]:
        """
        Extract data for multiple patients in parallel.

        Args:
            patient_ids: List of patient IDs
            variable_ids: Specific variables (None = all)
            concurrency: Max concurrent extractions

        Returns:
            Summary of extraction results
        """
        semaphore = asyncio.Semaphore(concurrency)
        results = {"success": [], "failed": []}

        async def extract_with_limit(pid):
            async with semaphore:
                try:
                    extraction = await self.extract_patient(
                        pid, variable_ids, force_reextract=False
                    )
                    results["success"].append({
                        "patient_id": str(pid),
                        "extraction_id": str(extraction.id),
                        "confidence": extraction.overall_confidence,
                    })
                except Exception as e:
                    logger.error("Batch extraction failed", patient_id=pid, error=str(e))
                    results["failed"].append({
                        "patient_id": str(pid),
                        "error": str(e),
                    })

        await asyncio.gather(*[extract_with_limit(pid) for pid in patient_ids])

        return {
            "total": len(patient_ids),
            "success": len(results["success"]),
            "failed": len(results["failed"]),
            "results": results,
        }

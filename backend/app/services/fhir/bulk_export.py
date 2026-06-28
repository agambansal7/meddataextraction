"""FHIR Bulk Export service for large-scale data extraction."""
import asyncio
import httpx
import structlog
from typing import Optional, List, Dict, Any, AsyncGenerator
from datetime import datetime
from enum import Enum

from app.services.fhir.client import FHIRClient

logger = structlog.get_logger()


class ExportStatus(str, Enum):
    """Bulk export job status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class BulkExportService:
    """Service for FHIR Bulk Data Export (SMART Backend Services)."""

    def __init__(self, fhir_client: FHIRClient):
        self.client = fhir_client
        self._export_jobs: Dict[str, Dict[str, Any]] = {}

    async def start_patient_export(
        self,
        patient_ids: Optional[List[str]] = None,
        resource_types: Optional[List[str]] = None,
        since: Optional[datetime] = None,
        type_filters: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Start a bulk export job for patient data.

        Args:
            patient_ids: Optional list of patient IDs to export (Group export)
            resource_types: List of resource types to export (default: all)
            since: Only export resources modified since this time
            type_filters: Additional filters per resource type

        Returns:
            Job ID (Content-Location URL)
        """
        # Build export parameters
        params = {}

        if resource_types:
            params["_type"] = ",".join(resource_types)
        else:
            # Default resource types for research
            params["_type"] = ",".join([
                "Patient",
                "Condition",
                "Observation",
                "Procedure",
                "MedicationRequest",
                "DiagnosticReport",
                "DocumentReference",
                "Encounter",
            ])

        if since:
            params["_since"] = since.isoformat()

        if type_filters:
            params["_typeFilter"] = ",".join(
                f"{rt}?{filter}" for rt, filter in type_filters.items()
            )

        # Determine export endpoint
        if patient_ids:
            # Group-based export for specific patients
            # This requires pre-creating a Group resource
            endpoint = "Patient/$export"
        else:
            # System-level export
            endpoint = "$export"

        # Initiate export
        headers = self.client._get_headers()
        headers["Prefer"] = "respond-async"

        url = f"{self.client.base_url}/{endpoint}"
        response = await self.client._client.get(url, params=params, headers=headers)

        if response.status_code == 202:
            # Export started successfully
            job_url = response.headers.get("Content-Location")
            job_id = job_url.split("/")[-1] if job_url else str(hash(str(params)))

            self._export_jobs[job_id] = {
                "status": ExportStatus.IN_PROGRESS,
                "status_url": job_url,
                "started_at": datetime.utcnow(),
                "params": params,
            }

            logger.info("Bulk export started", job_id=job_id, status_url=job_url)
            return job_id
        else:
            raise RuntimeError(f"Failed to start export: {response.status_code} {response.text}")

    async def check_export_status(self, job_id: str) -> Dict[str, Any]:
        """
        Check the status of a bulk export job.

        Returns:
            Status information including progress and output files when complete
        """
        job = self._export_jobs.get(job_id)
        if not job:
            raise ValueError(f"Unknown job ID: {job_id}")

        status_url = job["status_url"]
        response = await self.client._client.get(
            status_url,
            headers=self.client._get_headers(),
        )

        if response.status_code == 202:
            # Still in progress
            progress = response.headers.get("X-Progress", "Unknown")
            return {
                "status": ExportStatus.IN_PROGRESS,
                "progress": progress,
                "started_at": job["started_at"],
            }
        elif response.status_code == 200:
            # Complete
            result = response.json()
            job["status"] = ExportStatus.COMPLETED
            job["output"] = result.get("output", [])
            job["error"] = result.get("error", [])
            job["completed_at"] = datetime.utcnow()

            return {
                "status": ExportStatus.COMPLETED,
                "output_files": result.get("output", []),
                "errors": result.get("error", []),
                "transaction_time": result.get("transactionTime"),
            }
        else:
            job["status"] = ExportStatus.FAILED
            return {
                "status": ExportStatus.FAILED,
                "error": response.text,
            }

    async def wait_for_export(
        self,
        job_id: str,
        poll_interval: float = 10.0,
        timeout: float = 3600.0,
    ) -> Dict[str, Any]:
        """
        Wait for an export job to complete.

        Args:
            job_id: The export job ID
            poll_interval: Seconds between status checks
            timeout: Maximum seconds to wait

        Returns:
            Final status with output file URLs
        """
        start_time = asyncio.get_event_loop().time()

        while True:
            status = await self.check_export_status(job_id)

            if status["status"] == ExportStatus.COMPLETED:
                return status
            elif status["status"] == ExportStatus.FAILED:
                raise RuntimeError(f"Export failed: {status.get('error')}")

            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > timeout:
                raise TimeoutError(f"Export timed out after {timeout} seconds")

            logger.debug(
                "Export in progress",
                job_id=job_id,
                progress=status.get("progress"),
                elapsed=elapsed,
            )
            await asyncio.sleep(poll_interval)

    async def download_export_files(
        self,
        job_id: str,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Download and yield resources from completed export files.

        Yields:
            Parsed FHIR resources from NDJSON files
        """
        job = self._export_jobs.get(job_id)
        if not job or job["status"] != ExportStatus.COMPLETED:
            raise ValueError(f"Job {job_id} not completed")

        for output_file in job.get("output", []):
            file_url = output_file.get("url")
            resource_type = output_file.get("type")

            logger.info("Downloading export file", type=resource_type, url=file_url)

            async with self.client._client.stream(
                "GET",
                file_url,
                headers=self.client._get_headers(),
            ) as response:
                response.raise_for_status()

                # NDJSON format - one resource per line
                async for line in response.aiter_lines():
                    if line.strip():
                        import json
                        resource = json.loads(line)
                        yield {
                            "resourceType": resource_type,
                            "resource": resource,
                        }

    async def delete_export(self, job_id: str):
        """Delete/cancel an export job."""
        job = self._export_jobs.get(job_id)
        if not job:
            return

        if job.get("status_url"):
            try:
                await self.client._client.delete(
                    job["status_url"],
                    headers=self.client._get_headers(),
                )
            except httpx.HTTPError as e:
                logger.warning("Failed to delete export", job_id=job_id, error=str(e))

        del self._export_jobs[job_id]

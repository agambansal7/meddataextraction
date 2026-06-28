"""REDCap export service for clinical research data."""
import structlog
from typing import List, Dict, Any, Optional
import httpx

from app.config import get_settings

logger = structlog.get_logger()
settings = get_settings()


class REDCapExporter:
    """
    Service for exporting extracted data to REDCap.

    REDCap (Research Electronic Data Capture) is a secure web application
    for building and managing online surveys and databases.
    """

    def __init__(
        self,
        api_url: Optional[str] = None,
        api_token: Optional[str] = None,
    ):
        """
        Initialize REDCap exporter.

        Args:
            api_url: REDCap API URL
            api_token: REDCap API token for the project
        """
        self.api_url = api_url or settings.redcap_api_url
        self.api_token = api_token or settings.redcap_api_token
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        self._client = httpx.AsyncClient(timeout=60.0)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client:
            await self._client.aclose()

    async def _request(
        self,
        content: str,
        data: Dict[str, Any],
    ) -> Any:
        """Make a REDCap API request."""
        if not self.api_url or not self.api_token:
            raise ValueError("REDCap API URL and token are required")

        payload = {
            "token": self.api_token,
            "content": content,
            "format": "json",
            "returnFormat": "json",
            **data,
        }

        response = await self._client.post(self.api_url, data=payload)
        response.raise_for_status()

        return response.json()

    async def get_project_info(self) -> Dict[str, Any]:
        """Get REDCap project information."""
        return await self._request("project", {})

    async def get_metadata(self) -> List[Dict[str, Any]]:
        """Get data dictionary (field definitions) from REDCap."""
        return await self._request("metadata", {})

    async def get_field_names(self) -> List[str]:
        """Get list of field names in the project."""
        metadata = await self.get_metadata()
        return [field["field_name"] for field in metadata]

    async def export_records(
        self,
        record_ids: Optional[List[str]] = None,
        fields: Optional[List[str]] = None,
        events: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Export records from REDCap.

        Args:
            record_ids: Specific records to export (None = all)
            fields: Specific fields to export (None = all)
            events: Specific events to export (for longitudinal projects)

        Returns:
            List of record dictionaries
        """
        data = {}

        if record_ids:
            data["records"] = ",".join(record_ids)
        if fields:
            data["fields"] = ",".join(fields)
        if events:
            data["events"] = ",".join(events)

        return await self._request("record", {"type": "flat", **data})

    async def import_records(
        self,
        records: List[Dict[str, Any]],
        overwrite: str = "normal",
        return_content: str = "count",
    ) -> Dict[str, Any]:
        """
        Import records to REDCap.

        Args:
            records: List of record dictionaries to import
            overwrite: "normal" (update only) or "overwrite" (blank values too)
            return_content: "count", "ids", or "auto_ids"

        Returns:
            Import result (count or list of IDs)
        """
        import json

        result = await self._request("record", {
            "type": "flat",
            "overwriteBehavior": overwrite,
            "returnContent": return_content,
            "data": json.dumps(records),
        })

        logger.info(
            "REDCap import completed",
            records_imported=result.get("count", len(records)),
        )

        return result

    async def export_extraction_results(
        self,
        extractions: List[Dict[str, Any]],
        record_id_field: str = "record_id",
        field_mapping: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Export extraction results to REDCap.

        Args:
            extractions: List of extraction results with patient_id and values
            record_id_field: REDCap field name for record ID
            field_mapping: Optional mapping from variable names to REDCap field names

        Returns:
            Import result
        """
        records = []
        field_mapping = field_mapping or {}

        for extraction in extractions:
            record = {
                record_id_field: extraction.get("study_id") or extraction.get("patient_id"),
            }

            for value in extraction.get("values", []):
                var_name = value.get("variable_name")
                redcap_field = field_mapping.get(var_name, var_name)

                # Use reviewed value if available, otherwise extracted value
                extracted_value = value.get("reviewed_value") or value.get("value")

                # Skip special values
                if extracted_value in ["NOT_FOUND", "NOT_APPLICABLE", "UNCLEAR", None]:
                    continue

                record[redcap_field] = str(extracted_value)

            if len(record) > 1:  # Has more than just record_id
                records.append(record)

        if not records:
            return {"count": 0, "message": "No records to import"}

        return await self.import_records(records)

    async def validate_field_mapping(
        self,
        variable_names: List[str],
        field_mapping: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Validate that variable names map to valid REDCap fields.

        Returns:
            Validation result with valid/invalid mappings
        """
        redcap_fields = set(await self.get_field_names())
        field_mapping = field_mapping or {}

        valid = []
        invalid = []

        for var_name in variable_names:
            redcap_field = field_mapping.get(var_name, var_name)
            if redcap_field in redcap_fields:
                valid.append({"variable": var_name, "redcap_field": redcap_field})
            else:
                invalid.append({
                    "variable": var_name,
                    "redcap_field": redcap_field,
                    "error": "Field not found in REDCap project",
                })

        return {
            "valid_count": len(valid),
            "invalid_count": len(invalid),
            "valid": valid,
            "invalid": invalid,
        }

    async def create_records_for_patients(
        self,
        patient_ids: List[str],
        record_id_field: str = "record_id",
    ) -> Dict[str, Any]:
        """
        Create empty records in REDCap for a list of patients.

        Useful for initializing records before extraction.
        """
        records = [
            {record_id_field: patient_id}
            for patient_id in patient_ids
        ]

        return await self.import_records(records, return_content="ids")

"""Base FHIR client implementation."""
import httpx
import structlog
from typing import Optional, Dict, Any, List
from abc import ABC, abstractmethod

from fhir.resources.patient import Patient
from fhir.resources.documentreference import DocumentReference
from fhir.resources.condition import Condition
from fhir.resources.observation import Observation
from fhir.resources.encounter import Encounter
from fhir.resources.bundle import Bundle

logger = structlog.get_logger()


class FHIRClient(ABC):
    """Abstract base class for FHIR client implementations."""

    def __init__(self, base_url: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
        self._access_token: Optional[str] = None

    async def __aenter__(self):
        """Async context manager entry."""
        self._client = httpx.AsyncClient(timeout=self.timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()

    @abstractmethod
    async def authenticate(self) -> str:
        """Authenticate and return access token."""
        pass

    def _get_headers(self) -> Dict[str, str]:
        """Get headers for FHIR requests."""
        headers = {
            "Accept": "application/fhir+json",
            "Content-Type": "application/fhir+json",
        }
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        return headers

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Make a FHIR API request."""
        if not self._client:
            raise RuntimeError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/{endpoint}"
        logger.debug("FHIR request", method=method, url=url, params=params)

        response = await self._client.request(
            method=method,
            url=url,
            params=params,
            json=json,
            headers=self._get_headers(),
        )
        response.raise_for_status()
        return response.json()

    async def get_patient(self, patient_id: str) -> Patient:
        """Get a patient by ID."""
        data = await self._request("GET", f"Patient/{patient_id}")
        return Patient.parse_obj(data)

    async def search_patients(
        self,
        identifier: Optional[str] = None,
        name: Optional[str] = None,
        birthdate: Optional[str] = None,
        gender: Optional[str] = None,
        **kwargs,
    ) -> List[Patient]:
        """Search for patients."""
        params = {k: v for k, v in {
            "identifier": identifier,
            "name": name,
            "birthdate": birthdate,
            "gender": gender,
            **kwargs,
        }.items() if v is not None}

        data = await self._request("GET", "Patient", params=params)
        bundle = Bundle.parse_obj(data)

        patients = []
        if bundle.entry:
            for entry in bundle.entry:
                if entry.resource:
                    patients.append(Patient.parse_obj(entry.resource.dict()))
        return patients

    async def get_patient_documents(
        self,
        patient_id: str,
        category: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[DocumentReference]:
        """Get documents for a patient."""
        params = {"patient": patient_id}
        if category:
            params["category"] = category
        if date_from:
            params["date"] = f"ge{date_from}"
        if date_to:
            params["date"] = f"le{date_to}"

        data = await self._request("GET", "DocumentReference", params=params)
        bundle = Bundle.parse_obj(data)

        documents = []
        if bundle.entry:
            for entry in bundle.entry:
                if entry.resource:
                    documents.append(DocumentReference.parse_obj(entry.resource.dict()))
        return documents

    async def get_patient_conditions(self, patient_id: str) -> List[Condition]:
        """Get conditions for a patient."""
        data = await self._request("GET", "Condition", params={"patient": patient_id})
        bundle = Bundle.parse_obj(data)

        conditions = []
        if bundle.entry:
            for entry in bundle.entry:
                if entry.resource:
                    conditions.append(Condition.parse_obj(entry.resource.dict()))
        return conditions

    async def get_patient_observations(
        self,
        patient_id: str,
        category: Optional[str] = None,
        code: Optional[str] = None,
    ) -> List[Observation]:
        """Get observations for a patient."""
        params = {"patient": patient_id}
        if category:
            params["category"] = category
        if code:
            params["code"] = code

        data = await self._request("GET", "Observation", params=params)
        bundle = Bundle.parse_obj(data)

        observations = []
        if bundle.entry:
            for entry in bundle.entry:
                if entry.resource:
                    observations.append(Observation.parse_obj(entry.resource.dict()))
        return observations

    async def get_patient_encounters(
        self,
        patient_id: str,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[Encounter]:
        """Get encounters for a patient."""
        params = {"patient": patient_id}
        if date_from:
            params["date"] = f"ge{date_from}"
        if date_to:
            params["date"] = f"le{date_to}"

        data = await self._request("GET", "Encounter", params=params)
        bundle = Bundle.parse_obj(data)

        encounters = []
        if bundle.entry:
            for entry in bundle.entry:
                if entry.resource:
                    encounters.append(Encounter.parse_obj(entry.resource.dict()))
        return encounters

    async def get_document_content(self, document_ref: DocumentReference) -> Optional[str]:
        """Get the actual content of a document."""
        if not document_ref.content:
            return None

        for content in document_ref.content:
            if content.attachment:
                # If data is inline
                if content.attachment.data:
                    import base64
                    return base64.b64decode(content.attachment.data).decode("utf-8")
                # If URL is provided
                elif content.attachment.url:
                    response = await self._client.get(
                        content.attachment.url,
                        headers=self._get_headers(),
                    )
                    response.raise_for_status()
                    return response.text

        return None

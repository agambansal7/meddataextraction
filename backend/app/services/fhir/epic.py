"""Epic-specific FHIR client implementation."""
import time
import uuid
import httpx
import structlog
from typing import Optional
from pathlib import Path

from jose import jwt

from app.services.fhir.client import FHIRClient
from app.config import get_settings

logger = structlog.get_logger()
settings = get_settings()


class EpicFHIRClient(FHIRClient):
    """Epic FHIR client with SMART on FHIR authentication."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        client_id: Optional[str] = None,
        private_key_path: Optional[str] = None,
    ):
        super().__init__(base_url or settings.epic_fhir_base_url)
        self.client_id = client_id or settings.epic_client_id
        self.private_key_path = private_key_path or settings.epic_private_key_path
        self._token_url: Optional[str] = None
        self._token_expiry: float = 0

    async def _discover_endpoints(self):
        """Discover OAuth endpoints from FHIR capability statement."""
        if self._token_url:
            return

        # Get SMART configuration
        try:
            smart_url = f"{self.base_url}/.well-known/smart-configuration"
            response = await self._client.get(smart_url)
            response.raise_for_status()
            config = response.json()
            self._token_url = config.get("token_endpoint")
            logger.info("Discovered SMART endpoints", token_url=self._token_url)
        except httpx.HTTPError:
            # Fallback to capability statement
            cap_url = f"{self.base_url}/metadata"
            response = await self._client.get(cap_url)
            response.raise_for_status()
            capability = response.json()

            # Parse security extension for OAuth URLs
            if capability.get("rest"):
                security = capability["rest"][0].get("security", {})
                extensions = security.get("extension", [])
                for ext in extensions:
                    if ext.get("url") == "http://fhir-registry.smarthealthit.org/StructureDefinition/oauth-uris":
                        for sub_ext in ext.get("extension", []):
                            if sub_ext.get("url") == "token":
                                self._token_url = sub_ext.get("valueUri")

            logger.info("Discovered endpoints from capability", token_url=self._token_url)

    def _create_jwt_assertion(self) -> str:
        """Create a signed JWT for client authentication."""
        if not self.private_key_path:
            raise ValueError("Private key path not configured")

        private_key = Path(self.private_key_path).read_text()

        now = int(time.time())
        claims = {
            "iss": self.client_id,
            "sub": self.client_id,
            "aud": self._token_url,
            "jti": str(uuid.uuid4()),
            "exp": now + 300,  # 5 minutes
            "iat": now,
        }

        return jwt.encode(claims, private_key, algorithm="RS384")

    async def authenticate(self) -> str:
        """Authenticate using SMART Backend Services."""
        if self._access_token and time.time() < self._token_expiry:
            return self._access_token

        await self._discover_endpoints()

        if not self._token_url:
            raise RuntimeError("Could not discover token endpoint")

        # For Epic sandbox with client credentials
        # In production, use JWT assertion
        try:
            assertion = self._create_jwt_assertion()
            data = {
                "grant_type": "client_credentials",
                "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                "client_assertion": assertion,
                "scope": "system/*.read",
            }
        except (ValueError, FileNotFoundError):
            # Fallback for sandbox without private key
            logger.warning("Using sandbox authentication without JWT")
            data = {
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "scope": "system/*.read",
            }

        response = await self._client.post(
            self._token_url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()

        token_data = response.json()
        self._access_token = token_data["access_token"]
        self._token_expiry = time.time() + token_data.get("expires_in", 3600) - 60

        logger.info("Authenticated with Epic FHIR", expires_in=token_data.get("expires_in"))
        return self._access_token

    async def __aenter__(self):
        """Initialize client and authenticate."""
        await super().__aenter__()
        await self.authenticate()
        return self


class EpicSandboxClient(FHIRClient):
    """Simplified Epic sandbox client for testing (no auth required for open endpoints)."""

    SANDBOX_URL = "https://fhir.epic.com/interconnect-fhir-oauth/api/FHIR/R4"

    def __init__(self):
        super().__init__(self.SANDBOX_URL)

    async def authenticate(self) -> str:
        """Sandbox doesn't require authentication for open endpoints."""
        logger.info("Using Epic sandbox (open endpoints)")
        return ""

    async def get_sample_patients(self, count: int = 10):
        """Get sample patients from Epic sandbox."""
        # Epic sandbox provides test patients
        data = await self._request(
            "GET",
            "Patient",
            params={"_count": count},
        )
        from fhir.resources.bundle import Bundle
        from fhir.resources.patient import Patient

        bundle = Bundle.parse_obj(data)
        patients = []
        if bundle.entry:
            for entry in bundle.entry:
                if entry.resource:
                    patients.append(Patient.parse_obj(entry.resource.dict()))
        return patients

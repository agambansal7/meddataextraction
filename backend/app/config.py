"""Application configuration management."""
from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    app_name: str = "MedDataExtraction"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "change-me-in-production"

    # Database
    database_url: str = "postgresql://postgres:postgres@localhost:5432/meddataextraction"

    # Claude API
    anthropic_api_key: str = ""

    # Epic FHIR
    epic_fhir_base_url: str = "https://fhir.epic.com/interconnect-fhir-oauth/api/FHIR/R4"
    epic_client_id: Optional[str] = None
    epic_private_key_path: Optional[str] = None

    # REDCap
    redcap_api_url: Optional[str] = None
    redcap_api_token: Optional[str] = None

    # Security
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24

    # Extraction
    extraction_confidence_threshold: float = 0.85
    extraction_require_review_below: float = 0.95
    max_retries_per_extraction: int = 3

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache
def get_settings() -> Settings:
    """Get cached application settings."""
    return Settings()

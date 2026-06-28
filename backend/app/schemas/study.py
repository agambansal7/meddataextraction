"""Schemas for Study and Variable."""
from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID
from pydantic import BaseModel, Field

from app.models.study import StudyStatus, VariableType


class VariableCreate(BaseModel):
    """Schema for creating a new variable."""
    name: str = Field(..., min_length=1, max_length=100)
    display_name: Optional[str] = None
    description: Optional[str] = None
    variable_type: VariableType

    # Extraction configuration
    extraction_prompt: Optional[str] = None
    extraction_context: Optional[str] = None
    source_sections: Optional[List[str]] = None

    # Validation rules
    required: bool = False
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    allowed_values: Optional[List[Any]] = None
    validation_regex: Optional[str] = None
    unit: Optional[str] = None

    # REDCap mapping
    redcap_field_name: Optional[str] = None
    redcap_event_name: Optional[str] = None

    sort_order: int = 0


class VariableUpdate(BaseModel):
    """Schema for updating a variable."""
    name: Optional[str] = None
    display_name: Optional[str] = None
    description: Optional[str] = None
    variable_type: Optional[VariableType] = None
    extraction_prompt: Optional[str] = None
    extraction_context: Optional[str] = None
    source_sections: Optional[List[str]] = None
    required: Optional[bool] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    allowed_values: Optional[List[Any]] = None
    validation_regex: Optional[str] = None
    unit: Optional[str] = None
    redcap_field_name: Optional[str] = None
    redcap_event_name: Optional[str] = None
    sort_order: Optional[int] = None


class VariableResponse(BaseModel):
    """Schema for variable response."""
    id: UUID
    name: str
    display_name: Optional[str]
    description: Optional[str]
    variable_type: VariableType
    extraction_prompt: Optional[str]
    extraction_context: Optional[str]
    source_sections: Optional[List[str]]
    required: bool
    min_value: Optional[float]
    max_value: Optional[float]
    allowed_values: Optional[List[Any]]
    validation_regex: Optional[str]
    unit: Optional[str]
    redcap_field_name: Optional[str]
    redcap_event_name: Optional[str]
    sort_order: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class StudyCreate(BaseModel):
    """Schema for creating a new study."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    protocol_number: Optional[str] = None
    irb_number: Optional[str] = None
    disease_area: Optional[str] = None
    study_type: Optional[str] = None
    redcap_project_id: Optional[str] = None
    redcap_api_token: Optional[str] = None


class StudyUpdate(BaseModel):
    """Schema for updating a study."""
    name: Optional[str] = None
    description: Optional[str] = None
    protocol_number: Optional[str] = None
    irb_number: Optional[str] = None
    status: Optional[StudyStatus] = None
    disease_area: Optional[str] = None
    study_type: Optional[str] = None
    redcap_project_id: Optional[str] = None
    redcap_api_token: Optional[str] = None


class StudyResponse(BaseModel):
    """Schema for study response."""
    id: UUID
    name: str
    description: Optional[str]
    protocol_number: Optional[str]
    irb_number: Optional[str]
    status: StudyStatus
    disease_area: Optional[str]
    study_type: Optional[str]
    owner_id: UUID
    redcap_project_id: Optional[str]
    created_at: datetime
    updated_at: datetime
    variables: List[VariableResponse] = []

    class Config:
        from_attributes = True

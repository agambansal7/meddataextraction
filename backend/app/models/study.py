"""Study and Variable models for research data extraction."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, Boolean, DateTime, Integer, Float, ForeignKey, Enum as SQLEnum, JSON
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class StudyStatus(str, enum.Enum):
    """Study lifecycle status."""
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class VariableType(str, enum.Enum):
    """Supported variable data types."""
    TEXT = "text"
    NUMBER = "number"
    INTEGER = "integer"
    DATE = "date"
    DATETIME = "datetime"
    BOOLEAN = "boolean"
    CATEGORICAL = "categorical"
    MULTI_SELECT = "multi_select"


class Study(Base):
    """Research study definition."""

    __tablename__ = "studies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    protocol_number = Column(String(100))
    irb_number = Column(String(100))

    # Study configuration
    status = Column(SQLEnum(StudyStatus), default=StudyStatus.DRAFT)
    disease_area = Column(String(100))
    study_type = Column(String(100))  # retrospective, prospective, registry

    # Owner
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    owner = relationship("User", back_populates="studies")

    # Export configuration
    redcap_project_id = Column(String(100))
    redcap_api_token = Column(String(255))  # Encrypted in production

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    variables = relationship("Variable", back_populates="study", cascade="all, delete-orphan")
    patients = relationship("Patient", back_populates="study", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Study {self.name}>"


class Variable(Base):
    """Variable definition for data extraction."""

    __tablename__ = "variables"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    study_id = Column(UUID(as_uuid=True), ForeignKey("studies.id"), nullable=False)

    # Variable definition
    name = Column(String(100), nullable=False)
    display_name = Column(String(255))
    description = Column(Text)
    variable_type = Column(SQLEnum(VariableType), nullable=False)

    # Extraction configuration
    extraction_prompt = Column(Text)  # Custom prompt for Claude
    extraction_context = Column(Text)  # Additional context for extraction
    source_sections = Column(ARRAY(String))  # Which document sections to search

    # Validation rules
    required = Column(Boolean, default=False)
    min_value = Column(Float)
    max_value = Column(Float)
    allowed_values = Column(JSON)  # For categorical variables
    validation_regex = Column(String(500))
    unit = Column(String(50))

    # REDCap mapping
    redcap_field_name = Column(String(100))
    redcap_event_name = Column(String(100))

    # Display order
    sort_order = Column(Integer, default=0)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    study = relationship("Study", back_populates="variables")
    extraction_values = relationship("ExtractionValue", back_populates="variable")

    def __repr__(self):
        return f"<Variable {self.name}>"

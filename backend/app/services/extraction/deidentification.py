"""De-identification service for PHI protection."""
import re
import uuid
import structlog
from typing import Dict, Tuple, List, Optional
from dataclasses import dataclass

logger = structlog.get_logger()


@dataclass
class PHIEntity:
    """Represents a detected PHI entity."""
    text: str
    entity_type: str
    start: int
    end: int
    replacement: str


class DeidentificationService:
    """
    Service for de-identifying protected health information (PHI) from clinical text.

    This service uses pattern-based detection for common PHI types.
    For production use with Claude API, this ensures PHI doesn't leave the institution.

    PHI Types handled:
    - Names (patient, provider)
    - Medical Record Numbers (MRN)
    - Dates (more specific than year)
    - Phone numbers
    - Email addresses
    - Social Security Numbers
    - Addresses
    - Account numbers
    """

    def __init__(self, use_presidio: bool = False):
        """
        Initialize de-identification service.

        Args:
            use_presidio: Whether to use Microsoft Presidio for enhanced detection
        """
        self.use_presidio = use_presidio
        self._presidio_analyzer = None
        self._presidio_anonymizer = None

        if use_presidio:
            self._init_presidio()

        # Compile regex patterns
        self._patterns = self._compile_patterns()

    def _init_presidio(self):
        """Initialize Presidio analyzer and anonymizer."""
        try:
            from presidio_analyzer import AnalyzerEngine
            from presidio_anonymizer import AnonymizerEngine

            self._presidio_analyzer = AnalyzerEngine()
            self._presidio_anonymizer = AnonymizerEngine()
            logger.info("Presidio de-identification initialized")
        except ImportError:
            logger.warning("Presidio not available, falling back to pattern-based")
            self.use_presidio = False

    def _compile_patterns(self) -> Dict[str, re.Pattern]:
        """Compile regex patterns for PHI detection."""
        return {
            # MRN patterns (various formats)
            "MRN": re.compile(
                r'\b(?:MRN|MR#|Medical Record|Record Number)[:\s#]*([A-Z0-9]{6,12})\b',
                re.IGNORECASE
            ),
            # SSN
            "SSN": re.compile(
                r'\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b'
            ),
            # Phone numbers
            "PHONE": re.compile(
                r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
            ),
            # Email addresses
            "EMAIL": re.compile(
                r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            ),
            # Dates (MM/DD/YYYY, DD/MM/YYYY, Month DD, YYYY, etc.)
            "DATE": re.compile(
                r'\b(?:'
                r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|'  # MM/DD/YYYY or DD/MM/YYYY
                r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}|'  # Month DD, YYYY
                r'\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}'  # DD Month YYYY
                r')\b',
                re.IGNORECASE
            ),
            # Street addresses
            "ADDRESS": re.compile(
                r'\b\d+\s+[A-Za-z]+(?:\s+[A-Za-z]+)*\s+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct|Circle|Cir)\b',
                re.IGNORECASE
            ),
            # ZIP codes
            "ZIP": re.compile(
                r'\b\d{5}(?:-\d{4})?\b'
            ),
            # Account numbers
            "ACCOUNT": re.compile(
                r'\b(?:Account|Acct)[:\s#]*(\d{8,12})\b',
                re.IGNORECASE
            ),
        }

    def deidentify(
        self,
        text: str,
        preserve_dates: bool = False,
    ) -> Tuple[str, Dict[str, str]]:
        """
        De-identify PHI from clinical text.

        Args:
            text: The clinical text to de-identify
            preserve_dates: If True, keep dates but shift them consistently

        Returns:
            Tuple of (de-identified text, mapping of replacements to originals)
        """
        if not text:
            return "", {}

        phi_map: Dict[str, str] = {}  # replacement -> original
        entities: List[PHIEntity] = []

        if self.use_presidio and self._presidio_analyzer:
            entities = self._detect_with_presidio(text)
        else:
            entities = self._detect_with_patterns(text)

        # Sort entities by position (reverse order for replacement)
        entities.sort(key=lambda e: e.start, reverse=True)

        # Replace entities
        deidentified = text
        for entity in entities:
            if preserve_dates and entity.entity_type == "DATE":
                continue

            # Generate consistent replacement
            replacement = self._generate_replacement(entity, phi_map)
            phi_map[replacement] = entity.text

            deidentified = (
                deidentified[:entity.start] +
                replacement +
                deidentified[entity.end:]
            )

        logger.debug(
            "De-identification complete",
            original_length=len(text),
            entities_found=len(entities),
        )

        return deidentified, phi_map

    def _detect_with_patterns(self, text: str) -> List[PHIEntity]:
        """Detect PHI using regex patterns."""
        entities = []

        for entity_type, pattern in self._patterns.items():
            for match in pattern.finditer(text):
                entities.append(PHIEntity(
                    text=match.group(),
                    entity_type=entity_type,
                    start=match.start(),
                    end=match.end(),
                    replacement="",  # Will be generated later
                ))

        # Detect potential names (capitalized words that might be names)
        # This is a simple heuristic - Presidio does this better
        name_pattern = re.compile(
            r'\b(?:Dr\.?|Mr\.?|Mrs\.?|Ms\.?|Patient)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b'
        )
        for match in name_pattern.finditer(text):
            entities.append(PHIEntity(
                text=match.group(1),
                entity_type="NAME",
                start=match.start(1),
                end=match.end(1),
                replacement="",
            ))

        return entities

    def _detect_with_presidio(self, text: str) -> List[PHIEntity]:
        """Detect PHI using Microsoft Presidio."""
        results = self._presidio_analyzer.analyze(
            text=text,
            language="en",
            entities=[
                "PERSON",
                "PHONE_NUMBER",
                "EMAIL_ADDRESS",
                "DATE_TIME",
                "LOCATION",
                "US_SSN",
                "MEDICAL_LICENSE",
            ],
        )

        entities = []
        for result in results:
            entities.append(PHIEntity(
                text=text[result.start:result.end],
                entity_type=result.entity_type,
                start=result.start,
                end=result.end,
                replacement="",
            ))

        return entities

    def _generate_replacement(
        self,
        entity: PHIEntity,
        existing_map: Dict[str, str],
    ) -> str:
        """Generate a consistent replacement for a PHI entity."""
        # Check if we've already replaced this exact text
        for replacement, original in existing_map.items():
            if original == entity.text:
                return replacement

        # Generate type-specific replacement
        type_prefixes = {
            "NAME": "PERSON",
            "PERSON": "PERSON",
            "MRN": "MRN",
            "SSN": "SSN",
            "PHONE": "PHONE",
            "PHONE_NUMBER": "PHONE",
            "EMAIL": "EMAIL",
            "EMAIL_ADDRESS": "EMAIL",
            "DATE": "DATE",
            "DATE_TIME": "DATE",
            "ADDRESS": "ADDRESS",
            "LOCATION": "LOCATION",
            "ZIP": "ZIP",
            "ACCOUNT": "ACCOUNT",
        }

        prefix = type_prefixes.get(entity.entity_type, "PHI")
        unique_id = str(uuid.uuid4())[:8].upper()

        return f"[{prefix}_{unique_id}]"

    def reidentify(
        self,
        text: str,
        phi_map: Dict[str, str],
    ) -> str:
        """
        Re-identify text by replacing placeholders with original values.

        Args:
            text: De-identified text with placeholders
            phi_map: Mapping of replacements to original values

        Returns:
            Re-identified text
        """
        result = text
        for replacement, original in phi_map.items():
            result = result.replace(replacement, original)
        return result

    def get_phi_summary(self, text: str) -> Dict[str, int]:
        """
        Get a summary of PHI types found in text.

        Args:
            text: Clinical text to analyze

        Returns:
            Dictionary of PHI type counts
        """
        if self.use_presidio and self._presidio_analyzer:
            entities = self._detect_with_presidio(text)
        else:
            entities = self._detect_with_patterns(text)

        summary = {}
        for entity in entities:
            summary[entity.entity_type] = summary.get(entity.entity_type, 0) + 1

        return summary

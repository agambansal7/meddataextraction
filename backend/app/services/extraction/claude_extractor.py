"""Claude-based clinical data extraction with accuracy focus."""
import json
import re
import structlog
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.models.study import Variable, VariableType

logger = structlog.get_logger()
settings = get_settings()


class ClaudeExtractor:
    """
    Claude-powered clinical data extraction engine.

    Design principles for accuracy:
    1. Structured output with confidence scores
    2. Evidence-based extraction (cite source text)
    3. Multi-pass verification for critical variables
    4. Explicit handling of missing/uncertain data
    5. Validation against variable constraints
    """

    MODEL = "claude-sonnet-4-20250514"  # Best balance of accuracy and cost
    MAX_TOKENS = 4096
    TEMPERATURE = 0.0  # Deterministic for accuracy

    def __init__(self, api_key: Optional[str] = None):
        self.client = anthropic.Anthropic(api_key=api_key or settings.anthropic_api_key)
        self._token_usage = {"input": 0, "output": 0}

    def _build_system_prompt(self) -> str:
        """Build the system prompt for clinical data extraction."""
        return """You are a highly accurate clinical data extraction system. Your task is to extract specific variables from clinical documents with extreme precision.

CRITICAL RULES:
1. ACCURACY OVER COMPLETENESS: Only extract data you are confident about. It is better to return "NOT_FOUND" than to guess.

2. EVIDENCE REQUIRED: For every extracted value, you MUST provide the exact quote from the source text that supports it.

3. CONFIDENCE SCORING:
   - 1.0: Explicitly stated, unambiguous
   - 0.9: Clearly implied, very confident
   - 0.8: Reasonably confident, minor inference needed
   - 0.7: Moderate confidence, some ambiguity
   - Below 0.7: Return NOT_FOUND instead

4. HANDLING MISSING DATA:
   - NOT_FOUND: Information not present in the document
   - NOT_APPLICABLE: Question doesn't apply to this patient
   - UNCLEAR: Information is ambiguous or contradictory

5. DATE FORMATS: Always use ISO 8601 (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)

6. NUMERIC VALUES: Extract as numbers without units. Include unit separately if requested.

7. CATEGORICAL VALUES: Use exact values from the allowed list when provided.

8. NEGATION AWARENESS: Pay attention to negation (e.g., "no diabetes" means diabetes=false, not diabetes=true)

9. TEMPORAL CONTEXT: Consider whether the value is current, historical, or at a specific time point.

You must respond in valid JSON format only. No markdown, no explanations outside JSON."""

    def _build_extraction_prompt(
        self,
        variables: List[Variable],
        document_text: str,
        patient_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Build the extraction prompt for given variables."""
        variables_spec = []
        for var in variables:
            spec = {
                "name": var.name,
                "display_name": var.display_name or var.name,
                "type": var.variable_type.value,
                "description": var.description or "",
                "required": var.required,
            }

            if var.extraction_prompt:
                spec["extraction_hint"] = var.extraction_prompt

            if var.allowed_values:
                spec["allowed_values"] = var.allowed_values

            if var.unit:
                spec["expected_unit"] = var.unit

            if var.min_value is not None:
                spec["min_value"] = var.min_value

            if var.max_value is not None:
                spec["max_value"] = var.max_value

            variables_spec.append(spec)

        context_section = ""
        if patient_context:
            context_section = f"""
PATIENT CONTEXT (already known):
{json.dumps(patient_context, indent=2)}

Use this context to inform your extraction but still extract from the document.
"""

        return f"""Extract the following variables from the clinical document.

VARIABLES TO EXTRACT:
{json.dumps(variables_spec, indent=2)}

{context_section}

CLINICAL DOCUMENT:
---
{document_text}
---

Respond with a JSON object in this exact format:
{{
    "extractions": [
        {{
            "variable_name": "name of the variable",
            "value": "extracted value or NOT_FOUND/NOT_APPLICABLE/UNCLEAR",
            "confidence": 0.0 to 1.0,
            "evidence": "exact quote from document supporting this value",
            "evidence_location": "section or paragraph where found",
            "notes": "any clarifying notes about the extraction"
        }}
    ],
    "document_summary": "brief summary of document type and content",
    "extraction_quality": "overall assessment of extraction quality and any concerns"
}}

Extract each variable. If not found, set value to "NOT_FOUND" with confidence 0.0."""

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def extract(
        self,
        variables: List[Variable],
        document_text: str,
        patient_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Extract variables from clinical document using Claude.

        Args:
            variables: List of variables to extract
            document_text: The clinical document text
            patient_context: Optional known patient information

        Returns:
            Extraction results with values, confidence, and evidence
        """
        if not document_text or not document_text.strip():
            return {
                "extractions": [
                    {
                        "variable_name": var.name,
                        "value": "NOT_FOUND",
                        "confidence": 0.0,
                        "evidence": "",
                        "notes": "Empty document",
                    }
                    for var in variables
                ],
                "error": "Empty document provided",
            }

        system_prompt = self._build_system_prompt()
        extraction_prompt = self._build_extraction_prompt(
            variables, document_text, patient_context
        )

        try:
            response = self.client.messages.create(
                model=self.MODEL,
                max_tokens=self.MAX_TOKENS,
                temperature=self.TEMPERATURE,
                system=system_prompt,
                messages=[{"role": "user", "content": extraction_prompt}],
            )

            # Track token usage
            self._token_usage["input"] += response.usage.input_tokens
            self._token_usage["output"] += response.usage.output_tokens

            # Parse response
            content = response.content[0].text
            result = self._parse_extraction_response(content, variables)
            result["model"] = self.MODEL
            result["tokens"] = {
                "input": response.usage.input_tokens,
                "output": response.usage.output_tokens,
            }

            return result

        except anthropic.APIError as e:
            logger.error("Claude API error", error=str(e))
            raise
        except json.JSONDecodeError as e:
            logger.error("Failed to parse Claude response", error=str(e))
            return {
                "extractions": [],
                "error": f"Failed to parse response: {str(e)}",
            }

    def _parse_extraction_response(
        self,
        response_text: str,
        variables: List[Variable],
    ) -> Dict[str, Any]:
        """Parse and validate the extraction response."""
        # Try to extract JSON from response
        try:
            # Handle potential markdown code blocks
            if "```json" in response_text:
                match = re.search(r"```json\s*(.*?)\s*```", response_text, re.DOTALL)
                if match:
                    response_text = match.group(1)
            elif "```" in response_text:
                match = re.search(r"```\s*(.*?)\s*```", response_text, re.DOTALL)
                if match:
                    response_text = match.group(1)

            result = json.loads(response_text)
        except json.JSONDecodeError:
            # Try to salvage partial JSON
            logger.warning("Attempting to salvage malformed JSON response")
            result = {"extractions": [], "error": "Malformed response"}

        # Validate and normalize extractions
        var_map = {v.name: v for v in variables}
        validated_extractions = []

        for extraction in result.get("extractions", []):
            var_name = extraction.get("variable_name")
            if var_name not in var_map:
                continue

            variable = var_map[var_name]
            validated = self._validate_extraction(extraction, variable)
            validated_extractions.append(validated)

        # Add NOT_FOUND for missing variables
        extracted_names = {e["variable_name"] for e in validated_extractions}
        for var in variables:
            if var.name not in extracted_names:
                validated_extractions.append({
                    "variable_name": var.name,
                    "value": "NOT_FOUND",
                    "confidence": 0.0,
                    "evidence": "",
                    "notes": "Variable not returned by extraction",
                })

        result["extractions"] = validated_extractions
        return result

    def _validate_extraction(
        self,
        extraction: Dict[str, Any],
        variable: Variable,
    ) -> Dict[str, Any]:
        """Validate and normalize a single extraction."""
        value = extraction.get("value")
        confidence = extraction.get("confidence", 0.0)
        validation_errors = []

        # Handle special values
        if value in ["NOT_FOUND", "NOT_APPLICABLE", "UNCLEAR", None]:
            return {
                **extraction,
                "value": value or "NOT_FOUND",
                "confidence": 0.0,
                "is_valid": True,
                "validation_errors": [],
            }

        # Type-specific validation
        normalized_value = value

        if variable.variable_type == VariableType.NUMBER:
            try:
                normalized_value = float(str(value).replace(",", ""))
                if variable.min_value is not None and normalized_value < variable.min_value:
                    validation_errors.append(f"Value {normalized_value} below minimum {variable.min_value}")
                if variable.max_value is not None and normalized_value > variable.max_value:
                    validation_errors.append(f"Value {normalized_value} above maximum {variable.max_value}")
            except ValueError:
                validation_errors.append(f"Cannot convert '{value}' to number")
                normalized_value = None

        elif variable.variable_type == VariableType.INTEGER:
            try:
                normalized_value = int(float(str(value).replace(",", "")))
                if variable.min_value is not None and normalized_value < variable.min_value:
                    validation_errors.append(f"Value {normalized_value} below minimum {variable.min_value}")
                if variable.max_value is not None and normalized_value > variable.max_value:
                    validation_errors.append(f"Value {normalized_value} above maximum {variable.max_value}")
            except ValueError:
                validation_errors.append(f"Cannot convert '{value}' to integer")
                normalized_value = None

        elif variable.variable_type == VariableType.DATE:
            normalized_value = self._parse_date(value)
            if normalized_value is None:
                validation_errors.append(f"Cannot parse date '{value}'")

        elif variable.variable_type == VariableType.BOOLEAN:
            normalized_value = self._parse_boolean(value)
            if normalized_value is None:
                validation_errors.append(f"Cannot parse boolean '{value}'")

        elif variable.variable_type == VariableType.CATEGORICAL:
            if variable.allowed_values and value not in variable.allowed_values:
                # Try case-insensitive match
                lower_map = {str(v).lower(): v for v in variable.allowed_values}
                if str(value).lower() in lower_map:
                    normalized_value = lower_map[str(value).lower()]
                else:
                    validation_errors.append(
                        f"Value '{value}' not in allowed values: {variable.allowed_values}"
                    )

        # Regex validation
        if variable.validation_regex and normalized_value:
            if not re.match(variable.validation_regex, str(normalized_value)):
                validation_errors.append(f"Value doesn't match pattern {variable.validation_regex}")

        return {
            **extraction,
            "value": str(value) if value is not None else None,
            "value_normalized": str(normalized_value) if normalized_value is not None else None,
            "confidence": confidence,
            "is_valid": len(validation_errors) == 0,
            "validation_errors": validation_errors,
        }

    def _parse_date(self, value: str) -> Optional[str]:
        """Parse various date formats to ISO 8601."""
        if not value:
            return None

        date_formats = [
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%SZ",
            "%m/%d/%Y",
            "%m/%d/%y",
            "%d/%m/%Y",
            "%B %d, %Y",
            "%b %d, %Y",
            "%d %B %Y",
            "%d %b %Y",
        ]

        for fmt in date_formats:
            try:
                dt = datetime.strptime(str(value).strip(), fmt)
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue

        return None

    def _parse_boolean(self, value: Any) -> Optional[bool]:
        """Parse various boolean representations."""
        if isinstance(value, bool):
            return value

        str_value = str(value).lower().strip()

        true_values = {"true", "yes", "1", "positive", "present", "y", "t"}
        false_values = {"false", "no", "0", "negative", "absent", "n", "f"}

        if str_value in true_values:
            return True
        elif str_value in false_values:
            return False

        return None

    async def verify_extraction(
        self,
        extraction: Dict[str, Any],
        variable: Variable,
        document_text: str,
    ) -> Dict[str, Any]:
        """
        Perform a second-pass verification of a critical extraction.

        This is used for high-stakes variables or low-confidence extractions.
        """
        verification_prompt = f"""You are verifying a clinical data extraction. Review the extracted value and determine if it is correct.

VARIABLE: {variable.display_name or variable.name}
DESCRIPTION: {variable.description or "N/A"}
TYPE: {variable.variable_type.value}

EXTRACTED VALUE: {extraction.get("value")}
CONFIDENCE: {extraction.get("confidence")}
EVIDENCE: {extraction.get("evidence")}

DOCUMENT:
---
{document_text[:8000]}  # Truncate for token limits
---

Respond in JSON:
{{
    "is_correct": true/false,
    "corrected_value": "only if incorrect, otherwise null",
    "verification_confidence": 0.0 to 1.0,
    "reasoning": "explanation of your verification"
}}"""

        response = self.client.messages.create(
            model=self.MODEL,
            max_tokens=1024,
            temperature=0.0,
            system="You are a clinical data verification system. Be precise and conservative.",
            messages=[{"role": "user", "content": verification_prompt}],
        )

        try:
            content = response.content[0].text
            if "```json" in content:
                match = re.search(r"```json\s*(.*?)\s*```", content, re.DOTALL)
                if match:
                    content = match.group(1)

            verification = json.loads(content)

            if not verification.get("is_correct") and verification.get("corrected_value"):
                extraction["value"] = verification["corrected_value"]
                extraction["verified"] = True
                extraction["verification_reasoning"] = verification.get("reasoning")

            extraction["verification_confidence"] = verification.get("verification_confidence")

            return extraction

        except (json.JSONDecodeError, KeyError) as e:
            logger.warning("Verification parsing failed", error=str(e))
            return extraction

    def get_token_usage(self) -> Dict[str, int]:
        """Get cumulative token usage."""
        return self._token_usage.copy()

    def reset_token_usage(self):
        """Reset token usage counters."""
        self._token_usage = {"input": 0, "output": 0}

"""Validation service for extracted clinical data."""
import re
import structlog
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, date

from app.models.study import Variable, VariableType

logger = structlog.get_logger()


class ExtractionValidator:
    """
    Validates extracted clinical data against variable definitions.

    Validation rules:
    1. Type validation (number, date, boolean, etc.)
    2. Range validation (min/max values)
    3. Allowed values (categorical variables)
    4. Pattern matching (regex validation)
    5. Required field validation
    6. Clinical plausibility checks
    """

    # Clinical plausibility ranges for common variables
    CLINICAL_RANGES = {
        "age": (0, 120),
        "weight_kg": (0.5, 500),
        "weight_lb": (1, 1100),
        "height_cm": (30, 280),
        "height_in": (12, 110),
        "bmi": (10, 100),
        "heart_rate": (20, 300),
        "systolic_bp": (40, 300),
        "diastolic_bp": (20, 200),
        "temperature_c": (25, 45),
        "temperature_f": (77, 113),
        "oxygen_saturation": (0, 100),
        "hemoglobin": (1, 25),
        "hematocrit": (5, 75),
        "creatinine": (0.1, 30),
        "glucose": (10, 1500),
        "sodium": (100, 180),
        "potassium": (1, 10),
        "ejection_fraction": (5, 90),
        "lvef": (5, 90),
    }

    def validate_extraction(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[Any]]:
        """
        Validate an extracted value against variable definition.

        Args:
            value: The extracted value
            variable: The variable definition

        Returns:
            Tuple of (is_valid, list of errors, normalized value)
        """
        errors = []
        normalized_value = value

        # Handle special values
        if value in ["NOT_FOUND", "NOT_APPLICABLE", "UNCLEAR", None]:
            if variable.required and value == "NOT_FOUND":
                errors.append(f"Required variable '{variable.name}' not found")
                return False, errors, None
            return True, [], value

        # Type-specific validation
        if variable.variable_type == VariableType.NUMBER:
            valid, err, normalized = self._validate_number(value, variable)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        elif variable.variable_type == VariableType.INTEGER:
            valid, err, normalized = self._validate_integer(value, variable)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        elif variable.variable_type == VariableType.DATE:
            valid, err, normalized = self._validate_date(value, variable)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        elif variable.variable_type == VariableType.DATETIME:
            valid, err, normalized = self._validate_datetime(value, variable)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        elif variable.variable_type == VariableType.BOOLEAN:
            valid, err, normalized = self._validate_boolean(value)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        elif variable.variable_type == VariableType.CATEGORICAL:
            valid, err, normalized = self._validate_categorical(value, variable)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        elif variable.variable_type == VariableType.MULTI_SELECT:
            valid, err, normalized = self._validate_multi_select(value, variable)
            if not valid:
                errors.extend(err)
            normalized_value = normalized

        # Regex validation
        if variable.validation_regex and normalized_value:
            if not re.match(variable.validation_regex, str(normalized_value)):
                errors.append(f"Value does not match pattern: {variable.validation_regex}")

        # Clinical plausibility check
        plausibility_errors = self._check_clinical_plausibility(
            normalized_value, variable
        )
        errors.extend(plausibility_errors)

        return len(errors) == 0, errors, normalized_value

    def _validate_number(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[float]]:
        """Validate numeric value."""
        errors = []

        try:
            # Handle string inputs
            if isinstance(value, str):
                # Remove common units and formatting
                cleaned = re.sub(r'[^\d.\-,]', '', value.replace(',', ''))
                num_value = float(cleaned)
            else:
                num_value = float(value)

            # Range validation
            if variable.min_value is not None and num_value < variable.min_value:
                errors.append(f"Value {num_value} is below minimum {variable.min_value}")

            if variable.max_value is not None and num_value > variable.max_value:
                errors.append(f"Value {num_value} is above maximum {variable.max_value}")

            return len(errors) == 0, errors, num_value

        except (ValueError, TypeError) as e:
            return False, [f"Cannot convert '{value}' to number: {str(e)}"], None

    def _validate_integer(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[int]]:
        """Validate integer value."""
        valid, errors, num_value = self._validate_number(value, variable)

        if num_value is not None:
            int_value = int(round(num_value))
            if abs(num_value - int_value) > 0.01:
                errors.append(f"Value {num_value} is not an integer")
            return len(errors) == 0, errors, int_value

        return False, errors, None

    def _validate_date(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[str]]:
        """Validate date value."""
        errors = []

        if isinstance(value, (date, datetime)):
            return True, [], value.strftime("%Y-%m-%d")

        if not isinstance(value, str):
            return False, [f"Cannot parse date from type {type(value)}"], None

        # Try various date formats
        date_formats = [
            "%Y-%m-%d",
            "%m/%d/%Y",
            "%m/%d/%y",
            "%d/%m/%Y",
            "%Y/%m/%d",
            "%B %d, %Y",
            "%b %d, %Y",
            "%d %B %Y",
            "%d %b %Y",
            "%Y%m%d",
        ]

        for fmt in date_formats:
            try:
                parsed = datetime.strptime(value.strip(), fmt)
                return True, [], parsed.strftime("%Y-%m-%d")
            except ValueError:
                continue

        return False, [f"Cannot parse date from '{value}'"], None

    def _validate_datetime(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[str]]:
        """Validate datetime value."""
        if isinstance(value, datetime):
            return True, [], value.isoformat()

        if isinstance(value, date):
            return True, [], datetime.combine(value, datetime.min.time()).isoformat()

        if not isinstance(value, str):
            return False, [f"Cannot parse datetime from type {type(value)}"], None

        datetime_formats = [
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y %I:%M %p",
        ]

        for fmt in datetime_formats:
            try:
                parsed = datetime.strptime(value.strip(), fmt)
                return True, [], parsed.isoformat()
            except ValueError:
                continue

        # Fall back to date-only parsing
        valid, errors, date_str = self._validate_date(value, variable)
        if valid and date_str:
            return True, [], f"{date_str}T00:00:00"

        return False, [f"Cannot parse datetime from '{value}'"], None

    def _validate_boolean(
        self,
        value: Any,
    ) -> Tuple[bool, List[str], Optional[bool]]:
        """Validate boolean value."""
        if isinstance(value, bool):
            return True, [], value

        if isinstance(value, (int, float)):
            return True, [], bool(value)

        if isinstance(value, str):
            lower = value.lower().strip()
            true_values = {"true", "yes", "1", "y", "t", "positive", "present", "+"}
            false_values = {"false", "no", "0", "n", "f", "negative", "absent", "-"}

            if lower in true_values:
                return True, [], True
            elif lower in false_values:
                return True, [], False

        return False, [f"Cannot parse boolean from '{value}'"], None

    def _validate_categorical(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[str]]:
        """Validate categorical value against allowed values."""
        if not variable.allowed_values:
            # No restrictions
            return True, [], str(value)

        str_value = str(value).strip()

        # Exact match
        if str_value in variable.allowed_values:
            return True, [], str_value

        # Case-insensitive match
        lower_map = {str(v).lower(): v for v in variable.allowed_values}
        if str_value.lower() in lower_map:
            return True, [], lower_map[str_value.lower()]

        # Fuzzy match for minor typos (if value is close to an allowed value)
        for allowed in variable.allowed_values:
            if self._is_similar(str_value, str(allowed)):
                return True, [f"Fuzzy matched '{value}' to '{allowed}'"], str(allowed)

        return False, [
            f"Value '{value}' not in allowed values: {variable.allowed_values}"
        ], str_value

    def _validate_multi_select(
        self,
        value: Any,
        variable: Variable,
    ) -> Tuple[bool, List[str], Optional[List[str]]]:
        """Validate multi-select value."""
        errors = []

        # Parse value into list
        if isinstance(value, list):
            values = value
        elif isinstance(value, str):
            # Split by common delimiters
            values = [v.strip() for v in re.split(r'[,;|]', value) if v.strip()]
        else:
            return False, [f"Cannot parse multi-select from {type(value)}"], None

        # Validate each value
        if variable.allowed_values:
            normalized = []
            for v in values:
                valid, err, norm = self._validate_categorical(
                    v,
                    variable,
                )
                if valid:
                    normalized.append(norm)
                else:
                    errors.extend(err)
            return len(errors) == 0, errors, normalized

        return True, [], values

    def _is_similar(self, s1: str, s2: str, threshold: float = 0.85) -> bool:
        """Check if two strings are similar using Levenshtein distance."""
        if not s1 or not s2:
            return False

        s1, s2 = s1.lower(), s2.lower()
        if s1 == s2:
            return True

        # Simple Levenshtein distance
        len1, len2 = len(s1), len(s2)
        if abs(len1 - len2) > max(len1, len2) * (1 - threshold):
            return False

        matrix = [[0] * (len2 + 1) for _ in range(len1 + 1)]
        for i in range(len1 + 1):
            matrix[i][0] = i
        for j in range(len2 + 1):
            matrix[0][j] = j

        for i in range(1, len1 + 1):
            for j in range(1, len2 + 1):
                cost = 0 if s1[i-1] == s2[j-1] else 1
                matrix[i][j] = min(
                    matrix[i-1][j] + 1,
                    matrix[i][j-1] + 1,
                    matrix[i-1][j-1] + cost,
                )

        distance = matrix[len1][len2]
        similarity = 1 - (distance / max(len1, len2))
        return similarity >= threshold

    def _check_clinical_plausibility(
        self,
        value: Any,
        variable: Variable,
    ) -> List[str]:
        """Check if value is clinically plausible."""
        warnings = []

        if value is None or variable.variable_type not in [
            VariableType.NUMBER,
            VariableType.INTEGER,
        ]:
            return warnings

        try:
            num_value = float(value)
        except (ValueError, TypeError):
            return warnings

        # Check against known clinical ranges
        var_lower = variable.name.lower().replace("_", "").replace("-", "")

        for name_pattern, (min_val, max_val) in self.CLINICAL_RANGES.items():
            pattern_clean = name_pattern.replace("_", "")
            if pattern_clean in var_lower or var_lower in pattern_clean:
                if num_value < min_val or num_value > max_val:
                    warnings.append(
                        f"Value {num_value} outside typical clinical range "
                        f"for {name_pattern} ({min_val}-{max_val})"
                    )
                break

        return warnings

    def validate_extraction_batch(
        self,
        extractions: List[Dict[str, Any]],
        variables: List[Variable],
    ) -> Dict[str, Any]:
        """
        Validate a batch of extractions.

        Returns:
            Summary of validation results
        """
        var_map = {v.name: v for v in variables}
        results = {
            "total": len(extractions),
            "valid": 0,
            "invalid": 0,
            "warnings": 0,
            "details": [],
        }

        for extraction in extractions:
            var_name = extraction.get("variable_name")
            value = extraction.get("value")

            if var_name not in var_map:
                results["details"].append({
                    "variable_name": var_name,
                    "status": "error",
                    "message": "Unknown variable",
                })
                results["invalid"] += 1
                continue

            variable = var_map[var_name]
            is_valid, errors, normalized = self.validate_extraction(value, variable)

            if is_valid:
                results["valid"] += 1
                if errors:  # Warnings
                    results["warnings"] += 1
            else:
                results["invalid"] += 1

            results["details"].append({
                "variable_name": var_name,
                "original_value": value,
                "normalized_value": normalized,
                "is_valid": is_valid,
                "errors": errors,
            })

        return results

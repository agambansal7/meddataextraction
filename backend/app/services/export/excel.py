"""Excel export service for clinical research data."""
import io
import structlog
from typing import List, Dict, Any, Optional
from datetime import datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows

logger = structlog.get_logger()


class ExcelExporter:
    """
    Service for exporting extracted data to Excel format.

    Creates formatted Excel files with:
    - Summary sheet with study metadata
    - Data sheet with extracted values
    - Variables sheet with definitions
    - Review sheet for flagged items
    """

    # Style definitions
    HEADER_FONT = Font(bold=True, color="FFFFFF")
    HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    REVIEW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
    ERROR_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    THIN_BORDER = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    def export_study_data(
        self,
        study: Dict[str, Any],
        patients: List[Dict[str, Any]],
        variables: List[Dict[str, Any]],
        extractions: List[Dict[str, Any]],
        include_evidence: bool = False,
    ) -> bytes:
        """
        Export complete study data to Excel.

        Args:
            study: Study metadata
            patients: List of patient records
            variables: List of variable definitions
            extractions: List of extraction results
            include_evidence: Whether to include evidence text

        Returns:
            Excel file as bytes
        """
        wb = Workbook()

        # Remove default sheet
        wb.remove(wb.active)

        # Add sheets
        self._add_summary_sheet(wb, study, patients, extractions)
        self._add_data_sheet(wb, patients, variables, extractions, include_evidence)
        self._add_variables_sheet(wb, variables)
        self._add_review_sheet(wb, extractions, variables)

        # Save to bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        return output.getvalue()

    def _add_summary_sheet(
        self,
        wb: Workbook,
        study: Dict[str, Any],
        patients: List[Dict[str, Any]],
        extractions: List[Dict[str, Any]],
    ):
        """Add summary sheet with study metadata."""
        ws = wb.create_sheet("Summary")

        # Study info
        ws["A1"] = "Study Information"
        ws["A1"].font = Font(bold=True, size=14)
        ws.merge_cells("A1:B1")

        info_rows = [
            ("Study Name:", study.get("name", "")),
            ("Description:", study.get("description", "")),
            ("Protocol Number:", study.get("protocol_number", "")),
            ("IRB Number:", study.get("irb_number", "")),
            ("Disease Area:", study.get("disease_area", "")),
            ("Study Type:", study.get("study_type", "")),
            ("Export Date:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ]

        for i, (label, value) in enumerate(info_rows, start=3):
            ws[f"A{i}"] = label
            ws[f"A{i}"].font = Font(bold=True)
            ws[f"B{i}"] = value

        # Statistics
        ws["A12"] = "Extraction Statistics"
        ws["A12"].font = Font(bold=True, size=14)
        ws.merge_cells("A12:B12")

        total_patients = len(patients)
        completed = sum(1 for e in extractions if e.get("status") == "completed")
        needs_review = sum(
            1 for e in extractions
            for v in e.get("values", [])
            if v.get("needs_review")
        )

        stats_rows = [
            ("Total Patients:", total_patients),
            ("Extractions Completed:", completed),
            ("Values Needing Review:", needs_review),
            ("Average Confidence:", self._calc_avg_confidence(extractions)),
        ]

        for i, (label, value) in enumerate(stats_rows, start=14):
            ws[f"A{i}"] = label
            ws[f"A{i}"].font = Font(bold=True)
            ws[f"B{i}"] = value

        # Adjust column widths
        ws.column_dimensions["A"].width = 25
        ws.column_dimensions["B"].width = 50

    def _add_data_sheet(
        self,
        wb: Workbook,
        patients: List[Dict[str, Any]],
        variables: List[Dict[str, Any]],
        extractions: List[Dict[str, Any]],
        include_evidence: bool,
    ):
        """Add main data sheet with extracted values."""
        ws = wb.create_sheet("Data")

        # Build header row
        headers = ["Patient ID", "Study ID"]
        for var in variables:
            headers.append(var.get("display_name") or var.get("name"))
            if include_evidence:
                headers.append(f"{var.get('name')}_evidence")
                headers.append(f"{var.get('name')}_confidence")

        # Write headers
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = self.HEADER_FONT
            cell.fill = self.HEADER_FILL
            cell.alignment = Alignment(horizontal="center")
            cell.border = self.THIN_BORDER

        # Build patient -> extraction lookup
        extraction_map = {
            str(e.get("patient_id")): e for e in extractions
        }

        # Write data rows
        for row_idx, patient in enumerate(patients, start=2):
            patient_id = str(patient.get("id"))
            extraction = extraction_map.get(patient_id, {})

            # Patient identifiers
            ws.cell(row=row_idx, column=1, value=patient_id).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=2, value=patient.get("study_id_number", "")).border = self.THIN_BORDER

            # Build value lookup
            value_map = {
                v.get("variable_name"): v
                for v in extraction.get("values", [])
            }

            # Write variable values
            col_idx = 3
            for var in variables:
                var_name = var.get("name")
                value_data = value_map.get(var_name, {})

                value = value_data.get("reviewed_value") or value_data.get("value")
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.border = self.THIN_BORDER

                # Highlight cells needing review
                if value_data.get("needs_review"):
                    cell.fill = self.REVIEW_FILL
                elif value_data.get("validation_errors"):
                    cell.fill = self.ERROR_FILL

                col_idx += 1

                if include_evidence:
                    ws.cell(row=row_idx, column=col_idx, value=value_data.get("evidence_text", "")).border = self.THIN_BORDER
                    col_idx += 1
                    ws.cell(row=row_idx, column=col_idx, value=value_data.get("confidence")).border = self.THIN_BORDER
                    col_idx += 1

        # Freeze header row
        ws.freeze_panes = "A2"

        # Auto-adjust column widths (approximate)
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = 15

    def _add_variables_sheet(
        self,
        wb: Workbook,
        variables: List[Dict[str, Any]],
    ):
        """Add variables definition sheet."""
        ws = wb.create_sheet("Variables")

        headers = [
            "Name",
            "Display Name",
            "Type",
            "Required",
            "Description",
            "Allowed Values",
            "Min Value",
            "Max Value",
            "Unit",
        ]

        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = self.HEADER_FONT
            cell.fill = self.HEADER_FILL
            cell.border = self.THIN_BORDER

        for row_idx, var in enumerate(variables, start=2):
            ws.cell(row=row_idx, column=1, value=var.get("name")).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=2, value=var.get("display_name")).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=3, value=var.get("variable_type")).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=4, value="Yes" if var.get("required") else "No").border = self.THIN_BORDER
            ws.cell(row=row_idx, column=5, value=var.get("description")).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=6, value=str(var.get("allowed_values", ""))).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=7, value=var.get("min_value")).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=8, value=var.get("max_value")).border = self.THIN_BORDER
            ws.cell(row=row_idx, column=9, value=var.get("unit")).border = self.THIN_BORDER

        # Freeze header
        ws.freeze_panes = "A2"

    def _add_review_sheet(
        self,
        wb: Workbook,
        extractions: List[Dict[str, Any]],
        variables: List[Dict[str, Any]],
    ):
        """Add sheet with items needing review."""
        ws = wb.create_sheet("Review Required")

        headers = [
            "Patient ID",
            "Variable",
            "Extracted Value",
            "Confidence",
            "Evidence",
            "Validation Errors",
            "Reviewed Value",
            "Review Notes",
        ]

        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = self.HEADER_FONT
            cell.fill = self.HEADER_FILL
            cell.border = self.THIN_BORDER

        var_map = {v.get("id"): v.get("display_name") or v.get("name") for v in variables}
        row_idx = 2

        for extraction in extractions:
            patient_id = extraction.get("patient_id")

            for value in extraction.get("values", []):
                if not value.get("needs_review") and not value.get("validation_errors"):
                    continue

                ws.cell(row=row_idx, column=1, value=str(patient_id)).border = self.THIN_BORDER
                ws.cell(row=row_idx, column=2, value=var_map.get(value.get("variable_id"), value.get("variable_name"))).border = self.THIN_BORDER
                ws.cell(row=row_idx, column=3, value=value.get("value")).border = self.THIN_BORDER
                ws.cell(row=row_idx, column=4, value=value.get("confidence")).border = self.THIN_BORDER
                ws.cell(row=row_idx, column=5, value=value.get("evidence_text")).border = self.THIN_BORDER
                ws.cell(row=row_idx, column=6, value=str(value.get("validation_errors", []))).border = self.THIN_BORDER
                ws.cell(row=row_idx, column=7, value="").border = self.THIN_BORDER  # For manual entry
                ws.cell(row=row_idx, column=8, value="").border = self.THIN_BORDER  # For manual entry

                # Highlight row
                for col in range(1, 9):
                    ws.cell(row=row_idx, column=col).fill = self.REVIEW_FILL

                row_idx += 1

        # Freeze header
        ws.freeze_panes = "A2"

        # Adjust column widths
        ws.column_dimensions["E"].width = 50
        ws.column_dimensions["F"].width = 30

    def _calc_avg_confidence(self, extractions: List[Dict[str, Any]]) -> str:
        """Calculate average confidence across all extractions."""
        confidences = []
        for e in extractions:
            for v in e.get("values", []):
                if v.get("confidence") is not None:
                    confidences.append(v["confidence"])

        if not confidences:
            return "N/A"

        avg = sum(confidences) / len(confidences)
        return f"{avg:.1%}"

    def export_to_dataframe(
        self,
        patients: List[Dict[str, Any]],
        variables: List[Dict[str, Any]],
        extractions: List[Dict[str, Any]],
    ) -> pd.DataFrame:
        """
        Export data to a pandas DataFrame.

        Useful for further analysis or custom export formats.
        """
        # Build extraction lookup
        extraction_map = {
            str(e.get("patient_id")): e for e in extractions
        }

        rows = []
        var_names = [v.get("name") for v in variables]

        for patient in patients:
            patient_id = str(patient.get("id"))
            extraction = extraction_map.get(patient_id, {})

            row = {
                "patient_id": patient_id,
                "study_id": patient.get("study_id_number"),
            }

            value_map = {
                v.get("variable_name"): v
                for v in extraction.get("values", [])
            }

            for var_name in var_names:
                value_data = value_map.get(var_name, {})
                row[var_name] = value_data.get("reviewed_value") or value_data.get("value")
                row[f"{var_name}_confidence"] = value_data.get("confidence")

            rows.append(row)

        return pd.DataFrame(rows)

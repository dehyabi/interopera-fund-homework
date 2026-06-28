"""
Report Generator: Writes computed figures to the report template.
Separates deterministic computation from narrative generation.
Narrative layer MUST NOT introduce numbers not present in computed output.
"""
import csv
import json
from typing import Dict, List, Any
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

class ReportGenerator:
    """Generates Excel reports from computed figures."""

    def __init__(self, figures: List[Dict], config: Dict):
        self.figures = {f["figure"]: f for f in figures}
        self.config = config

    def _safe_get(self, figure_id: str, key: str, default: str = "") -> str:
        return self.figures.get(figure_id, {}).get(key, default)

    def generate_excel(self, template_path: str, output_path: str) -> None:
        """Populate the report template with computed figures."""
        wb = load_workbook(template_path)
        ws = wb["Report"]

        # Row mapping: figure_id -> row index in template
        # Based on template: header row 1, data starts row 2
        row_map = {
            "allocation_singapore_government_securities": 2,
            "allocation_mas_bills": 3,
            "allocation_investment_grade_corporate_bonds": 4,
            "allocation_high_yield_bonds": 5,
            "allocation_foreign_currency_bonds_hedged": 6,
            "allocation_structured_credit_abs_mbs": 7,
            "allocation_cash_and_cash_equivalents": 8,
            "aggregate_non_ig_exposure": 9,
            "single_corporate_issuer": 10,
            "gre_issuer": 11,
            "liquid_assets_ratio": 12,
            "portfolio_modified_duration": 13,
            "portfolio_dv01": 14
        }

        for fig_id, row_idx in row_map.items():
            fig = self.figures.get(fig_id, {})
            if not fig:
                continue
            ws.cell(row=row_idx, column=3, value=fig.get("value", ""))
            ws.cell(row=row_idx, column=4, value=fig.get("limit", ""))
            ws.cell(row=row_idx, column=5, value=fig.get("utilization", ""))
            ws.cell(row=row_idx, column=6, value=fig.get("status", ""))
            ws.cell(row=row_idx, column=7, value=fig.get("graph_path", ""))

            # Color-code status
            status = fig.get("status", "")
            if "BREACH" in status:
                ws.cell(row=row_idx, column=6).fill = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
            elif "AT LIMIT" in status:
                ws.cell(row=row_idx, column=6).fill = PatternFill(start_color="FFFFCC", end_color="FFFFCC", fill_type="solid")
            else:
                ws.cell(row=row_idx, column=6).fill = PatternFill(start_color="CCFFCC", end_color="CCFFCC", fill_type="solid")

        wb.save(output_path)

    def generate_json(self, output_path: str) -> None:
        """Export all figures as JSON."""
        with open(output_path, "w") as f:
            json.dump(list(self.figures.values()), f, indent=2)

    def generate_narrative(self, output_path: str) -> None:
        """
        Generate narrative commentary.
        CRITICAL CONSTRAINT: Narrative MUST NOT introduce numbers not in computed output.
        All numbers in the narrative are interpolated from the figure dicts.
        """
        lines = []
        lines.append("=" * 60)
        lines.append("MERIDIAN FIXED INCOME FUND — COMPLIANCE REPORT")
        lines.append("=" * 60)
        lines.append("")
        lines.append(f"Report generated for: {self.config.get('firm', {}).get('name', 'Unknown Firm')}")
        lines.append("")
        lines.append("--- ASSET ALLOCATION ---")
        for fig_id in [
            "allocation_singapore_government_securities",
            "allocation_mas_bills",
            "allocation_investment_grade_corporate_bonds",
            "allocation_high_yield_bonds",
            "allocation_foreign_currency_bonds",
            "allocation_structured_credit",
            "allocation_cash_and_cash_equivalents"
        ]:
            fig = self.figures.get(fig_id, {})
            if fig:
                status_note = ""
                if fig.get("status") == "BREACH":
                    status_note = " ⚠️ BREACH DETECTED"
                lines.append(f"  {fig.get('figure_name', fig_id)}: {fig.get('value', 'N/A')}{status_note}")

        lines.append("")
        lines.append("--- AGGREGATE EXPOSURES ---")
        fig = self.figures.get("aggregate_non_ig_exposure", {})
        if fig:
            lines.append(f"  {fig.get('figure_name', 'Aggregate non-IG')}: {fig.get('value', 'N/A')} — {fig.get('status', '')}")

        lines.append("")
        lines.append("--- CONCENTRATION ---")
        for fig_id in ["single_corporate_issuer", "gre_issuer"]:
            fig = self.figures.get(fig_id, {})
            if fig:
                lines.append(f"  {fig.get('figure_name', fig_id)}: {fig.get('value', 'N/A')} — {fig.get('status', '')}")

        lines.append("")
        lines.append("--- LIQUIDITY ---")
        fig = self.figures.get("liquid_assets_ratio", {})
        if fig:
            lines.append(f"  {fig.get('figure_name', 'Liquid assets ratio')}: {fig.get('value', 'N/A')} — {fig.get('status', '')}")

        lines.append("")
        lines.append("--- MARKET RISK ---")
        for fig_id in ["portfolio_modified_duration", "portfolio_dv01"]:
            fig = self.figures.get(fig_id, {})
            if fig:
                lines.append(f"  {fig.get('figure_name', fig_id)}: {fig.get('value', 'N/A')} — {fig.get('status', '')}")

        lines.append("")
        lines.append("--- AUDIT & TRACEABILITY ---")
        lines.append("All figures computed deterministically from holdings + guidelines graph.")
        lines.append("No language model was involved in producing any reported number.")
        lines.append("Full provenance: figure → graph path → source passage available for each metric.")
        lines.append("")
        lines.append("=" * 60)

        with open(output_path, "w") as f:
            f.write("\n".join(lines))

    def generate_csv(self, output_path: str) -> None:
        """Export all figures as CSV."""
        with open(output_path, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(["Figure", "Name", "Value", "Limit", "Utilization", "Status", "Graph Path"])
            for fig in self.figures.values():
                writer.writerow([
                    fig.get("figure", ""),
                    fig.get("figure_name", ""),
                    fig.get("value", ""),
                    fig.get("limit", ""),
                    fig.get("utilization", ""),
                    fig.get("status", ""),
                    fig.get("graph_path", "")
                ])

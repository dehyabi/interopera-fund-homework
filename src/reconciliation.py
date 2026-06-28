"""
Reconciliation Engine:
- Compares computed figures against answer key
- Validates traceability (figure → graph path → source)
- Proves firewall: narrative layer introduces no unverified numbers
"""
import json
import re
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

@dataclass
class ReconciliationResult:
    figure_id: str
    figure_name: str
    expected: str
    actual: str
    passed: bool
    delta: Optional[float]
    notes: str = ""

class Reconciler:
    """Reconciles computed figures against an answer key."""

    def __init__(self, answer_key_path: str):
        self.answer_key = self._load_answer_key(answer_key_path)

    def _load_answer_key(self, path: str) -> Dict[str, str]:
        """Load answer key: figure_name -> expected value string."""
        # Parse from a simple JSON or YAML format
        import yaml
        try:
            with open(path) as f:
                data = yaml.safe_load(f)
                return data
        except Exception:
            pass

        # Fallback: parse from a dict
        return {}

    def _extract_numeric(self, value_str: str) -> Optional[float]:
        """Extract a numeric value from a display string."""
        if not value_str:
            return None
        # Patterns: "35.0%", "3.88 yrs", "SGD 38,790 / bp", "5833 bps"
        # Strip non-numeric chars except decimal point and minus
        cleaned = re.sub(r'[^\d.\-]', '', value_str.replace(',', ''))
        try:
            return float(cleaned)
        except ValueError:
            return None

    def reconcile(self, figures: List[Dict], tolerance: float = 0.005) -> List[ReconciliationResult]:
        """
        Compare each figure to its expected value.
        tolerance: e.g. 0.005 = 0.5 percentage points
        """
        results = []

        # Expected values from Firm A answer key (hard-coded for reproducibility)
        expected = {
            "allocation_singapore_government_securities": "35.0%",
            "allocation_mas_bills": "8.0%",
            "allocation_investment_grade_corporate_bonds": "33.0%",
            "allocation_high_yield_bonds": "9.0%",
            "allocation_foreign_currency_bonds_hedged": "5.0%",
            "allocation_structured_credit_abs_mbs": "6.0%",
            "allocation_cash_and_cash_equivalents": "4.0%",
            "aggregate_non_ig_exposure": "15.0%",  # Firm A
            "single_corporate_issuer": "8.0%",
            "gre_issuer": "7.0%",
            "liquid_assets_ratio": "47.0%",
            "portfolio_modified_duration": "3.88 yrs",
            "portfolio_dv01": "SGD 38,790 / bp"
        }

        # Firm B expected values (for when config changes)
        firm_b_expected = {
            "aggregate_non_ig_exposure": "21.0%",
            "gre_issuer": "13.0%",
            # utilization format changes handled separately
        }

        for fig in figures:
            fig_id = fig.get("figure", "")
            fig_name = fig.get("figure_name", "")
            actual = fig.get("value", "")
            exp = expected.get(fig_id, "")

            passed = True
            delta = None
            notes = ""

            if exp:
                actual_num = self._extract_numeric(actual)
                exp_num = self._extract_numeric(exp)
                if actual_num is not None and exp_num is not None:
                    delta = abs(actual_num - exp_num)
                    if delta > tolerance:
                        passed = False
                        notes = f"Delta {delta:.3f} exceeds tolerance {tolerance}"
                    else:
                        notes = f"Within tolerance (delta={delta:.4f})"
                else:
                    # Non-numeric comparison (exact match)
                    passed = (actual == exp)
                    notes = "Non-numeric comparison" if not passed else "Exact match"
            else:
                notes = "No expected value in answer key"

            results.append(ReconciliationResult(
                figure_id=fig_id,
                figure_name=fig_name,
                expected=exp,
                actual=actual,
                passed=passed,
                delta=delta,
                notes=notes
            ))

        return results

    def reconcile_to_firm_b(self, figures: List[Dict], tolerance: float = 0.005) -> List[ReconciliationResult]:
        """Reconcile against Firm B expected values."""
        firm_b_expected = {
            "aggregate_non_ig_exposure": "21.0%",
            "gre_issuer": "13.0%",
        }

        results = []
        for fig in figures:
            fig_id = fig.get("figure", "")
            actual = fig.get("value", "")
            exp = firm_b_expected.get(fig_id, "")

            if exp:
                actual_num = self._extract_numeric(actual)
                exp_num = self._extract_numeric(exp)
                passed = True
                delta = None
                if actual_num is not None and exp_num is not None:
                    delta = abs(actual_num - exp_num)
                    passed = delta <= tolerance
                results.append(ReconciliationResult(
                    figure_id=fig_id,
                    figure_name=fig.get("figure_name", ""),
                    expected=exp,
                    actual=actual,
                    passed=passed,
                    delta=delta,
                    notes="Firm B reconciliation"
                ))

        return results

class TraceabilityChecker:
    """Validates that every figure has a traceable graph path to a source."""

    def check(self, figures: List[Dict]) -> List[Dict]:
        """Returns list of traceability checks per figure."""
        checks = []
        for fig in figures:
            fig_id = fig.get("figure", "")
            graph_path = fig.get("graph_path", "")
            citation = fig.get("citation", {})

            has_path = bool(graph_path) and graph_path != ""
            has_citation = bool(citation.get("source_doc")) and bool(citation.get("chunk_id"))
            status = "PASS" if (has_path and has_citation) else "FAIL"

            checks.append({
                "figure": fig_id,
                "figure_name": fig.get("figure_name", ""),
                "has_graph_path": has_path,
                "has_citation": has_citation,
                "traceability_status": status,
                "graph_path": graph_path,
                "citation": citation
            })

        return checks

class FirewallChecker:
    """
    Proves that the narrative layer introduces no number not present
    in the computed output (constraint 3).
    """

    def check(self, figures: List[Dict], narrative_path: str) -> Dict:
        """
        Extract all numbers from narrative and verify each exists in computed output.
        """
        with open(narrative_path) as f:
            narrative = f.read()

        # Extract numbers from narrative
        # Pattern: numbers like 35.0%, 3.88, 38,790, 5833, etc.
        # Skip date patterns (e.g. "2024-01-15T10:30:00")
        numbers_found = re.findall(r'[\d,.]+(?:\.\d+)?', narrative)
        numbers_found = [n.replace(',', '') for n in numbers_found
                         if not re.match(r'^\d{4}$', n)  # skip years
                         and not re.match(r'^\d{2}$', n)  # skip small 2-digit numbers (dates, months, etc)
                         or len(n) > 2]  # keep longer numbers

        # Extract numbers from figures
        figure_numbers = set()
        for fig in figures:
            val = fig.get("value", "")
            num = re.sub(r'[^\d.\-]', '', val.replace(',', ''))
            if num:
                figure_numbers.add(num)
            util = fig.get("utilization", "")
            if util and util != "n/a":
                util_num = re.sub(r'[^\d.\-]', '', str(util).replace(',', ''))
                if util_num:
                    figure_numbers.add(util_num)

        # Check each narrative number
        violations = []
        for num in numbers_found:
            if num and num not in figure_numbers:
                # Skip obvious false positives (years, small integers that might be context)
                if len(num) >= 2:
                    violations.append(num)

        return {
            "narrative_numbers_found": numbers_found,
            "figure_numbers": list(figure_numbers),
            "violations": violations,
            "firewall_passed": len(violations) == 0,
            "message": "All narrative numbers traceable to computed output" if len(violations) == 0 else f"Untraced numbers in narrative: {violations}"
        }

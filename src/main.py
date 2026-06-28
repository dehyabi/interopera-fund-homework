#!/usr/bin/env python3
"""
Main entry point for the Fund Compliance Reporting System.
Usage: python src/main.py --config config/firm_A_config.yaml --output output/
"""
import argparse
import json
import os
import sys
import yaml
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from knowledge_graph import KnowledgeGraph
from graph_builder import build_graph
from computation_engine import ComputationEngine
from report_generator import ReportGenerator
from reconciliation import Reconciler, TraceabilityChecker, FirewallChecker
from audit_log import AuditLog


def load_config(path: str) -> dict:
    """Load YAML configuration."""
    with open(path) as f:
        return yaml.safe_load(f)


def load_holdings(path: str) -> list:
    """Load holdings CSV."""
    import csv
    holdings = []
    with open(path, newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            holdings.append(row)
    return holdings


def run(config_path: str, output_dir: str, answer_key_path: str = None, verbose: bool = False):
    """Execute the full pipeline."""
    os.makedirs(output_dir, exist_ok=True)

    # --- Step 1: Load Configuration ---
    config = load_config(config_path)
    firm_name = config.get("firm", {}).get("name", "Unknown")
    if verbose:
        print(f"[INFO] Running for firm: {firm_name}")
        print(f"[INFO] Config: {config_path}")

    # --- Step 2: Build Knowledge Graph ---
    holdings_path = config.get("holdings_source", "sample_docs/sample_holdings.csv")
    graph, holdings = build_graph(config, holdings_path)

    graph_path = os.path.join(output_dir, "knowledge_graph.json")
    graph.save(graph_path)
    if verbose:
        print(f"[INFO] Knowledge graph: {len(graph.nodes)} nodes, {len(graph.edges)} edges")
        print(f"[INFO] Graph saved to: {graph_path}")

    # --- Step 3: Compute Figures ---
    engine = ComputationEngine(config, graph, holdings)
    figures = engine.compute_all()
    figures_dict = [f.to_dict() for f in figures]

    if verbose:
        print(f"[INFO] Computed {len(figures_dict)} figures")

    # --- Step 4: Generate Reports ---
    gen = ReportGenerator(figures_dict, config)

    # Excel report
    excel_path = os.path.join(output_dir, f"report_{firm_name.lower().replace(' ', '_')}.xlsx")
    gen.generate_excel("sample_docs/report_template.xlsx", excel_path)

    # JSON report
    json_path = os.path.join(output_dir, f"report_{firm_name.lower().replace(' ', '_')}.json")
    gen.generate_json(json_path)

    # CSV report
    csv_path = os.path.join(output_dir, f"report_{firm_name.lower().replace(' ', '_')}.csv")
    gen.generate_csv(csv_path)

    # Narrative
    narrative_path = os.path.join(output_dir, f"narrative_{firm_name.lower().replace(' ', '_')}.txt")
    gen.generate_narrative(narrative_path)

    if verbose:
        print(f"[INFO] Reports generated in: {output_dir}")

    # --- Step 5: Reconciliation ---
    if answer_key_path and os.path.exists(answer_key_path):
        reconciler = Reconciler(answer_key_path)
        results = reconciler.reconcile(figures_dict)
        if verbose:
            print("\n[RECONCILIATION]")
            for r in results:
                status = "✓" if r.passed else "✗"
                print(f"  {status} {r.figure_name}: expected={r.expected}, actual={r.actual}, delta={r.delta}, notes={r.notes}")

        # Save reconciliation report
        reconcil_path = os.path.join(output_dir, f"reconciliation_{firm_name.lower().replace(' ', '_')}.json")
        with open(reconcil_path, "w") as f:
            json.dump([{
                "figure_id": r.figure_id,
                "figure_name": r.figure_name,
                "expected": r.expected,
                "actual": r.actual,
                "passed": r.passed,
                "delta": r.delta,
                "notes": r.notes
            } for r in results], f, indent=2)

    # --- Step 6: Traceability Check ---
    trace_checker = TraceabilityChecker()
    trace_results = trace_checker.check(figures_dict)
    trace_path = os.path.join(output_dir, f"traceability_{firm_name.lower().replace(' ', '_')}.json")
    with open(trace_path, "w") as f:
        json.dump(trace_results, f, indent=2)
    if verbose:
        passed = sum(1 for t in trace_results if t["traceability_status"] == "PASS")
        print(f"\n[TRACEABILITY] {passed}/{len(trace_results)} figures traceable")

    # --- Step 7: Firewall Check ---
    fw_checker = FirewallChecker()
    fw_result = fw_checker.check(figures_dict, narrative_path)
    fw_path = os.path.join(output_dir, f"firewall_{firm_name.lower().replace(' ', '_')}.json")
    with open(fw_path, "w") as f:
        json.dump(fw_result, f, indent=2)
    if verbose:
        status = "✓ PASS" if fw_result["firewall_passed"] else "✗ FAIL"
        print(f"[FIREWALL] {status}: {fw_result['message']}")

    # --- Step 8: Audit Log ---
    audit_cfg = config.get("audit", {})
    audit_path = os.path.join(output_dir, "audit_log.jsonl")
    if audit_cfg.get("log_path"):
        audit_path = audit_cfg["log_path"]
        os.makedirs(os.path.dirname(audit_path) or ".", exist_ok=True)

    audit = AuditLog(audit_path)
    audit.log_graph_construction(
        graph_path=graph_path,
        node_count=len(graph.nodes),
        edge_count=len(graph.edges),
        config_file=config_path,
        source_docs=[config.get("guidelines_source", ""), holdings_path]
    )
    for fig in figures_dict:
        audit.log_figure_computation(
            figure_id=fig["figure"],
            figure_name=fig["figure_name"],
            value=fig["value"],
            status=fig["status"],
            graph_path=fig.get("graph_path", ""),
            config_file=config_path
        )
    audit.log_export(
        output_path=output_dir,
        format="multi",
        record_count=len(figures_dict),
        config_file=config_path
    )

    if verbose:
        print(f"\n[AUDIT] Log written to: {audit_path}")
        print("=" * 60)
        print(f"Done! Output in: {output_dir}")

    return figures_dict


def main():
    parser = argparse.ArgumentParser(description="Fund Compliance Reporting System")
    parser.add_argument("--config", required=True, help="Path to firm config YAML")
    parser.add_argument("--output", default="output", help="Output directory")
    parser.add_argument("--answer-key", default="sample_docs/firm_A_answer_key.xlsx", help="Answer key for reconciliation")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()

    # Convert answer key to a simple expected-values format
    # For now, we hard-code expected values in reconciler
    run(args.config, args.output, args.answer_key, args.verbose)


if __name__ == "__main__":
    main()

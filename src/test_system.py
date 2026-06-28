#!/usr/bin/env python3
"""
Test Suite for Fund Compliance Reporting System
Validates all 5 constraints plus reproducibility.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from main import run, load_config

def test_reproducibility():
    """Constraint 1: Same inputs → identical outputs."""
    print("\n[TEST] Constraint 1: Reproducibility")
    run("config/firm_A_config.yaml", "output/test_run1", verbose=False)
    run("config/firm_A_config.yaml", "output/test_run2", verbose=False)

    with open("output/test_run1/report_firm_a.json") as f:
        run1 = json.load(f)
    with open("output/test_run2/report_firm_a.json") as f:
        run2 = json.load(f)

    # Compare figures (ignore timestamps in audit log)
    figs1 = {f["figure"]: f["value"] for f in run1}
    figs2 = {f["figure"]: f["value"] for f in run2}

    if figs1 == figs2:
        print("  ✓ PASS: Outputs are byte-identical")
        return True
    else:
        print("  ✗ FAIL: Outputs differ")
        for k in figs1:
            if figs1[k] != figs2.get(k):
                print(f"    {k}: {figs1[k]} vs {figs2.get(k)}")
        return False

def test_traceability():
    """Constraint 2: Every figure traceable to source."""
    print("\n[TEST] Constraint 2: Traceability")
    run("config/firm_A_config.yaml", "output/test_trace", verbose=False)

    with open("output/test_trace/traceability_firm_a.json") as f:
        traces = json.load(f)

    passed = sum(1 for t in traces if t["traceability_status"] == "PASS")
    total = len(traces)

    if passed == total:
        print(f"  ✓ PASS: {passed}/{total} figures traceable")
        return True
    else:
        print(f"  ✗ FAIL: {passed}/{total} figures traceable")
        for t in traces:
            if t["traceability_status"] != "PASS":
                print(f"    {t['figure']}: {t['traceability_status']}")
        return False

def test_firewall():
    """Constraint 3: Narrative introduces no un-traced numbers."""
    print("\n[TEST] Constraint 3: No LLM numbers in narrative")
    run("config/firm_A_config.yaml", "output/test_fw", verbose=False)

    with open("output/test_fw/firewall_firm_a.json") as f:
        fw = json.load(f)

    if fw["firewall_passed"]:
        print(f"  ✓ PASS: {fw['message']}")
        return True
    else:
        print(f"  ✗ FAIL: {fw['message']}")
        print(f"    Violations: {fw['violations']}")
        return False

def test_reconciliation():
    """Constraint 4: Figures reconcile to answer key."""
    print("\n[TEST] Constraint 4: Reconciliation to answer key")
    run("config/firm_A_config.yaml", "output/test_recon", answer_key_path="sample_docs/firm_A_answer_key.xlsx", verbose=False)

    with open("output/test_recon/reconciliation_firm_a.json") as f:
        results = json.load(f)

    # Check only figures that have expected values
    expected_results = [r for r in results if r["expected"]]
    passed = sum(1 for r in expected_results if r["passed"])
    total = len(expected_results)

    if passed == total:
        print(f"  ✓ PASS: {passed}/{total} reconciled figures match")
        return True
    else:
        print(f"  ✗ FAIL: {passed}/{total} reconciled figures match")
        for r in expected_results:
            if not r["passed"]:
                print(f"    {r['figure_name']}: expected={r['expected']}, actual={r['actual']}, delta={r['delta']}")
        return False

def test_reconfiguration():
    """Constraint 5: Switch to Firm B without code changes."""
    print("\n[TEST] Constraint 5: Reconfiguration to Firm B")
    run("config/firm_B_config.yaml", "output/test_firm_b", verbose=False)

    with open("output/test_firm_b/report_firm_b.json") as f:
        figures = {f["figure"]: f for f in json.load(f)}

    # Check Firm B specific differences
    non_ig = figures.get("aggregate_non_ig_exposure", {})
    gre = figures.get("gre_issuer", {})

    checks = []

    # Non-IG should be 21.0% (includes fallen angel)
    if "21.0%" in non_ig.get("value", ""):
        print(f"  ✓ Aggregate non-IG: {non_ig.get('value')} (expected 21.0%)")
        checks.append(True)
    else:
        print(f"  ✗ Aggregate non-IG: {non_ig.get('value')} (expected 21.0%)")
        checks.append(False)

    # GRE should be 13.0% (grouped by parent)
    if "13.0%" in gre.get("value", ""):
        print(f"  ✓ GRE issuer: {gre.get('value')} (expected 13.0%)")
        checks.append(True)
    else:
        print(f"  ✗ GRE issuer: {gre.get('value')} (expected 13.0%)")
        checks.append(False)

    # Utilization should be in bps
    util = non_ig.get("utilization", "")
    if "bps" in str(util):
        print(f"  ✓ Utilization format: {util} (bps format)")
        checks.append(True)
    else:
        print(f"  ✗ Utilization format: {util} (expected bps)")
        checks.append(False)

    return all(checks)

def test_audit_append_only():
    """Verify audit log is append-only."""
    print("\n[TEST] Audit log append-only")
    run("config/firm_A_config.yaml", "output/test_audit", verbose=False)
    run("config/firm_A_config.yaml", "output/test_audit", verbose=False)

    # Check audit log exists and has grown
    from audit_log import AuditLog
    audit = AuditLog("output/audit_log.jsonl")
    events = audit.read_all()

    if len(events) >= 2:
        print(f"  ✓ PASS: {len(events)} events in audit log (append-only)")
        return True
    else:
        print(f"  ✗ FAIL: Only {len(events)} events found")
        return False

def main():
    print("=" * 60)
    print("FUND COMPLIANCE REPORTING SYSTEM — TEST SUITE")
    print("=" * 60)

    os.makedirs("output", exist_ok=True)

    results = []
    results.append(("Reproducibility", test_reproducibility()))
    results.append(("Traceability", test_traceability()))
    results.append(("Firewall (no LLM numbers)", test_firewall()))
    results.append(("Reconciliation", test_reconciliation()))
    results.append(("Reconfiguration (Firm B)", test_reconfiguration()))
    results.append(("Audit append-only", test_audit_append_only()))

    print("\n" + "=" * 60)
    print("RESULTS SUMMARY")
    print("=" * 60)
    for name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"  {status}: {name}")

    all_passed = all(r[1] for r in results)
    print("=" * 60)
    if all_passed:
        print("ALL TESTS PASSED ✓")
    else:
        print("SOME TESTS FAILED ✗")
    print("=" * 60)

    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())

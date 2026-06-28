# Request for Comments (RFC) — Fund Compliance Reporting System

## 1. Purpose

Design a system that produces fund compliance reports from portfolio holdings and investment guidelines, satisfying five hard constraints imposed by audit examiners and multiple client firms.

## 2. Constraints Analysis

### Constraint 1: Reproducibility
**Requirement:** Running the system twice on the same inputs yields identical figures.
**Approach:**
- All computation is deterministic: no randomness, no timestamps in computation, no external API calls during number generation.
- The `ComputationEngine` uses only the graph and holdings data. Same inputs → same outputs.
- Verified by: running twice and diffing the JSON output.

### Constraint 2: Traceability
**Requirement:** Every figure can be followed through the graph to its source passage.
**Approach:**
- Every node and edge carries `Provenance`: source document, page, chunk_id, ingestion time, confidence.
- Every computed figure emits a `graph_path` showing the traversal from figure to source.
- Every figure emits a `citation` with source_doc, page, chunk_id, and passage_summary.
- If a figure cannot be traced, it is returned as an error, not silently emitted.

**Example trace:**
```
figure: "aggregate_non_ig_exposure"
value: "15.0%"
graph_path: "(AssetClass:high_yield)-[:CONTRIBUTES_TO]->(Aggregate:non_ig)<-[:CONTRIBUTES_TO]-(AssetClass:structured_credit)"
citation: {
  source_doc: "sample_fund_guidelines.pdf",
  page: 2,
  chunk_id: "chunk_sec2_aggregate_note",
  passage_summary: "Aggregate exposure to non-investment-grade instruments..."
}
```

### Constraint 3: No LLM-Produced Numbers
**Requirement:** An auditor must verify no figure was produced or altered by the LLM.
**Approach:**
- **Structural guarantee:** The `ComputationEngine` does not import or call any LLM library. It is pure Python operating on the graph.
- **Boundary:** The LLM may write narrative commentary only. The narrative generator receives the computed figures dict and interpolates values. It never computes new numbers.
- **Verification:** The `FirewallChecker` parses the narrative text, extracts all numbers, and verifies each exists in the computed figure set. Any number not in the computed set = FAIL.
- **Audit:** The `AuditLog` records every figure computation with the config used, enabling replay.

### Constraint 4: Reconcile to Answer Key
**Requirement:** Output matches Firm A's answer key (exact or within stated tolerance).
**Approach:**
- The `Reconciler` compares each computed figure to the expected value from the answer key.
- Default tolerance: 0.005 (0.5 percentage points). This is justified because:
  - All inputs are integers (market values in SGD)
  - All computations are exact rational arithmetic (no floating point approximations in the logic)
  - The only source of variance would be rounding, which we control precisely
- Verification: run system twice, diff outputs, confirm byte-identical.

### Constraint 5: Reconfigurable to Firm B
**Requirement:** Switch to Firm B's method without editing engine code.
**Approach:**
- All computation rules are externalized into YAML configuration files.
- Firm A and Firm B each have their own config file.
- The engine reads the config at runtime and executes the same generic logic with different parameters.

**Firm B differences captured in config:**
1. `include_fallen_angels: true` + `fallen_angel_filter` → non-IG aggregate includes IG Corporate bonds downgraded below BBB-
2. `group_by_parent: true` → GRE concentration measured at parent issuer level
3. `utilization_format: "bps_truncated"` → utilization displayed in truncated basis points

## 3. Architecture Defense

### Why a Knowledge Graph?

The guidelines describe a web of relationships: limits belong to asset classes, risk metrics have thresholds, issuers roll up to parents. A graph naturally models these relationships. More importantly, an auditor needs to traverse these relationships to verify provenance. A flat table or spreadsheet cannot express multi-hop queries like "what is the breach action if portfolio duration exceeds its limit, and who is notified?"

### Why Rule-Based Extraction?

The project description mentions that entity/relationship extraction is error-prone. For this constrained domain (a single fund with ~10 asset classes and ~15 holdings), rule-based extraction from a structured config is more reliable than LLM extraction. The config file IS the extraction — there is no ambiguity. If the domain were larger (hundreds of funds), LLM extraction with human review gates would be appropriate.

### Why Append-Only Audit Log?

Regulatory examinations require proof that records were not altered after creation. An append-only log (JSON Lines) with no UPDATE/DELETE path in code satisfies this. The `AuditLog` class enforces this by design — it only implements `_append()`, never `_update()` or `_delete()`.

## 4. Implementation Summary

| Module | Purpose | Lines |
|--------|---------|-------|
| `knowledge_graph.py` | Graph data structure with provenance | ~150 |
| `graph_builder.py` | Ingest holdings + config into graph | ~200 |
| `computation_engine.py` | Deterministic figure computation | ~400 |
| `report_generator.py` | Excel/JSON/CSV/narrative output | ~150 |
| `reconciliation.py` | Reconciliation, traceability, firewall | ~200 |
| `audit_log.py` | Append-only audit logging | ~100 |
| `main.py` | CLI entry point | ~100 |

## 5. Running the System

```bash
# Setup
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Firm A
python src/main.py --config config/firm_A_config.yaml --output output/firm_a --verbose

# Firm B (same code, different config)
python src/main.py --config config/firm_B_config.yaml --output output/firm_b --verbose

# Verify reproducibility
python src/main.py --config config/firm_A_config.yaml --output output/firm_a_run2
diff output/firm_a/report_firm_a.json output/firm_a_run2/report_firm_a.json
```

## 6. Security Notes (for production)

- **Secrets:** API keys should be in environment variables or a secrets manager, not in config files.
- **Access control:** The audit log should be write-protected and readable only by audit roles.
- **Integrity:** Consider cryptographic hashing of audit log entries (e.g., Merkle tree) to detect tampering at the OS level.
- **Backup:** Audit logs should be replicated to a separate system.

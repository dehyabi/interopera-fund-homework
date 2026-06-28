# Phase 1 — Business Understanding, Architecture & Audit Events

## AS-IS / TO-BE Flow

### AS-IS (Current State)
1. Analyst reads guidelines PDF manually
2. Analyst pulls numbers from holdings snapshot
3. Analyst computes each allocation in Excel
4. Analyst types results into report template
5. Analyst reviews and signs off
6. Report sent to compliance

**Problems:**
- Slow and error-prone
- No reproducibility guarantee
- No audit trail for each number
- LLM involvement opaque
- Hard to defend in examination

### TO-BE (Proposed System)

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  Guidelines PDF │────▶│  Graph Builder  │────▶│  Knowledge Graph │
│  Holdings CSV   │     │  (rule-based)   │     │  (nodes + edges)│
└─────────────────┘     └─────────────────┘     └────────┬────────┘
                                                         │
                              ┌────────────────────────┘
                              ▼
                    ┌─────────────────┐
                    │ Human Review    │
                    │ Gate (optional) │
                    │ ─ verify graph  │
                    │   entities      │
                    └────────┬────────┘
                             │ auto-pass if
                             │ confidence=1.0
                             ▼
                    ┌─────────────────┐
                    │  Computation    │
                    │  Engine         │
                    │  (deterministic)│
                    │  ─ no LLM       │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Report Gen     │
                    │  ─ Excel        │
                    │  ─ JSON         │
                    │  ─ CSV          │
                    │  ─ Narrative    │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Reconciliation │
                    │  ─ vs answer key│
                    │  ─ traceability │
                    │  ─ firewall chk │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Human Sign-off │
                    │  (final gate)   │
                    └─────────────────┘
```

### Gates & Criteria

| Gate | Auto-pass Criterion | Human Review Trigger |
|------|--------------------|--------------------|
| Graph construction | `extraction_confidence == 1.0` and all rule-based | `extraction_confidence < 1.0` (LLM-extracted nodes) |
| Figure computation | All reconciliations pass within tolerance | Any delta exceeds tolerance |
| Firewall | No untraced numbers in narrative | Violation detected |
| Final sign-off | All checks green + traceability PASS | Any FAIL status |

### LLM Boundary (Constraint 3)

**The LLM MAY generate:**
- Narrative commentary (text only)
- Summary paragraphs
- Descriptive explanations

**The LLM MUST NOT generate:**
- Any numeric value used in reporting
- Any percentage, ratio, or metric
- Any rounded or formatted number
- Any value not already present in computed output

**Enforcement:** The `FirewallChecker` parses the narrative and verifies every number appears in the computed figure set. Any deviation = FAIL.

---

## Audit Event Catalogue

| Event | Trigger | Data Captured | Retention |
|-------|---------|---------------|-----------|
| `graph_construction` | Graph built from config + holdings | node_count, edge_count, config_file, source_docs, timestamp | 7 years |
| `figure_computation` | Each figure computed | figure_id, figure_name, value, status, graph_path, config_file | 7 years |
| `reconciliation` | Comparison to answer key | figure_id, expected, actual, passed, delta | 10 years |
| `config_change` | Firm config switched | old_config, new_config, reason, timestamp | 10 years |
| `export` | Report generated | output_path, format, record_count, config_file | 10 years |

### Immutability Guarantee

The audit log is stored as JSON Lines (`.jsonl`) — one JSON object per line, appended only.
There is **no UPDATE or DELETE path** in the `AuditLog` class.
The file is opened in append mode (`"a"`), and `fsync` is called after every write.

---

## Firm B Reconfiguration

Switching from Firm A to Firm B requires **zero code changes**:

```bash
# Firm A
python src/main.py --config config/firm_A_config.yaml --output output/firm_a

# Firm B
python src/main.py --config config/firm_B_config.yaml --output output/firm_b
```

The differences are captured entirely in YAML configuration:

| Difference | Firm A Config | Firm B Config |
|------------|--------------|--------------|
| Non-IG aggregate | Asset classes only | + fallen angels from IG Corporate |
| GRE concentration | Individual issuer | Grouped by `parent_issuer` |
| Utilization format | Percentage (58.3%) | Truncated basis points (5833 bps) |

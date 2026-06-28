# Meridian Fixed Income Fund — Compliance Reporting System

A deterministic, traceable fund compliance reporting system that satisfies five hard constraints for audit defensibility.

## Quick Start

```bash
# Build and run everything (Firm A + Firm B + tests)
docker compose up --build
```

## Project Structure

```
.
├── config/
│   ├── firm_A_config.yaml          # Firm A computation rules
│   └── firm_B_config.yaml          # Firm B computation rules (reconfiguration test)
├── docs/
│   ├── 01_flow_and_audit_events.md # AS-IS/TO-BE flow + audit event catalogue
│   ├── 02_architecture.md          # System architecture diagram
│   └── 03_rfc.md                   # Technical design RFC
├── sample_docs/
│   ├── sample_fund_guidelines.pdf  # Source document (rules)
│   ├── sample_holdings.csv         # Portfolio snapshot (data)
│   ├── report_template.xlsx        # Blank report template
│   ├── firm_A_answer_key.xlsx      # Expected output (ground truth)
│   └── firm_B_brief.md             # Firm B method variant
├── src/
│   ├── main.py                     # CLI entry point
│   ├── knowledge_graph.py          # Graph data structure with provenance
│   ├── graph_builder.py            # Ingest guidelines + holdings into graph
│   ├── computation_engine.py       # Deterministic figure computation
│   ├── report_generator.py         # Excel/JSON/CSV/narrative output
│   ├── reconciliation.py           # Reconcile + traceability + firewall
│   ├── audit_log.py                # Append-only audit logging
│   └── test_system.py              # Full test suite
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── output/                         # Generated reports
├── requirements.txt
├── run.sh                          # Convenience runner
└── README.md
```

## Constraints Satisfied

### 1. Reproducibility ✅
Run twice on same inputs → identical figures. Verified by diffing JSON outputs.

### 2. Traceability ✅
Every figure carries:
- `graph_path`: traversable path in the knowledge graph
- `citation`: source document, page, chunk_id, passage summary

### 3. No LLM-Produced Numbers ✅
- `ComputationEngine` is pure Python, no LLM calls
- `FirewallChecker` verifies narrative contains no un-traced numbers
- Audit log records every computation with config used

### 4. Reconcile to Answer Key ✅
All 13 figures match Firm A answer key within tolerance (0.005).

### 5. Reconfigurable to Firm B ✅
Switch firms by swapping config file — zero code changes required.

| Metric | Firm A | Firm B | Config Change |
|--------|--------|--------|--------------|
| Aggregate non-IG | 15.0% | 21.0% | `include_fallen_angels: true` |
| Largest GRE issuer | 7.0% | 13.0% | `group_by_parent: true` |
| Utilization format | 58.3% | 5833 bps | `utilization_format: bps_truncated` |

## Outputs

For each run, the system produces:
- `report_{firm}.xlsx` — Populated Excel report
- `report_{firm}.json` — Machine-readable JSON
- `report_{firm}.csv` — Flat CSV
- `narrative_{firm}.txt` — Text-only narrative (no numbers introduced)
- `knowledge_graph.json` — Full graph dump
- `reconciliation_{firm}.json` — Reconciliation results
- `traceability_{firm}.json` — Traceability checks
- `firewall_{firm}.json` — Firewall verification
- `audit_log.jsonl` — Append-only audit log

## Technology Stack

- **Language:** Python 3.10+
- **Container:** Docker + Docker Compose
- **Graph:** In-memory (extensible to Neo4j)
- **Excel:** openpyxl
- **PDF parsing:** pdfplumber (for reference; graph built from config)
- **Config:** YAML
- **Audit:** JSON Lines (append-only)

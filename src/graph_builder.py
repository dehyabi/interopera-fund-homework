"""
Graph Builder: Ingests guidelines and holdings into the knowledge graph.
Uses deterministic, rule-based extraction (no LLM for graph construction).
"""
import csv
from typing import Dict, List, Any
from knowledge_graph import KnowledgeGraph, Node, Edge, Provenance

def build_graph(config: Dict, holdings_path: str) -> KnowledgeGraph:
    """
    Build the knowledge graph from guidelines config and holdings CSV.
    All extraction is rule-based (no LLM), ensuring reproducibility.
    """
    graph = KnowledgeGraph()
    guidelines_doc = config.get("guidelines_source", "sample_docs/sample_fund_guidelines.pdf")

    # --- 1. Build Asset Class nodes and Limit nodes from config ---
    alloc_cfg = config.get("allocation_limits", {})
    for asset_class, limits in alloc_cfg.items():
        safe_id = asset_class.lower().replace(" ", "_").replace("&", "and")

        # Asset Class node
        ac_node = Node(
            id=f"ac_{safe_id}",
            label="AssetClass",
            properties={
                "name": asset_class,
                "type": "asset_class",
                "min_pct": limits.get("min_pct", 0),
                "max_pct": limits.get("max_pct", 1.0)
            },
            provenance=Provenance(
                source_doc=guidelines_doc,
                page=2,
                chunk_id=f"chunk_sec2_{safe_id}",
                extraction_confidence=1.0,
                extractor="rule_based"
            )
        )
        graph.add_node(ac_node)

        # Limit node
        limit_node = Node(
            id=f"limit_{safe_id}",
            label="Limit",
            properties={
                "asset_class": asset_class,
                "limit_type": "allocation",
                "min_pct": limits.get("min_pct", 0),
                "max_pct": limits.get("max_pct", 1.0)
            },
            provenance=Provenance(
                source_doc=guidelines_doc,
                page=2,
                chunk_id=f"chunk_sec2_{safe_id}",
                extraction_confidence=1.0,
                extractor="rule_based"
            )
        )
        graph.add_node(limit_node)

        # Edge: AssetClass -> HAS_LIMIT -> Limit
        graph.add_edge(Edge(
            from_node=ac_node.id,
            to_node=limit_node.id,
            relation="HAS_LIMIT",
            provenance=ac_node.provenance
        ))

    # --- 2. Build Aggregate nodes ---
    agg_cfg = config.get("aggregate_exposures", [])
    for rule in agg_cfg:
        agg_node = Node(
            id=rule["id"],
            label="Aggregate",
            properties={
                "name": rule["name"],
                "limit_pct": rule.get("limit_pct", 0.20),
                "asset_classes": rule.get("asset_classes", []),
                "include_fallen_angels": rule.get("include_fallen_angels", False)
            },
            provenance=Provenance(
                source_doc=guidelines_doc,
                page=rule.get("source_page", 2),
                chunk_id=rule.get("source_chunk", "unknown"),
                extraction_confidence=1.0,
                extractor="rule_based"
            )
        )
        graph.add_node(agg_node)

        # Connect contributing asset classes
        for ac in rule.get("asset_classes", []):
            safe_ac = ac.lower().replace(" ", "_").replace("&", "and")
            ac_id = f"ac_{safe_ac}"
            if ac_id in graph.nodes:
                graph.add_edge(Edge(
                    from_node=ac_id,
                    to_node=agg_node.id,
                    relation="CONTRIBUTES_TO",
                    provenance=agg_node.provenance
                ))

    # --- 3. Build Concentration nodes ---
    conc_cfg = config.get("concentration", {})
    for key, rule in conc_cfg.items():
        conc_node = Node(
            id=f"limit_{key}",
            label="Limit",
            properties={
                "name": rule.get("name", key),
                "limit_type": "concentration",
                "limit_pct": rule.get("limit_pct", 0.08),
                "target": key
            },
            provenance=Provenance(
                source_doc=guidelines_doc,
                page=rule.get("source_page", 2),
                chunk_id=rule.get("source_chunk", "unknown"),
                extraction_confidence=1.0,
                extractor="rule_based"
            )
        )
        graph.add_node(conc_node)

    # --- 4. Build Liquidity nodes ---
    liq_cfg = config.get("liquidity", [])
    for rule in liq_cfg:
        liq_node = Node(
            id=rule["id"],
            label="Metric",
            properties={
                "name": rule["name"],
                "metric_type": "liquidity",
                "limit_pct": rule.get("limit_pct", 0.25),
                "liquid_asset_classes": rule.get("liquid_asset_classes", [])
            },
            provenance=Provenance(
                source_doc=guidelines_doc,
                page=rule.get("source_page", 2),
                chunk_id=rule.get("source_chunk", "unknown"),
                extraction_confidence=1.0,
                extractor="rule_based"
            )
        )
        graph.add_node(liq_node)

        for ac in rule.get("liquid_asset_classes", []):
            safe_ac = ac.lower().replace(" ", "_").replace("&", "and")
            ac_id = f"ac_{safe_ac}"
            if ac_id in graph.nodes:
                graph.add_edge(Edge(
                    from_node=ac_id,
                    to_node=liq_node.id,
                    relation="CONTRIBUTES_TO",
                    provenance=liq_node.provenance
                ))

    # --- 5. Build Market Risk nodes ---
    mr_cfg = config.get("market_risk", {})
    for key, rule in mr_cfg.items():
        mr_node = Node(
            id=f"limit_{key}",
            label="Limit",
            properties={
                "name": rule.get("name", key),
                "limit_type": "market_risk",
                "target": key
            },
            provenance=Provenance(
                source_doc=guidelines_doc,
                page=rule.get("source_page", 2),
                chunk_id=rule.get("source_chunk", "unknown"),
                extraction_confidence=1.0,
                extractor="rule_based"
            )
        )
        graph.add_node(mr_node)

    # --- 6. Ingest Holdings ---
    holdings = []
    with open(holdings_path, newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            holdings.append(row)

            # Holding node
            h_node = Node(
                id=row["instrument_id"],
                label="Holding",
                properties={
                    "instrument_name": row["instrument_name"],
                    "asset_class": row["asset_class"],
                    "issuer_name": row["issuer_name"],
                    "issuer_type": row.get("issuer_type", ""),
                    "parent_issuer": row.get("parent_issuer", ""),
                    "credit_rating": row.get("credit_rating", ""),
                    "downgraded_from": row.get("downgraded_from", ""),
                    "market_value_sgd": float(row["market_value_sgd"]),
                    "modified_duration": float(row.get("modified_duration", 0))
                },
                provenance=Provenance(
                    source_doc=holdings_path,
                    page=1,  # CSV is single-page
                    chunk_id=f"holding_{row['instrument_id']}",
                    extraction_confidence=1.0,
                    extractor="rule_based"
                )
            )
            graph.add_node(h_node)

            # Link holding to asset class
            safe_ac = row["asset_class"].lower().replace(" ", "_").replace("&", "and")
            ac_id = f"ac_{safe_ac}"
            if ac_id in graph.nodes:
                graph.add_edge(Edge(
                    from_node=h_node.id,
                    to_node=ac_id,
                    relation="BELONGS_TO",
                    provenance=h_node.provenance
                ))

            # Link holding to issuer
            issuer_id = f"issuer_{row['issuer_name'].lower().replace(' ', '_').replace('.', '')}"
            if issuer_id not in graph.nodes:
                issuer_node = Node(
                    id=issuer_id,
                    label="Issuer",
                    properties={
                        "name": row["issuer_name"],
                        "issuer_type": row.get("issuer_type", ""),
                        "parent_issuer": row.get("parent_issuer", "")
                    },
                    provenance=h_node.provenance
                )
                graph.add_node(issuer_node)
            graph.add_edge(Edge(
                from_node=h_node.id,
                to_node=issuer_id,
                relation="ISSUED_BY",
                provenance=h_node.provenance
            ))

            # If parent issuer exists, link issuer to parent
            parent = row.get("parent_issuer", "")
            if parent:
                parent_id = f"issuer_{parent.lower().replace(' ', '_').replace('.', '')}"
                if parent_id not in graph.nodes:
                    parent_node = Node(
                        id=parent_id,
                        label="ParentIssuer",
                        properties={"name": parent},
                        provenance=h_node.provenance
                    )
                    graph.add_node(parent_node)
                graph.add_edge(Edge(
                    from_node=issuer_id,
                    to_node=parent_id,
                    relation="HAS_PARENT",
                    provenance=h_node.provenance
                ))

    return graph, holdings

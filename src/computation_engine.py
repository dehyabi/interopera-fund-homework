"""
Deterministic Computation Engine
Computes every report figure by traversing the knowledge graph.
No LLM is involved in number production.
"""
import csv
import math
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from knowledge_graph import KnowledgeGraph, Node, Edge, Provenance

@dataclass
class Figure:
    """A computed figure with full traceability."""
    figure_id: str
    figure_name: str
    value: Any  # raw value
    value_display: str  # human-readable
    status: str  # "OK" | "BREACH" | "AT LIMIT" | "ERROR"
    limit: str
    utilization: Optional[float] = None
    utilization_display: Optional[str] = None
    graph_path: str = ""
    citation: Dict[str, Any] = field(default_factory=dict)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "figure": self.figure_id,
            "figure_name": self.figure_name,
            "value": self.value_display,
            "status": self.status,
            "limit": self.limit,
            "utilization": self.utilization_display,
            "graph_path": self.graph_path,
            "citation": self.citation,
            "details": self.details
        }

class ComputationEngine:
    """
    Deterministic engine: same inputs → same outputs.
    All figures computed from graph + holdings data.
    """
    def __init__(self, config: Dict, graph: KnowledgeGraph, holdings: List[Dict]):
        self.config = config
        self.graph = graph
        self.holdings = holdings
        self.total_nav = self._compute_nav()
        self.figures: List[Figure] = []

    def _compute_nav(self) -> float:
        """Total NAV = sum of all market values."""
        return sum(float(h["market_value_sgd"]) for h in self.holdings)

    def _pct(self, value: float) -> float:
        """Convert absolute value to percentage of NAV."""
        return (value / self.total_nav) if self.total_nav > 0 else 0.0

    def _format_pct(self, pct: float, decimals: int = 1) -> str:
        """Format percentage with specified decimals."""
        return f"{pct * 100:.{decimals}f}%"

    def _format_bps_truncated(self, pct: float) -> str:
        """Format as truncated basis points (e.g. 58.333% -> 5833 bps)."""
        bps = int(pct * 10000)
        return f"{bps} bps"

    def _get_provenance(self, config_section: Dict) -> Provenance:
        """Build provenance from config section."""
        return Provenance(
            source_doc=config_section.get("source_doc", "unknown"),
            page=config_section.get("source_page", 0),
            chunk_id=config_section.get("source_chunk", "unknown"),
            extraction_confidence=1.0,
            extractor="rule_based"
        )

    def compute_allocations(self) -> None:
        """Compute allocation % per asset class vs. limits."""
        alloc_cfg = self.config.get("allocation_limits", {})
        pct_dec = self.config.get("presentation", {}).get("pct_decimals", 1)
        util_format = self.config.get("presentation", {}).get("utilization_format", "pct_1dec")

        # Group holdings by asset class
        by_asset_class: Dict[str, float] = {}
        for h in self.holdings:
            ac = h["asset_class"]
            by_asset_class[ac] = by_asset_class.get(ac, 0.0) + float(h["market_value_sgd"])

        for asset_class, limit_info in alloc_cfg.items():
            total_val = by_asset_class.get(asset_class, 0.0)
            pct = self._pct(total_val)

            # Find graph nodes for traceability
            ac_node = self.graph.query(label="AssetClass", name=asset_class)
            limit_node = self.graph.query(label="Limit", asset_class=asset_class)

            if ac_node and limit_node:
                path_edges = self.graph.find_path(ac_node[0].id, limit_node[0].id)
                graph_path = self.graph.path_to_string(path_edges) if path_edges else f"({ac_node[0].id})->(Limit:{asset_class})"
                prov = limit_node[0].provenance
            else:
                graph_path = f"(AssetClass:{asset_class})->(Limit:{asset_class})"
                prov = None

            min_pct = limit_info.get("min_pct", 0)
            max_pct = limit_info.get("max_pct", 1.0)
            limit_str = f"{min_pct*100:.0f}–{max_pct*100:.0f}%" if min_pct > 0 else f"max {max_pct*100:.0f}%"
            if min_pct > 0 and pct < min_pct:
                limit_str = f"min {min_pct*100:.0f}%"

            # Determine status
            if pct < min_pct:
                status = "BREACH"
            elif pct > max_pct:
                status = "BREACH"
            elif abs(pct - max_pct) < 0.001 or abs(pct - min_pct) < 0.001:
                status = "AT LIMIT"
            else:
                status = "OK"

            # Utilization
            if min_pct > 0 and pct < min_pct:
                util = pct / min_pct if min_pct > 0 else 0
            elif max_pct > 0:
                util = pct / max_pct
            else:
                util = 0

            if util_format == "bps_truncated":
                util_display = self._format_bps_truncated(util)
            else:
                util_display = self._format_pct(util, pct_dec)

            citation = {}
            if prov:
                citation = {
                    "source_doc": prov.source_doc,
                    "page": prov.page,
                    "chunk_id": prov.chunk_id,
                    "passage_summary": limit_info.get("passage_summary", "")
                }

            self.figures.append(Figure(
                figure_id=f"allocation_{asset_class.lower().replace(' ', '_').replace('&', 'and')}",
                figure_name=asset_class,
                value=pct,
                value_display=self._format_pct(pct, pct_dec),
                status=status,
                limit=limit_str,
                utilization=util,
                utilization_display=util_display,
                graph_path=graph_path,
                citation=citation,
                details={"absolute_value_sgd": total_val, "nav_sgd": self.total_nav}
            ))

    def compute_aggregate_non_ig(self) -> None:
        """Compute aggregate non-IG exposure."""
        agg_cfg = self.config.get("aggregate_exposures", [])
        pct_dec = self.config.get("presentation", {}).get("pct_decimals", 1)
        util_format = self.config.get("presentation", {}).get("utilization_format", "pct_1dec")

        for rule in agg_cfg:
            if rule["id"] != "aggregate_non_ig":
                continue

            asset_classes = rule.get("asset_classes", [])
            include_fallen = rule.get("include_fallen_angels", False)

            total_non_ig = 0.0
            contributing = []

            # Start with inherently non-IG asset classes
            for h in self.holdings:
                if h["asset_class"] in asset_classes:
                    val = float(h["market_value_sgd"])
                    total_non_ig += val
                    contributing.append(h["instrument_id"])

            # Add fallen angels if configured
            if include_fallen:
                fa_filter = rule.get("fallen_angel_filter", {})
                target_ac = fa_filter.get("asset_class", "")
                non_ig_ratings = set(fa_filter.get("non_ig_ratings", []))

                for h in self.holdings:
                    if h["asset_class"] == target_ac:
                        rating = h.get("credit_rating", "")
                        if rating in non_ig_ratings:
                            val = float(h["market_value_sgd"])
                            total_non_ig += val
                            contributing.append(h["instrument_id"])

            pct = self._pct(total_non_ig)
            limit_pct = rule.get("limit_pct", 0.20)
            limit_str = f"max {limit_pct*100:.0f}%"
            util = pct / limit_pct if limit_pct > 0 else 0

            if util_format == "bps_truncated":
                util_display = self._format_bps_truncated(util)
            else:
                util_display = self._format_pct(util, pct_dec)

            status = "BREACH" if pct > limit_pct else "OK"

            # Build graph path
            hy_node = self.graph.query(label="AssetClass", name="High Yield Bonds")
            sc_node = self.graph.query(label="AssetClass", name="Structured Credit (ABS/MBS)")
            agg_node = self.graph.query(label="Aggregate", id="aggregate_non_ig")

            if hy_node and sc_node and agg_node:
                graph_path = f"(AssetClass:high_yield)-[:CONTRIBUTES_TO]->(Aggregate:non_ig)<-[:CONTRIBUTES_TO]-(AssetClass:structured_credit)"
                if include_fallen:
                    graph_path += " + fallen_angels from (AssetClass:ig_corporate)"
            else:
                graph_path = f"(AssetClass:high_yield + structured_credit)->(Aggregate:non_ig)"

            prov = self._get_provenance(rule)
            citation = {
                "source_doc": prov.source_doc,
                "page": prov.page,
                "chunk_id": prov.chunk_id,
                "passage_summary": rule.get("passage_summary", "")
            }

            self.figures.append(Figure(
                figure_id="aggregate_non_ig_exposure",
                figure_name=rule["name"],
                value=pct,
                value_display=self._format_pct(pct, pct_dec),
                status=status,
                limit=limit_str,
                utilization=util,
                utilization_display=util_display,
                graph_path=graph_path,
                citation=citation,
                details={"contributing_instruments": contributing, "absolute_value_sgd": total_non_ig}
            ))

    def compute_concentration(self) -> None:
        """Compute single issuer and GRE concentration."""
        conc_cfg = self.config.get("concentration", {})
        pct_dec = self.config.get("presentation", {}).get("pct_decimals", 1)
        util_format = self.config.get("presentation", {}).get("utilization_format", "pct_1dec")

        # Single corporate issuer
        single_cfg = conc_cfg.get("single_corporate_issuer", {})
        exclude_types = set(single_cfg.get("exclude_issuer_types", []))
        exclude_gre = single_cfg.get("exclude_gre", False)
        limit_pct = single_cfg.get("limit_pct", 0.08)

        # Group by issuer
        by_issuer: Dict[str, float] = {}
        for h in self.holdings:
            itype = h.get("issuer_type", "").lower()
            if itype in exclude_types:
                continue
            if exclude_gre and itype == "gre":
                continue
            issuer = h["issuer_name"]
            by_issuer[issuer] = by_issuer.get(issuer, 0.0) + float(h["market_value_sgd"])

        if by_issuer:
            largest_issuer = max(by_issuer, key=by_issuer.get)
            largest_val = by_issuer[largest_issuer]
        else:
            largest_issuer = "None"
            largest_val = 0.0

        pct = self._pct(largest_val)
        limit_str = f"max {limit_pct*100:.0f}%"
        util = pct / limit_pct if limit_pct > 0 else 0

        if util_format == "bps_truncated":
            util_display = self._format_bps_truncated(util)
        else:
            util_display = self._format_pct(util, pct_dec)

        if pct > limit_pct:
            status = "BREACH"
        elif abs(pct - limit_pct) < 0.001:
            status = "AT LIMIT"
        else:
            status = "OK"

        prov = self._get_provenance(single_cfg)
        self.figures.append(Figure(
            figure_id="single_corporate_issuer",
            figure_name=single_cfg.get("name", "Largest single corporate issuer"),
            value=pct,
            value_display=self._format_pct(pct, pct_dec),
            status=status,
            limit=limit_str,
            utilization=util,
            utilization_display=util_display,
            graph_path=f"(Issuer:{largest_issuer})-[:HAS_CONCENTRATION]->(Limit:single_issuer)",
            citation={
                "source_doc": prov.source_doc,
                "page": prov.page,
                "chunk_id": prov.chunk_id,
                "passage_summary": single_cfg.get("passage_summary", "")
            },
            details={"issuer": largest_issuer, "absolute_value_sgd": largest_val}
        ))

        # GRE issuer
        gre_cfg = conc_cfg.get("gre_issuer", {})
        gre_issuer_type = gre_cfg.get("issuer_type", "GRE").lower()
        gre_limit_pct = gre_cfg.get("limit_pct", 0.12)
        group_by_parent = gre_cfg.get("group_by_parent", False)

        if group_by_parent:
            # Group GREs by parent_issuer
            by_parent: Dict[str, float] = {}
            for h in self.holdings:
                if h.get("issuer_type", "").lower() == gre_issuer_type:
                    parent = h.get("parent_issuer", h["issuer_name"])
                    by_parent[parent] = by_parent.get(parent, 0.0) + float(h["market_value_sgd"])

            if by_parent:
                largest_gre = max(by_parent, key=by_parent.get)
                largest_gre_val = by_parent[largest_gre]
            else:
                largest_gre = "None"
                largest_gre_val = 0.0
        else:
            by_gre_issuer: Dict[str, float] = {}
            for h in self.holdings:
                if h.get("issuer_type", "").lower() == gre_issuer_type:
                    issuer = h["issuer_name"]
                    by_gre_issuer[issuer] = by_gre_issuer.get(issuer, 0.0) + float(h["market_value_sgd"])

            if by_gre_issuer:
                largest_gre = max(by_gre_issuer, key=by_gre_issuer.get)
                largest_gre_val = by_gre_issuer[largest_gre]
            else:
                largest_gre = "None"
                largest_gre_val = 0.0

        gre_pct = self._pct(largest_gre_val)
        gre_limit_str = f"max {gre_limit_pct*100:.0f}%"
        gre_util = gre_pct / gre_limit_pct if gre_limit_pct > 0 else 0

        if util_format == "bps_truncated":
            gre_util_display = self._format_bps_truncated(gre_util)
        else:
            gre_util_display = self._format_pct(gre_util, pct_dec)

        if gre_pct > gre_limit_pct:
            gre_status = "BREACH"
        elif abs(gre_pct - gre_limit_pct) < 0.001:
            gre_status = "AT LIMIT"
        else:
            gre_status = "OK"

        gre_prov = self._get_provenance(gre_cfg)
        self.figures.append(Figure(
            figure_id="gre_issuer",
            figure_name=gre_cfg.get("name", "Largest GRE issuer"),
            value=gre_pct,
            value_display=self._format_pct(gre_pct, pct_dec),
            status=gre_status,
            limit=gre_limit_str,
            utilization=gre_util,
            utilization_display=gre_util_display,
            graph_path=f"(Issuer:{largest_gre})-[:HAS_CONCENTRATION]->(Limit:gre_issuer)",
            citation={
                "source_doc": gre_prov.source_doc,
                "page": gre_prov.page,
                "chunk_id": gre_prov.chunk_id,
                "passage_summary": gre_cfg.get("passage_summary", "")
            },
            details={
                "issuer" if not group_by_parent else "parent_issuer": largest_gre,
                "absolute_value_sgd": largest_gre_val,
                "grouped_by_parent": group_by_parent
            }
        ))

    def compute_liquidity(self) -> None:
        """Compute liquid assets ratio."""
        liq_cfg_list = self.config.get("liquidity", [])
        pct_dec = self.config.get("presentation", {}).get("pct_decimals", 1)
        util_format = self.config.get("presentation", {}).get("utilization_format", "pct_1dec")

        for rule in liq_cfg_list:
            liquid_classes = rule.get("liquid_asset_classes", [])
            limit_pct = rule.get("limit_pct", 0.25)

            total_liquid = 0.0
            for h in self.holdings:
                if h["asset_class"] in liquid_classes:
                    total_liquid += float(h["market_value_sgd"])

            pct = self._pct(total_liquid)
            limit_str = f"min {limit_pct*100:.0f}%"
            util = pct / limit_pct if limit_pct > 0 else 0

            if util_format == "bps_truncated":
                util_display = self._format_bps_truncated(util)
            else:
                util_display = self._format_pct(util, pct_dec)

            status = "BREACH" if pct < limit_pct else "OK"

            prov = self._get_provenance(rule)
            self.figures.append(Figure(
                figure_id="liquid_assets_ratio",
                figure_name=rule["name"],
                value=pct,
                value_display=self._format_pct(pct, pct_dec),
                status=status,
                limit=limit_str,
                utilization=util,
                utilization_display=util_display,
                graph_path=f"(AssetClass:liquid_assets)-[:CONTRIBUTES_TO]->(Metric:liquidity_ratio)",
                citation={
                    "source_doc": prov.source_doc,
                    "page": prov.page,
                    "chunk_id": prov.chunk_id,
                    "passage_summary": rule.get("passage_summary", "")
                },
                details={"absolute_value_sgd": total_liquid}
            ))

    def compute_market_risk(self) -> None:
        """Compute portfolio modified duration and DV01."""
        mr_cfg = self.config.get("market_risk", {})
        duration_dec = self.config.get("presentation", {}).get("duration_decimals", 2)
        pct_dec = self.config.get("presentation", {}).get("pct_decimals", 1)
        util_format = self.config.get("presentation", {}).get("utilization_format", "pct_1dec")
        currency_fmt = self.config.get("presentation", {}).get("currency_format", "SGD {value:,.0f} / bp")

        # Portfolio modified duration (value-weighted average)
        total_weighted_duration = 0.0
        for h in self.holdings:
            mv = float(h["market_value_sgd"])
            dur = float(h.get("modified_duration", 0))
            total_weighted_duration += mv * dur

        port_duration = total_weighted_duration / self.total_nav if self.total_nav > 0 else 0.0
        dur_cfg = mr_cfg.get("modified_duration", {})
        min_dur = dur_cfg.get("min_years", 2.0)
        max_dur = dur_cfg.get("max_years", 6.5)
        limit_str = f"{min_dur:.1f}–{max_dur:.1f} yrs"

        if port_duration < min_dur or port_duration > max_dur:
            dur_status = "BREACH"
        else:
            dur_status = "OK"

        dur_prov = self._get_provenance(dur_cfg)
        self.figures.append(Figure(
            figure_id="portfolio_modified_duration",
            figure_name=dur_cfg.get("name", "Portfolio modified duration"),
            value=port_duration,
            value_display=f"{port_duration:.{duration_dec}f} yrs",
            status=dur_status,
            limit=limit_str,
            utilization=None,
            utilization_display="n/a",
            graph_path=f"(Holding:*)-[:HAS_DURATION]->(Metric:portfolio_duration)",
            citation={
                "source_doc": dur_prov.source_doc,
                "page": dur_prov.page,
                "chunk_id": dur_prov.chunk_id,
                "passage_summary": dur_cfg.get("passage_summary", "")
            },
            details={"total_nav": self.total_nav}
        ))

        # Portfolio DV01 = market_value * modified_duration / 10,000
        total_dv01 = 0.0
        for h in self.holdings:
            mv = float(h["market_value_sgd"])
            dur = float(h.get("modified_duration", 0))
            total_dv01 += mv * dur / 10000.0

        dv01_cfg = mr_cfg.get("dv01", {})
        limit_per_bp = dv01_cfg.get("limit_per_bp", 85000)
        limit_str_dv01 = f"max {limit_per_bp:,.0f}"
        util_dv01 = total_dv01 / limit_per_bp if limit_per_bp > 0 else 0

        if util_format == "bps_truncated":
            util_dv01_display = self._format_bps_truncated(util_dv01)
        else:
            util_dv01_display = self._format_pct(util_dv01, pct_dec)

        dv01_status = "BREACH" if total_dv01 > limit_per_bp else "OK"

        dv01_prov = self._get_provenance(dv01_cfg)
        self.figures.append(Figure(
            figure_id="portfolio_dv01",
            figure_name=dv01_cfg.get("name", "Portfolio DV01"),
            value=total_dv01,
            value_display=currency_fmt.format(value=total_dv01),
            status=dv01_status,
            limit=limit_str_dv01,
            utilization=util_dv01,
            utilization_display=util_dv01_display,
            graph_path=f"(Holding:*)-[:HAS_DV01]->(Metric:portfolio_dv01)",
            citation={
                "source_doc": dv01_prov.source_doc,
                "page": dv01_prov.page,
                "chunk_id": dv01_prov.chunk_id,
                "passage_summary": dv01_cfg.get("passage_summary", "")
            },
            details={"limit_per_bp": limit_per_bp}
        ))

    def compute_all(self) -> List[Figure]:
        """Run all computations in deterministic order."""
        self.compute_allocations()
        self.compute_aggregate_non_ig()
        self.compute_concentration()
        self.compute_liquidity()
        self.compute_market_risk()
        return self.figures

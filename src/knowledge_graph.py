"""
Knowledge Graph Module
Builds and queries a graph of fund guidelines and holdings.
Every node and edge carries provenance.
"""
import json
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
import hashlib

@dataclass
class Provenance:
    """Provenance metadata for every node and edge."""
    source_doc: str
    page: int
    chunk_id: str
    ingestion_time: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    extraction_confidence: float = 1.0
    extractor: str = "rule_based"  # "rule_based" | "llm_extracted"

    def to_dict(self) -> Dict:
        return asdict(self)

@dataclass 
class Node:
    """A node in the knowledge graph."""
    id: str
    label: str  # e.g., "AssetClass", "Issuer", "Holding", "Limit", "Rule"
    properties: Dict[str, Any] = field(default_factory=dict)
    provenance: Optional[Provenance] = None

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label,
            "properties": self.properties,
            "provenance": self.provenance.to_dict() if self.provenance else None
        }

@dataclass
class Edge:
    """A directed edge in the knowledge graph."""
    from_node: str
    to_node: str
    relation: str
    properties: Dict[str, Any] = field(default_factory=dict)
    provenance: Optional[Provenance] = None

    def to_dict(self) -> Dict:
        return {
            "from": self.from_node,
            "to": self.to_node,
            "relation": self.relation,
            "properties": self.properties,
            "provenance": self.provenance.to_dict() if self.provenance else None
        }

class KnowledgeGraph:
    """
    Simple in-memory knowledge graph.
    For production, this could be backed by Neo4j or similar.
    """
    def __init__(self):
        self.nodes: Dict[str, Node] = {}
        self.edges: List[Edge] = []
        self._index: Dict[str, List[Edge]] = {}  # from_node -> edges

    def add_node(self, node: Node) -> None:
        self.nodes[node.id] = node
        if node.id not in self._index:
            self._index[node.id] = []

    def add_edge(self, edge: Edge) -> None:
        self.edges.append(edge)
        if edge.from_node not in self._index:
            self._index[edge.from_node] = []
        self._index[edge.from_node].append(edge)

    def get_node(self, node_id: str) -> Optional[Node]:
        return self.nodes.get(node_id)

    def outgoing(self, node_id: str) -> List[Edge]:
        return self._index.get(node_id, [])

    def traverse(self, start_id: str, path: List[str]) -> List[Dict]:
        """
        Multi-hop traversal. path is a list of relation names to follow.
        Returns list of reachable node dicts.
        """
        current = [start_id]
        for rel in path:
            next_nodes = []
            for nid in current:
                for edge in self.outgoing(nid):
                    if edge.relation == rel:
                        next_nodes.append(edge.to_node)
            current = next_nodes
        return [self.nodes[n].to_dict() for n in current if n in self.nodes]

    def find_path(self, start_id: str, end_id: str, max_depth: int = 5) -> Optional[List[Edge]]:
        """BFS to find a path from start to end."""
        from collections import deque
        queue = deque([(start_id, [])])
        visited = {start_id}
        while queue:
            curr, path = queue.popleft()
            if curr == end_id and path:
                return path
            if len(path) >= max_depth:
                continue
            for edge in self.outgoing(curr):
                if edge.to_node not in visited:
                    visited.add(edge.to_node)
                    queue.append((edge.to_node, path + [edge]))
        return None

    def path_to_string(self, edges: List[Edge]) -> str:
        """Convert a path to a human-readable Cypher-like string."""
        if not edges:
            return ""
        parts = []
        for edge in edges:
            parts.append(f"({edge.from_node})-[:{edge.relation}]->({edge.to_node})")
        return " <- " + " <- ".join(parts)

    def query(self, label: Optional[str] = None, **props) -> List[Node]:
        """Simple property query."""
        results = []
        for node in self.nodes.values():
            if label and node.label != label:
                continue
            match = True
            for k, v in props.items():
                if node.properties.get(k) != v:
                    match = False
                    break
            if match:
                results.append(node)
        return results

    def to_dict(self) -> Dict:
        return {
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges]
        }

    def save(self, path: str) -> None:
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path: str) -> "KnowledgeGraph":
        with open(path) as f:
            data = json.load(f)
        kg = cls()
        for n in data["nodes"]:
            prov = Provenance(**n["provenance"]) if n.get("provenance") else None
            kg.add_node(Node(id=n["id"], label=n["label"], properties=n["properties"], provenance=prov))
        for e in data["edges"]:
            prov = Provenance(**e["provenance"]) if e.get("provenance") else None
            kg.add_edge(Edge(from_node=e["from"], to_node=e["to"], relation=e["relation"], properties=e["properties"], provenance=prov))
        return kg

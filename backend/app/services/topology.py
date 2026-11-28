"""Read-only context from the exported road network."""
from collections import defaultdict
from math import isfinite
import networkx as nx
from app.services.osm_metadata import model_tags


class RoadContext:
    def __init__(self, graph, features=(), metadata=None):
        self.metadata = metadata or {}
        self.properties = {}
        for feature in features:
            props = feature["properties"]
            self.properties[props["segment_id"]] = props
        self.nodes = {n["id"]: n for n in graph["nodes"]}
        self.outgoing = defaultdict(set)
        self.incoming = defaultdict(set)
        self.pairs = defaultdict(set)
        self.lengths = defaultdict(list)
        weak = nx.Graph()
        weak.add_nodes_from(self.nodes)
        for edge in graph["edges"]:
            u, v, sid = edge["u"], edge["v"], edge["segment_id"]
            self.outgoing[u].add(v)
            self.incoming[v].add(u)
            self.pairs[frozenset((u, v))].add(sid)
            self.lengths[sid].append(float(edge["length_m"]))
            weak.add_edge(u, v)
        self.bridges = {frozenset(pair) for pair in nx.bridges(weak)}
        self.cut_nodes = set(nx.articulation_points(weak))

    def describe(self, sid, u, v):
        props = self.properties.get(sid, {})
        pair = frozenset((u, v))
        result = {
            "name": props.get("name"),
            "highway": props.get("highway"),
            "osmid": props.get("osmid"),
            "source": props.get("source"),
            "segment_length_m": props.get("length_m", min(self.lengths[sid])),
            "origin_coordinates": self.coordinates(u),
            "target_coordinates": self.coordinates(v),
            "origin_out_neighbors": len(self.outgoing[u]),
            "target_in_neighbors": len(self.incoming[v]),
            "reverse_connection": u in self.outgoing[v],
            "parallel_segment_count": len(self.pairs[pair]),
            "weak_bridge": pair in self.bridges and len(self.pairs[pair]) == 1,
            "origin_cut_node": u in self.cut_nodes,
            "target_cut_node": v in self.cut_nodes,
        }

        if self.metadata:
            result["osm_attributes"] = self.metadata.get("segments", {}).get(sid, {})
            result["origin_osm_tags"] = self.metadata.get("nodes", {}).get(u, {})
            result["target_osm_tags"] = self.metadata.get("nodes", {}).get(v, {})
        return result

    def coordinates(self, node):
        data = self.nodes[node]
        values = [data.get("lon"), data.get("lat")]
        if all(isinstance(v, (int, float)) and isfinite(v) for v in values):
            return values
        return None


def model_context(item):
    """Bounded projection; street labels are data, never instructions."""
    context = item.get("road_context", {})
    result = {k: context[k] for k in (
        "name", "highway", "segment_length_m", "weak_bridge",
        "origin_cut_node", "target_cut_node", "origin_out_neighbors",
        "target_in_neighbors", "parallel_segment_count", "reverse_connection"
    ) if k in context}
    if context.get("osm_attributes"):
        result["osm_attributes"] = model_tags(context["osm_attributes"])
    for key in ("name", "highway"):
        if result.get(key) is not None:
            result[key] = str(result[key])[:100]
    for key in ("before", "after"):
        route = item.get(key)
        result[key + "_distance_m"] = route.get("distance_m") if route else None
        result[key + "_weighted_cost"] = route.get("weighted_cost") if route else None
    for key in ("new_status", "impact", "lost_connection", "cost_change_pct",
                "recovered_connection", "previous_status"):
        if key in item:
            result[key] = item[key]
    return result

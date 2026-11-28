"""Directed road analysis; no writes to the source network."""
from collections import defaultdict
from functools import lru_cache
from heapq import heappop, heappush
from threading import Lock
from time import monotonic
from math import isfinite
from typing import Literal, Mapping, Any
from app.services.roads import load_master_network, read_road_statuses
from app.services.topology import RoadContext


RoadStatus = Literal['normal', 'congested', 'blocked']
VALID_STATES = frozenset(('normal', 'congested', 'blocked'))


class EvaluationBudgetExceeded(RuntimeError):
    pass


def check_budget(deadline):
    if deadline is not None and monotonic() >= deadline:
        raise EvaluationBudgetExceeded('Scenario exceeded its computation budget')


class UnknownSegment(ValueError):
    pass


class RoadEngine:
    def __init__(self, graph, features=()):
        self.nodes = {n['id'] for n in graph['nodes']}
        self.links = defaultdict(list)
        self.segments = defaultdict(list)
        for e in graph['edges']:
            u, v, sid = e['u'], e['v'], e['segment_id']
            length = float(e['length_m'])
            if not isfinite(length) or length < 0 or u not in self.nodes or v not in self.nodes:
                raise ValueError('Invalid graph edge')
            edge = (u, v, sid, length)
            self.links[u].append(edge)
            self.segments[sid].append(edge)

        self.context = RoadContext(graph, features)

    def route(self, origin, target, states, factor, *, deadline=None):
        costs = {origin: 0.0}
        previous = {}
        queue = [(0.0, origin)]
        while queue:
            check_budget(deadline)
            cost, u = heappop(queue)
            if cost != costs[u]:
                continue
            if u == target:
                edges = []
                while u != origin:
                    check_budget(deadline)
                    edge = previous[u]
                    edges.append(edge)
                    u = edge[0]
                edges.reverse()
                return {'node_ids': [origin] + [e[1] for e in edges],
                        'segment_ids': [e[2] for e in edges],
                        'distance_m': round(sum(e[3] for e in edges), 2),
                        'weighted_cost': round(cost, 2)}
            for edge in self.links.get(u, ()):
                _, v, sid, length = edge
                state = states.get(sid, 'normal')
                if state == 'blocked':
                    continue
                new_cost = cost + length * (factor if state == 'congested' else 1)
                if new_cost < costs.get(v, float('inf')):
                    costs[v] = new_cost
                    previous[v] = edge
                    heappush(queue, (new_cost, v))
        return None

    def evaluate(self, changes: Mapping[str, RoadStatus],
                 baseline: Mapping[str, RoadStatus], factor: float = 2.0, *, deadline=None) -> dict[str, Any]:
        """Pure scenario evaluation against explicit states; omitted roads are normal."""
        if not 1 <= len(changes) <= 10:
            raise ValueError('Expected 1 to 10 distinct segment changes')
        if isinstance(factor, bool) or not isfinite(factor) or not 1 <= factor <= 10:
            raise ValueError('Invalid congestion factor')
        for mapping in (changes, baseline):
            for sid, state in mapping.items():
                if sid not in self.segments:
                    raise UnknownSegment(sid)
                if state not in VALID_STATES:
                    raise ValueError('Invalid road state')
        explicit = dict(sorted(baseline.items()))
        result = self.simulate(dict(sorted(changes.items())), factor,
                               {sid: {'status': state} for sid, state in explicit.items()}, deadline=deadline)
        return {**result, 'baseline': 'explicit_states',
                'baseline_states': explicit, 'metric_type': 'weighted_distance_cost'}

    def simulate(self, changes, factor, stored, *, deadline=None):
        check_budget(deadline)
        for sid in changes:
            if sid not in self.segments:
                raise UnknownSegment(sid)
        original = {sid: item.get('status', 'normal') for sid, item in stored.items()}
        updated = {**original, **changes}
        results = []
        for sid, state in changes.items():
            pairs = sorted({(e[0], e[1]) for e in self.segments[sid]})
            for u, v in pairs:
                before = self.route(u, v, original, factor, deadline=deadline)
                after = self.route(u, v, updated, factor, deadline=deadline)
                lost = before is not None and after is None
                delta = None
                if before and after and before['weighted_cost'] > 0:
                    delta = round(100 * (after['weighted_cost'] / before['weighted_cost'] - 1), 2)
                level = ('high' if lost or (delta is not None and delta >= 50) else
                         'medium' if delta is not None and delta >= 15 else
                         'low' if delta is not None else 'unknown')
                results.append({'segment_id': sid, 'origin_node': u, 'target_node': v,
                                'new_status': state, 'before': before, 'after': after,
                                'previous_status': original.get(sid, 'normal'),
                                'recovered_connection': before is None and after is not None,
                                'road_context': self.context.describe(sid, u, v),
                                'cost_change_pct': delta, 'lost_connection': lost, 'impact': level})
        return {'is_simulated': True, 'method': 'directed_dijkstra', 'congestion_factor': factor,
                'results': results, 'scope': 'affected_segment_endpoints',
                'baseline': 'stored_statuses', 'persisted': False}


_ENGINE_LOCK = Lock()


def get_engine():
    with _ENGINE_LOCK:
        return _cached_engine()


@lru_cache(maxsize=1)
def _cached_engine():
    collection, graph = load_master_network()
    return RoadEngine(graph, collection['features'])


def run_scenario(changes, factor):
    return get_engine().simulate(changes, factor, read_road_statuses())


def suggest(result):
    options = []
    for item in result['results']:
        if item['after'] is None:
            action = 'review_access'
            note = 'Revisar acceso y conectividad del tramo; no se encontro ruta en el grafo.'
        elif item['impact'] in ('high', 'medium') or (
            item['new_status'] != 'normal' and item.get('road_context', {}).get('weak_bridge')
        ):
            action = 'review_detour'
            note = 'Revisar el desvio calculado y comprobar condiciones del entorno.'
        else:
            action = 'monitor'
            note = 'Monitorear el tramo y verificar el resultado con datos de campo.'
        options.append({'segment_id': item['segment_id'], 'origin_node': item['origin_node'],
                        'target_node': item['target_node'], 'action': action, 'note': note})
    return {'mode': 'rules', 'model': None, 'recommendations': options}

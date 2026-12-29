"""
routing.py - route cost C(P, t) and Dijkstra (paper IV-E).
==========================================================
    C(P, t) = sum over roads e in P of  alpha * T_e(t) + beta * Q_e(t) + gamma * R_e(t)

T_e  estimated travel time on e for the emergency vehicle: free-flow time, because the signals ahead
     of it are pre-empted (a red-light stop is not a cost it pays; the queue is, through Q_e)
Q_e  queue cost: vehicles waiting on e times a discharge headway (seconds)
R_e  restriction / risk penalty (an active incident blocking e)
Declared weights: alpha = gamma = 1, beta = 0.5 (all three terms are in seconds; a queue in front of
an emergency vehicle is partly cleared by the pre-emption itself, so it counts at half weight).
U-turns are not allowed: a path may not leave its first node back towards where the vehicle came from.

The baseline (B1) keeps city flow model/ambulance.py's fewest-hops BFS, fixed at dispatch.
"""

import heapq
from typing import Callable, Dict, List, Optional, Tuple

ALPHA, BETA, GAMMA = 1.0, 0.5, 1.0
DISCHARGE_HEADWAY_S = 2.0
FREE_FLOW_MPS = 13.9            # 50 km/h urban limit
INCIDENT_PENALTY_S = 600.0


def edge_cost(travel_s: float, queue_veh: float, blocked: bool,
              alpha: float = ALPHA, beta: float = BETA, gamma: float = GAMMA) -> float:
    return alpha * travel_s + beta * queue_veh * DISCHARGE_HEADWAY_S + gamma * (INCIDENT_PENALTY_S if blocked else 0.0)


def dijkstra(neighbours: Dict[str, List[str]], src: str, dst: str, cost: Callable[[str, str], float],
             passable: Optional[Callable[[str], bool]] = None, came_from: Optional[str] = None
             ) -> Tuple[float, Optional[List[str]]]:
    """
    Cheapest path src -> dst. `passable(node)` restricts which intermediate nodes may be used
    (boundary nodes are only allowed as the destination). `came_from` is the node the vehicle
    arrived at src from: going straight back there (a U-turn) is not allowed. Ties break on node
    name, so the result is deterministic.
    """
    best = {src: 0.0}
    prev: Dict[str, str] = {}
    heap = [(0.0, src)]
    done = set()
    while heap:
        d, n = heapq.heappop(heap)
        if n in done:
            continue
        done.add(n)
        if n == dst:
            path = [n]
            while path[-1] != src:
                path.append(prev[path[-1]])
            return d, path[::-1]
        for m in sorted(neighbours.get(n, ())):
            if m != dst and passable is not None and not passable(m):
                continue
            if n == src and m == came_from:
                continue
            nd = d + cost(n, m)
            if nd < best.get(m, float("inf")) - 1e-9:
                best[m] = nd
                prev[m] = n
                heapq.heappush(heap, (nd, m))
    return float("inf"), None


def path_cost(path: List[str], cost: Callable[[str, str], float]) -> float:
    return sum(cost(a, b) for a, b in zip(path, path[1:]))

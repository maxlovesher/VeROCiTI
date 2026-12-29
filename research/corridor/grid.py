"""
grid.py - a rows x cols grid road network with two-phase signalised junctions.
==============================================================================
Junctions are J<r><c> (1-based). Boundary nodes sit one link outside the grid: N<c> above
row 1, S<c> below the last row, W<r> left of column 1, E<r> right of the last column. Every
link is two directed roads "A>B" of equal length. A road's phase is the phase that serves it
at the junction it ends at: horizontal roads are served by EW, vertical ones by NS. With two
phases every movement from an approach (straight or turning) runs on that approach's green,
so the phase an emergency vehicle needs at junction j is the phase of the road it arrives on.

(server_standalone.py hard-codes the 5-junction demo network; this generates any grid.)
"""

import random
from typing import Dict, List, Tuple


class Grid:
    def __init__(self, rows: int = 4, cols: int = 4, link_m: float = 200.0):
        if rows > 9 or cols > 9:
            raise ValueError("ids are single-digit per axis: keep rows, cols <= 9")
        self.rows, self.cols, self.link_m = rows, cols, link_m
        self.pos: Dict[str, Tuple[int, int]] = {}     # node -> (row, col)
        self.junctions: List[str] = []
        for r in range(1, rows + 1):
            for c in range(1, cols + 1):
                j = f"J{r}{c}"
                self.junctions.append(j)
                self.pos[j] = (r, c)
        self.boundary: List[str] = []
        for c in range(1, cols + 1):
            self._add_boundary(f"N{c}", (0, c))
            self._add_boundary(f"S{c}", (rows + 1, c))
        for r in range(1, rows + 1):
            self._add_boundary(f"W{r}", (r, 0))
            self._add_boundary(f"E{r}", (r, cols + 1))
        self.at = {p: n for n, p in self.pos.items()}

        self.neighbours: Dict[str, List[str]] = {n: [] for n in self.pos}
        for n, (r, c) in self.pos.items():
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                m = self.at.get((r + dr, c + dc))
                if m is None or (n in self.boundary and m in self.boundary):
                    continue
                self.neighbours[n].append(m)

        self.roads: List[str] = []
        self.road_len: Dict[str, float] = {}
        self.road_from: Dict[str, str] = {}
        self.road_to: Dict[str, str] = {}
        self.road_phase: Dict[str, str] = {}
        for n, ms in self.neighbours.items():
            for m in ms:
                rid = self.road(n, m)
                self.roads.append(rid)
                self.road_len[rid] = link_m
                self.road_from[rid], self.road_to[rid] = n, m
                self.road_phase[rid] = "EW" if self.pos[n][0] == self.pos[m][0] else "NS"

        # per junction: incoming roads by phase, outgoing roads by direction class
        self.incoming: Dict[str, Dict[str, List[str]]] = {j: {"EW": [], "NS": []} for j in self.junctions}
        self.outgoing: Dict[str, Dict[str, List[str]]] = {j: {"EW": [], "NS": []} for j in self.junctions}
        for rid in self.roads:
            b, a = self.road_to[rid], self.road_from[rid]
            if b in self.incoming:
                self.incoming[b][self.road_phase[rid]].append(rid)
            if a in self.outgoing:
                self.outgoing[a][self.road_phase[rid]].append(rid)

        # junction-only adjacency in the format city flow model/ambulance.py expects:
        # {junction: {neighbour_junction: phase_of_the_road_towards_it}}
        self.junction_adjacency: Dict[str, Dict[str, str]] = {j: {} for j in self.junctions}
        for j in self.junctions:
            for m in self.neighbours[j]:
                if m in self.incoming:
                    self.junction_adjacency[j][m] = self.road_phase[self.road(j, m)]

        self.hops = self._all_hops()

    def _add_boundary(self, name: str, rc: Tuple[int, int]) -> None:
        self.boundary.append(name)
        self.pos[name] = rc

    @staticmethod
    def road(a: str, b: str) -> str:
        return f"{a}>{b}"

    def is_junction(self, n: str) -> bool:
        return n in self.incoming

    def roads_of(self, nodes: List[str]) -> List[str]:
        return [self.road(a, b) for a, b in zip(nodes, nodes[1:])]

    def boundary_junction(self, b: str) -> str:
        return self.neighbours[b][0]

    def _all_hops(self) -> Dict[str, Dict[str, int]]:
        out = {}
        for s in self.junctions:
            dist = {s: 0}
            frontier = [s]
            while frontier:
                nxt = []
                for n in frontier:
                    for m in self.junction_adjacency[n]:
                        if m not in dist:
                            dist[m] = dist[n] + 1
                            nxt.append(m)
                frontier = nxt
            out[s] = dist
        return out

    def random_shortest_path(self, a: str, b: str, rng: random.Random) -> List[str]:
        """A random monotone lattice path from boundary node a to boundary node b (every such path is shortest)."""
        path = [a]
        r, c = self.pos[self.boundary_junction(a)]
        path.append(self.at[(r, c)])
        tr, tc = self.pos[self.boundary_junction(b)]
        while (r, c) != (tr, tc):
            moves = []
            if r != tr:
                moves.append((1 if tr > r else -1, 0))
            if c != tc:
                moves.append((0, 1 if tc > c else -1))
            dr, dc = rng.choice(moves)
            r, c = r + dr, c + dc
            path.append(self.at[(r, c)])
        path.append(b)
        return path

    def od_pairs(self) -> List[Tuple[str, str]]:
        """Boundary origin-destination pairs on different sides of the grid."""
        return [(a, b) for a in self.boundary for b in self.boundary if a[0] != b[0]]

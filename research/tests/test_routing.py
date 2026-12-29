from corridor.grid import Grid
from corridor.routing import dijkstra, edge_cost, path_cost, INCIDENT_PENALTY_S


def unit(a, b):
    return 1.0


def test_grid_shape():
    g = Grid(4, 4, 200)
    js = [n for n in g.junction_adjacency]
    assert len(js) == 16
    assert g.hops["J11"]["J44"] == 6


def test_dijkstra_shortest():
    g = Grid(4, 4, 200)
    d, p = dijkstra(g.junction_adjacency, "J11", "J14", unit)
    assert d == 3 and p == ["J11", "J12", "J13", "J14"]


def test_dijkstra_deterministic():
    g = Grid(4, 4, 200)
    assert dijkstra(g.junction_adjacency, "J11", "J44", unit) == dijkstra(g.junction_adjacency, "J11", "J44", unit)


def test_no_u_turn():
    g = Grid(4, 4, 200)
    _, p = dijkstra(g.junction_adjacency, "J12", "J11", unit, came_from="J11")
    assert p[1] != "J11" and p[-1] == "J11"


def test_incident_is_avoided():
    g = Grid(4, 4, 200)
    blocked = {("J12", "J13")}

    def cost(a, b):
        return edge_cost(200 / 13.9, 0, (a, b) in blocked)

    _, p = dijkstra(g.junction_adjacency, "J11", "J14", cost)
    assert ("J12", "J13") not in set(zip(p, p[1:]))
    assert path_cost(p, cost) < INCIDENT_PENALTY_S


def test_edge_cost_terms():
    assert edge_cost(10, 0, False) == 10
    assert edge_cost(10, 4, False) == 10 + 0.5 * 4 * 2
    assert edge_cost(10, 0, True) == 10 + INCIDENT_PENALTY_S


def test_unreachable():
    assert dijkstra({"A": ["B"], "B": []}, "A", "C", unit) == (float("inf"), None)

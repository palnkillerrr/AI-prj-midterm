# -*- coding: utf-8 -*-
"""
Bo test rieng cho cap UCS -> Bidirectional UCS (thanh vien: Mint), theo BENCHMARK.md Section 12-16.

Moi test la dict:
    {"test_id", "category", "graph", "start", "goal", "edge_costs", "description"}
graph = {u: {v: cost}}; +inf = canh bi chan. Ten category mo ta DAC DIEM INPUT (khong phai ket qua do).

Nhom test:
    build_test_cases()        8 test benchmark (BASELINE / BEST_CASE / WORST_CASE / STRESS).
                              GIU NGUYEN tham so, seed va thu tu lang gieng: day la bo test da chay trong
                              final_benchmark cua anh Duc (test_id "ucs__<id>").
    build_correctness_cases() cac ca bien de kiem tra dung/sai (khong dung de so toc do).
    build_scaling_cases()     luoi mo, S-G cach d buoc (d = 2..30): do expanded theo khoang cach
                              (bieu do tren to A4).

Chay:  python ucs_biucs_testcases.py      -> in danh sach test + so node / so cung
"""
import math
import random

INF = float("inf")

REPETITIONS = {"BASELINE": 50, "BEST_CASE": 10, "WORST_CASE": 10, "STRESS": 3,
               "CORRECTNESS": 5, "SCALING": 5}


# =============================================================================
# Bo sinh do thi
# =============================================================================
def grid_graph(rows, cols, cost_fn=lambda cell: 1, walls=()):
    """Luoi 4 huong. Chi phi di VAO o v = cost_fn(v) -> do thi co huong neu cost khac nhau."""
    walls = set(walls)
    g = {}
    for r in range(rows):
        for c in range(cols):
            if (r, c) in walls:
                continue
            nb = {}
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                v = (r + dr, c + dc)
                if 0 <= v[0] < rows and 0 <= v[1] < cols and v not in walls:
                    nb[v] = cost_fn(v)
            g[(r, c)] = nb
    return g


def random_connected_graph(n, extra_edges_per_node, seed, wmax=20):
    """Do thi vo huong lien thong ngau nhien: cay khung + extra_edges_per_node*n canh them."""
    rnd = random.Random(seed)
    g = {i: {} for i in range(n)}

    def add(u, v, w):
        if u != v:
            g[u][v] = w
            g[v][u] = w
    for i in range(1, n):                      # cay khung -> chac chan lien thong
        add(i, rnd.randrange(i), rnd.randint(1, wmax))
    for _ in range(extra_edges_per_node * n):
        add(rnd.randrange(n), rnd.randrange(n), rnd.randint(1, wmax))
    return g


def chain_graph(n):
    g = {i: {} for i in range(n)}
    for i in range(n - 1):
        g[i][i + 1] = 1
        g[i + 1][i] = 1
    return g


def hub_graph(chain_len, leaves):
    """Co huong: start -> chuoi -> hub -> goal; hub co rat nhieu nut di vao (leaf -> hub)."""
    g = {("c", i): {("c", i + 1): 1} for i in range(chain_len)}
    hub = ("c", chain_len)
    g[hub] = {"goal": 1}
    g["goal"] = {}
    for k in range(leaves):
        g[("leaf", k)] = {hub: 1}
    return g


def open_grid_problem(d):
    """Luoi mo (3d+1)x(3d+1), chi phi 1, S va G cung hang giua, cach nhau d buoc.
    Kich thuoc du rong de vong song ban kinh d quanh S khong cham bien. d = 10 -> dung best_01 (31x31)."""
    n = 3 * d + 1
    m = n // 2
    s = (m, m - d // 2)
    return grid_graph(n, n), s, (m, s[1] + d)


def _romania():
    # import muon de tranh vong import (ucs_biucs_benchmark import lai file nay)
    from ucs_biucs_benchmark import romania_map, make_undirected
    return make_undirected(romania_map["roads"])


def _case(test_id, category, graph, start, goal, edge_costs, description):
    return {"test_id": test_id, "category": category, "graph": graph, "start": start,
            "goal": goal, "edge_costs": edge_costs, "description": description}


# =============================================================================
# 1. Bo test benchmark (da chay trong final_benchmark) - KHONG DOI
# =============================================================================
def build_test_cases():
    tests = []

    def add(*a):
        tests.append(_case(*a))

    romania = _romania()
    add("baseline_01", "BASELINE", romania, "Arad", "Bucharest", "road distance (teacher map)",
        "Teacher Romania map (Lec3/Lec4), undirected, same start/goal as the other pairs.")

    rnd = random.Random(7)
    add("best_01", "BEST_CASE", grid_graph(31, 31), (15, 10), (15, 20), "1 per move",
        "Open 31x31 grid, no obstacles, start/goal 10 steps apart in the middle: both directions branch "
        "equally, the two searches meet halfway, two radius-5 waves instead of one radius-10 wave.")
    add("best_02", "BEST_CASE", random_connected_graph(3000, 3, seed=2), 0, 2999, "random 1..20",
        "Random connected graph, 3000 nodes, average degree ~8: large branching factor at both ends, "
        "so nodes within radius r grow fast with r and two half-radius balls are much smaller.")

    add("worst_01", "WORST_CASE", chain_graph(2000), 0, 1999, "1 per edge",
        "Chain graph (branching factor 1): forward + backward together cover exactly the same nodes as "
        "UCS, so bidirectional search has no advantage, only extra bookkeeping.")
    add("worst_02", "WORST_CASE", hub_graph(50, 3000), ("c", 0), "goal", "1 per edge",
        "Directed graph: start -> 50-node chain -> hub -> goal, and 3000 leaves point into the hub. "
        "Forward branching is 1 but backward branching (in-degree) is 3000, so the backward search explodes.")
    walls = {(0, 2), (1, 2), (3, 2)}
    mud = {(2, 3): 5, (2, 4): 5}
    add("worst_03", "WORST_CASE", grid_graph(4, 6, lambda v: mud.get(v, 1), walls), (1, 0), (2, 5),
        "cost of the entered cell: 1, mud = 5 (directed)",
        "Team's 6x4 map (wall with one gap, two mud cells after the gap): tiny graph with a bottleneck, "
        "both waves already cover almost the whole map before the stop condition holds.")

    stress_cost = {}
    for r in range(150):
        for c in range(150):
            stress_cost[(r, c)] = rnd.randint(1, 9)
    add("stress_01", "STRESS", grid_graph(150, 150, lambda v: stress_cost[v]), (0, 0), (149, 149),
        "cost of the entered cell: random 1..9 (seed 7, directed)",
        "Large weighted grid, 22,500 nodes, corner to corner: start and goal far apart on a 2D map.")
    add("stress_02", "STRESS", random_connected_graph(20000, 3, seed=11), 0, 19999, "random 1..20",
        "Large random graph, 20,000 nodes, average degree ~8.")
    return tests


# =============================================================================
# 2. Ca bien / correctness (Section 9-11, 26)
# =============================================================================
def build_correctness_cases():
    romania = _romania()
    iso = dict(romania)
    iso["Atlantis"] = {}
    return [
        _case("corr_same_node", "CORRECTNESS", romania, "Arad", "Arad", "road distance",
              "Start equals goal: path [start], cost 0, root counted once."),
        _case("corr_blocked_only_arc", "CORRECTNESS", {"s": {"t": INF}, "t": {}}, "s", "t", "+inf = blocked",
              "The only arc is blocked: no path, cost inf; blocked arcs must not enter either wave."),
        _case("corr_isolated_goal", "CORRECTNESS", iso, "Arad", "Atlantis", "road distance",
              "Goal has no arcs: backward wave dies at once, result must be 'no path'."),
        _case("corr_directed_asymmetric", "CORRECTNESS",
              {"a": {"b": 1, "c": 5}, "b": {"c": 1}, "c": {"a": 1}}, "a", "c", "directed",
              "Directed triangle: optimum a->b->c = 2; backward search must use reversed arcs."),
        _case("corr_first_meet_not_optimal", "CORRECTNESS",
              {"s": {"m": 5, "x": 1}, "m": {"t": 5}, "x": {"y": 1}, "y": {"z": 1}, "z": {"t": 1}, "t": {}},
              "s", "t", "directed, mixed weights",
              "Waves first touch on the expensive route s-m-t (10); the stop rule topF+topB >= mu must "
              "keep searching and return s-x-y-z-t (4)."),
        _case("corr_zero_cost_edges", "CORRECTNESS",
              {0: {1: 0, 2: 3}, 1: {0: 0, 2: 0}, 2: {0: 3, 1: 0, 3: 2}, 3: {2: 2}}, 0, 3, "includes cost 0",
              "Zero-cost arcs: ties everywhere, optimum 2 must still be found."),
    ]


# =============================================================================
# 3. Scaling: luoi mo, khoang cach S-G tang dan (cho bieu do A4)
# =============================================================================
SCALING_DISTANCES = (2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 30)


def build_scaling_cases(distances=SCALING_DISTANCES):
    out = []
    for d in distances:
        g, s, t = open_grid_problem(d)
        n = 3 * d + 1
        out.append(_case(f"scaling_open_grid_d{d:02d}", "SCALING", g, s, t, "1 per move",
                         f"Open {n}x{n} grid, start/goal {d} steps apart on the middle row: "
                         f"UCS ~ one radius-{d} diamond (~2d^2), Bi-UCS ~ two radius-{d/2:g} diamonds (~d^2)."))
    return out


def all_cases():
    return build_test_cases() + build_correctness_cases() + build_scaling_cases()


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(f"{'test_id':<30} {'category':<12} {'nodes':>7} {'arcs':>7}  start -> goal")
    for t in all_cases():
        arcs = sum(len(nb) for nb in t["graph"].values())
        print(f"{t['test_id']:<30} {t['category']:<12} {len(t['graph']):>7} {arcs:>7}  {t['start']!r} -> {t['goal']!r}")

"""MODULE 2 (PLM) - Reseau fibre qui relie les sites ouverts au coeur de reseau.
Quels liens construire (binaire) et quel trafic y faire passer (continu) ?
+ Dijkstra (chapitre graphes) pour la distance fibre coeur -> site."""
import heapq

import gurobipy as gp
from gurobipy import GRB


def solve_m2(data, m1, fibre_cost_mult=1.0):
    links = data.links.set_index("link_id")
    E = list(links.index)
    ends = {e: (links.u[e], links.v[e]) for e in E}
    # un site non ouvert peut servir de point de passage
    nodes = ["CORE"] + list(data.sites.site_id)
    cost = {
        e: links.length_km[e] * data.params["fibre_cost_kdt_per_km"] * fibre_cost_mult for e in E}
    U = data.params["link_capacity_gbps"]
    # trafic a acheminer vers chaque site (sortie M1)
    D = {n: m1["load"].get(n, 0.0) for n in nodes}
    arcs = [(u, v) for u, v in ends.values()] + [(v, u)
                                                 for u, v in ends.values()]

    m = gp.Model("M2")
    m.Params.OutputFlag = 0
    # 1 si le lien e est construit
    y = m.addVars(E, vtype=GRB.BINARY, name="y")
    f = m.addVars(arcs, lb=0, name="f")             # trafic (Gbps) de u vers v

    # objectif : cout de construction
    m.setObjective(gp.quicksum(cost[e] * y[e] for e in E), GRB.MINIMIZE)
    # (1) conservation du flot : ce qui entre - ce qui sort = demande du site
    for n in nodes:
        if n != "CORE":
            m.addConstr(f.sum("*", n) - f.sum(n, "*") == D[n], f"flot_{n}")
    # (2) un lien transporte du trafic seulement s'il est construit (cout fixe)
    for e, (u, v) in ends.items():
        m.addConstr(f[u, v] + f[v, u] <= U * y[e], f"capacite_{e}")

    m.optimize()
    if m.Status != GRB.OPTIMAL:
        return {"ok": False, "message": "M2 infaisable : capacite des liens insuffisante."}

    built = [e for e in E if y[e].X > 0.5]
    # trafic reel = flot net |f_uv - f_vu| : M2 ne minimise que le cout, donc la solution
    # peut contenir une circulation inutile (f_uv et f_vu > 0) qui gonfle f_uv + f_vu
    traffic = {e: abs(f[ends[e]].X - f[ends[e][1], ends[e][0]].X) for e in built}
    dist = dijkstra([(ends[e][0], ends[e][1], links.length_km[e])
                    for e in built], "CORE")
    return {
        "ok": True, "built": built, "ends": ends, "traffic": traffic,
        "cost": sum(cost[e] for e in built),
        "km": sum(links.length_km[e] for e in built),
        "dist_km": {j: dist.get(j) for j in m1["opened"]},
        "size": (m.NumVars, m.NumConstrs), "time": m.Runtime,
    }


def dijkstra(edges, source):
    """Plus courts chemins depuis source. edges : liste de (u, v, longueur)."""
    neighbours = {}
    for u, v, w in edges:
        neighbours.setdefault(u, []).append((v, w))
        neighbours.setdefault(v, []).append((u, w))
    dist = {source: 0.0}
    heap = [(0.0, source)]
    done = set()
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        for v, w in neighbours.get(u, []):
            if d + w < dist.get(v, float("inf")):
                dist[v] = d + w
                heapq.heappush(heap, (d + w, v))
    return dist

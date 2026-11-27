"""M2 : liaisons fibre pour relier les sites ouverts au coeur (PLM), sans interface.

Modele : flux monocommodite sur graphe non oriente.
    w[e] binaire : lien e construit
    f : flux dans chaque sens, f_uv + f_vu <= capacite_lien * w[e]
    conservation : le coeur fournit la somme des demandes, chaque site ouvert la consomme
Demande d'un site = charge M1 en Gbps (sans division par la surreservation).
"""
import heapq
import time

import gurobipy as gp
from gurobipy import GRB

CORE = "CORE"


def _shortest_from_core(links_rows, built):
    adj = {}
    for l in links_rows:
        if l.link_id in built:
            adj.setdefault(l.u, []).append((l.v, l.length_km))
            adj.setdefault(l.v, []).append((l.u, l.length_km))
    dist = {CORE: 0.0}
    heap = [(0.0, CORE)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, float("inf")):
            continue
        for v, w in adj.get(u, []):
            if d + w < dist.get(v, float("inf")):
                dist[v] = d + w
                heapq.heappush(heap, (d + w, v))
    return dist


def solve_m2(data, m1, fibre_cost_mult=1.0, time_limit=60):
    t0 = time.time()
    if not m1["ok"]:
        return {"ok": False, "message": "M2 ne peut pas tourner : M1 infaisable."}

    cap = data.params["link_capacity_gbps"]
    cost_km = data.params["fibre_cost_kdt_per_km"] * fibre_cost_mult
    links = list(data.links.itertuples(index=False))
    nodes = sorted(set(data.links.u) | set(data.links.v))
    opened = m1["opened"]

    supply = {n: 0.0 for n in nodes}
    for s in opened:
        if s not in supply:
            return {"ok": False, "message": f"Site {s} absent du graphe fibre."}
        supply[CORE] += m1["load"][s]
        supply[s] -= m1["load"][s]

    model = gp.Model("M2_fibre")
    model.Params.OutputFlag = 0
    model.Params.TimeLimit = time_limit

    w = {e.link_id: model.addVar(vtype=GRB.BINARY, name=f"w_{e.link_id}") for e in links}
    f = {}
    for e in links:
        f[(e.u, e.v)] = model.addVar(lb=0.0, name=f"f_{e.link_id}_fwd")
        f[(e.v, e.u)] = model.addVar(lb=0.0, name=f"f_{e.link_id}_bwd")
        model.addConstr(f[(e.u, e.v)] + f[(e.v, e.u)] <= cap * w[e.link_id], name=f"cap_{e.link_id}")

    for n in nodes:
        out_f = gp.quicksum(f[(n, v)] for (a, v) in f if a == n)
        in_f = gp.quicksum(f[(v, n)] for (v, b) in f if b == n)
        model.addConstr(out_f - in_f == supply[n], name=f"bal_{n}")

    model.setObjective(gp.quicksum(e.length_km * cost_km * w[e.link_id] for e in links), GRB.MINIMIZE)
    model.optimize()
    elapsed = time.time() - t0
    size = {"vars": model.NumVars, "constrs": model.NumConstrs}

    if model.SolCount == 0:
        return {"ok": False, "message": "M2 infaisable.", "size": size, "time": elapsed}

    built = [e.link_id for e in links if w[e.link_id].X > 0.5]
    built_set = set(built)
    traffic = {e.link_id: f[(e.u, e.v)].X + f[(e.v, e.u)].X for e in links if e.link_id in built_set}
    dist_all = _shortest_from_core(links, built_set)
    return {
        "ok": True,
        "built": built,
        "ends": {e.link_id: (e.u, e.v) for e in links},
        "traffic": traffic,
        "cost": model.ObjVal,
        "km": float(sum(e.length_km for e in links if e.link_id in built_set)),
        "dist_km": {s: dist_all.get(s) for s in opened},
        "size": size,
        "time": elapsed,
    }
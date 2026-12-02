"""MODULE 6 (PLNE) - Tournee de maintenance d'un technicien sur une journee.

Le technicien part du coeur de reseau et doit revenir avant la fin de sa journee. Il ne
peut pas visiter tous les sites : lesquels visiter, et dans quel ordre, pour maximiser la
priorite totale ? Priorite 3 : site qui dessert une zone critique ; 2 : site sature dans M3 ;
1 : autre site. Formulation : tournee avec selection (orienteering), sous-tours exclus par MTZ.

Entrees : sites ouverts et zones de M1, sites satures de M3, position du coeur.
Parametres : params.json, section "maintenance" (valeurs par defaut ci-dessous).
"""
import gurobipy as gp
from gurobipy import GRB

from .m1_sites import distance_km

DEFAULTS = {"speed_kmh": 30.0, "detour": 1.3, "visit_h": 0.75, "workday_h": 8.0}
CORE = "CORE"


def priorities(data, m1, m3=None):
    zones = data.zones.set_index("zone_id")
    critical = {j for i, j in m1["assign"].items() if zones.critical[i] == 1}
    saturated = set((m3 or {}).get("saturated", []))
    return {j: 3 if j in critical else 2 if j in saturated else 1 for j in m1["opened"]}


def solve_m6(data, m1, m3=None, **override):
    p = {**DEFAULTS, **data.params.get("maintenance", {}), **override}
    sites = data.sites.set_index("site_id")
    core = data.params["core"]
    pos = {CORE: (core["lat"], core["lon"])}
    pos.update({j: (sites.lat[j], sites.lon[j]) for j in m1["opened"]})
    N, S = list(pos), list(m1["opened"])
    n = len(N)
    km = {(i, j): p["detour"] * distance_km(*pos[i], *pos[j]) for i in N for j in N if i != j}
    hours = {a: d / p["speed_kmh"] for a, d in km.items()}
    w = priorities(data, m1, m3)

    m = gp.Model("M6")
    m.Params.OutputFlag = 0
    x = m.addVars(km.keys(), vtype=GRB.BINARY, name="x")   # 1 si le technicien va de i a j
    y = m.addVars(S, vtype=GRB.BINARY, name="y")           # 1 si le site j est visite
    u = m.addVars(S, lb=1, ub=n - 1, vtype=GRB.INTEGER, name="u")   # rang de visite (MTZ)

    # objectif : priorite des sites visites (le petit terme prefere la tournee la plus courte)
    m.setObjective(gp.quicksum(w[j] * y[j] for j in S) - 0.001 * x.prod(km), GRB.MAXIMIZE)

    # (1) le technicien part du coeur et y revient
    m.addConstr(x.sum(CORE, "*") == 1, "depart")
    m.addConstr(x.sum("*", CORE) == 1, "retour")
    # (2) un site visite a exactement une entree et une sortie, un site non visite aucune
    m.addConstrs((x.sum(j, "*") == y[j] for j in S), "sortie")
    m.addConstrs((x.sum("*", j) == y[j] for j in S), "entree")
    # (3) duree de la journee : trajets + temps passe sur chaque site visite
    m.addConstr(x.prod(hours) + p["visit_h"] * y.sum() <= p["workday_h"], "journee")
    # (4) pas de sous-tour (Miller-Tucker-Zemlin)
    m.addConstrs((u[i] - u[j] + (n - 1) * x[i, j] <= n - 2 for i in S for j in S if i != j), "mtz")

    m.optimize()
    if m.Status != GRB.OPTIMAL:
        return {"ok": False, "message": "M6 infaisable : la journée est trop courte pour quitter "
                                        "le coeur et y revenir."}

    succ = {i: j for (i, j) in km if x[i, j].X > 0.5}
    tour = [CORE]
    while True:
        tour.append(succ[tour[-1]])
        if tour[-1] == CORE:
            break
    visited = tour[1:-1]
    travel = sum(km[a, b] for a, b in zip(tour, tour[1:]))
    return {
        "ok": True, "tour": tour, "visited": visited,
        "skipped": [j for j in S if j not in visited], "priority": w,
        "km": travel, "hours": travel / p["speed_kmh"] + p["visit_h"] * len(visited),
        "params": p, "size": (m.NumVars, m.NumConstrs), "time": m.Runtime,
    }
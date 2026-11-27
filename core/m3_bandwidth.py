"""MODULE 3 (PL) - Partage de la bande passante au cours de la journee.
Pour chaque site ouvert, chaque service et chaque periode : quel debit servir
pour maximiser le revenu, sur le reseau fibre construit par M2 ?"""
import gurobipy as gp
from gurobipy import GRB


def solve_m3(data, m1, m2, demand_mult=1.0):
    zones = data.zones.set_index("zone_id")
    sites = data.sites.set_index("site_id")
    services = data.services.set_index("service")
    periods = data.periods.set_index("period")
    J, S, T = m1["opened"], list(services.index), list(periods.index)
    U = data.params["link_capacity_gbps"]

    # demande (Gbps) du site j pour le service s en periode t = zones rattachees (M1) x charge horaire
    dem = {}
    for j in J:
        my_zones = [i for i, jj in m1["assign"].items() if jj == j]
        for s in S:
            peak = sum(zones.loc[i, "dem_" + s]
                       for i in my_zones) / 1000 * demand_mult
            for t in T:
                dem[j, s, t] = peak * periods.load_factor[t]

    # reseau construit par M2
    ends = m2["ends"]
    arcs = [ends[e] for e in m2["built"]] + \
        [(ends[e][1], ends[e][0]) for e in m2["built"]]
    nodes = {n for a in arcs for n in a} | set(J)

    m = gp.Model("M3")
    m.Params.OutputFlag = 0
    keys = list(dem)
    b = m.addVars(keys, lb=0, ub=[dem[k]
                  for k in keys], name="b")   # debit servi (Gbps)
    f = m.addVars([(u, v, t) for u, v in arcs for t in T], lb=0, name="f")

    # objectif : revenu
    m.setObjective(gp.quicksum(services.revenue_per_gbps[s] * b[j, s, t] for j, s, t in keys),
                   GRB.MAXIMIZE)
    # (1) qualite de service minimale par service
    m.addConstrs((b[j, s, t] >= services.min_ratio[s] * dem[j, s, t]
                 for j, s, t in keys), "qos")
    # (2) capacite radio de chaque site
    radio = m.addConstrs(
        (b.sum(j, "*", t) <= sites.capacity_gbps[j] for j in J for t in T), "radio")
    for t in T:
        # (3) conservation du flot sur le reseau fibre
        for n in nodes - {"CORE"}:
            served = b.sum(n, "*", t) if n in J else 0
            m.addConstr(f.sum("*", n, t) - f.sum(n, "*", t)
                        == served, f"flot_{n}_{t}")
        # (4) capacite des liens construits
        for e in m2["built"]:
            u, v = ends[e]
            m.addConstr(f[u, v, t] + f[v, u, t] <= U, f"lien_{e}_{t}")

    m.optimize()
    if m.Status != GRB.OPTIMAL:
        return {"ok": False, "message": "M3 infaisable : qualite de service minimale impossible."}

    total_dem = sum(dem.values())
    total_served = sum(b[k].X for k in keys)
    by_period = [{"period": periods.label[t], "service": services.label[s],
                  "demand": sum(dem[j, s, t] for j in J), "served": sum(b[j, s, t].X for j in J)}
                 for t in T for s in S]
    # valeur duale = revenu supplementaire si on ajoute 1 Gbps de capacite radio
    duals = {(j, periods.label[t]): radio[j, t].Pi for j in J for t in T}
    return {
        "ok": True, "revenue": m.ObjVal, "served_pct": 100 * total_served / total_dem,
        "by_period": by_period, "duals": duals,
        "saturated": sorted({j for (j, t), v in duals.items() if v > 1e-6}),
        "size": (m.NumVars, m.NumConstrs), "time": m.Runtime,
    }

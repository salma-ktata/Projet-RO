"""M1 : choix des sites d'antennes (PLNE), sans interface.

Une zone critique doit obligatoirement etre couverte.
Les autres zones sont couvertes si le budget le permet, avec un poids
population (x critical_weight pour les zones critiques).
"""
import math
import time

import gurobipy as gp
from gurobipy import GRB


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def coverage(data, sites_ok):
    """{zone_id: [site_id, ...]} pour les sites autorises."""
    cov = {}
    for _, z in data.zones.iterrows():
        cov[z.zone_id] = [
            s.site_id
            for _, s in data.sites.iterrows()
            if s.site_id in sites_ok and haversine_km(z.lat, z.lon, s.lat, s.lon) <= s.radius_km
        ]
    return cov


def solve_m1(data, closed_sites=(), budget_mult=1.0, critical_weight=3.0, time_limit=60):
    t0 = time.time()
    budget = data.params["budget_kdt"] * budget_mult
    sites = data.sites.set_index("site_id")
    zones = data.zones.set_index("zone_id")
    sites_ok = [s for s in sites.index if s not in set(closed_sites)]
    cov = coverage(data, sites_ok)

    model = gp.Model("M1_sites")
    model.Params.OutputFlag = 0
    model.Params.TimeLimit = time_limit

    x = model.addVars(sites_ok, vtype=GRB.BINARY, name="x")
    y = model.addVars(zones.index, vtype=GRB.BINARY, name="y")

    for z, sz in cov.items():
        if sz:
            model.addConstr(y[z] <= gp.quicksum(x[s] for s in sz), name=f"cov_{z}")
        else:
            model.addConstr(y[z] == 0, name=f"cov_{z}")
        if zones.loc[z, "critical"] == 1:
            model.addConstr(y[z] == 1, name=f"crit_{z}")

    model.addConstr(
        gp.quicksum(sites.loc[s, "cost_kdt"] * x[s] for s in sites_ok) <= budget,
        name="budget",
    )

    model.setObjective(
        gp.quicksum(
            zones.loc[z, "population_k"] * (critical_weight if zones.loc[z, "critical"] == 1 else 1)
            * y[z]
            for z in zones.index
        ),
        GRB.MAXIMIZE,
    )
    model.optimize()
    elapsed = time.time() - t0
    size = {"vars": model.NumVars, "constrs": model.NumConstrs}

    if model.Status == GRB.INFEASIBLE or model.SolCount == 0:
        return {
            "ok": False,
            "message": "M1 infaisable : une zone critique ne peut pas etre couverte "
                       "avec les sites et le budget disponibles.",
            "size": size, "time": elapsed,
        }

    opened = [s for s in sites_ok if x[s].X > 0.5]
    covered = [z for z in zones.index if y[z].X > 0.5]
    assign = {}
    for z in covered:
        cands = [s for s in cov[z] if s in opened]
        if cands:
            assign[z] = min(cands, key=lambda s: haversine_km(
                zones.loc[z, "lat"], zones.loc[z, "lon"], sites.loc[s, "lat"], sites.loc[s, "lon"]))

    load = {s: 0.0 for s in opened}
    for z, s in assign.items():
        load[s] += float(zones.loc[z, ["dem_voice", "dem_video", "dem_data"]].sum()) / 1000.0

    total_pop = float(zones.population_k.sum())
    covered_pop = float(sum(zones.loc[z, "population_k"] for z in assign))
    return {
        "ok": True,
        "opened": opened,
        "assign": assign,
        "load": load,
        "cost": float(sum(sites.loc[s, "cost_kdt"] for s in opened)),
        "budget": budget,
        "covered_pop": covered_pop,
        "coverage_pct": 100.0 * covered_pop / total_pop,
        "uncovered": [z for z in zones.index if z not in assign],
        "size": size,
        "time": elapsed,
    }
"""MODULE 1 (PLNE) - Choix des sites d'antennes 5G.
Quels sites ouvrir, avec un budget limite, pour couvrir le plus d'habitants ?"""
import math

import gurobipy as gp
from gurobipy import GRB


def distance_km(lat1, lon1, lat2, lon2):
    """Distance a vol d'oiseau (formule de haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def solve_m1(data, demand_mult=1.0, budget_mult=1.0, closed_sites=()):
    zones = data.zones.set_index("zone_id")
    sites = data.sites.set_index("site_id")
    I, J = list(zones.index), list(sites.index)

    # parametres
    # milliers d'habitants
    pop = zones.population_k
    demand = (zones.dem_voice + zones.dem_video +
              zones.dem_data) / 1000 * demand_mult  # Gbps
    budget = data.params["budget_kdt"] * budget_mult
    overbooking = data.params["overbooking"]
    # paires (zone, site) possibles : la zone est dans le rayon du site
    pairs = [(i, j) for i in I for j in J
             if distance_km(zones.lat[i], zones.lon[i], sites.lat[j], sites.lon[j]) <= sites.radius_km[j]]

    m = gp.Model("M1")
    m.Params.OutputFlag = 0
    # 1 si le site j est ouvert
    y = m.addVars(J, vtype=GRB.BINARY, name="y")
    # 1 si la zone i est servie par j
    x = m.addVars(pairs, vtype=GRB.BINARY, name="x")

    # objectif : population couverte (petite penalite de cout pour departager)
    m.setObjective(gp.quicksum(pop[i] * x[i, j] for i, j in pairs)
                   - 0.01 * gp.quicksum(sites.cost_kdt[j] * y[j] for j in J), GRB.MAXIMIZE)

    # (1) budget
    m.addConstr(gp.quicksum(sites.cost_kdt[j] * y[j]
                for j in J) <= budget, "budget")
    # (2) une zone est servie par au plus un site
    m.addConstrs((x.sum(i, "*") <= 1 for i in I), "un_site")
    # (3) on ne peut etre servi que par un site ouvert
    m.addConstrs((x[i, j] <= y[j] for i, j in pairs), "site_ouvert")
    # (4) capacite radio du site (avec taux de surreservation)
    m.addConstrs((gp.quicksum(demand[i] * x[i, jj] for i, jj in pairs if jj == j)
                  <= overbooking * sites.capacity_gbps[j] * y[j] for j in J), "capacite")
    # (5) les zones critiques (hopital, aeroport...) doivent etre couvertes
    m.addConstrs(
        (x.sum(i, "*") == 1 for i in I if zones.critical[i] == 1), "critique")
    # scenario : sites en panne
    for j in closed_sites:
        y[j].UB = 0

    m.optimize()
    if m.Status != GRB.OPTIMAL:
        return {"ok": False, "message": "M1 infaisable : une zone critique ne peut plus etre couverte "
                                        "(budget trop faible ou site indispensable en panne)."}

    opened = [j for j in J if y[j].X > 0.5]
    assign = {i: j for i, j in pairs if x[i, j].X > 0.5}
    load = {j: sum(demand[i] for i in assign if assign[i] == j)
            for j in opened}
    covered = sum(pop[i] for i in assign)
    return {
        "ok": True, "opened": opened, "assign": assign, "load": load,
        "cost": sum(sites.cost_kdt[j] for j in opened),
        "covered_pop": covered, "coverage_pct": 100 * covered / pop.sum(),
        "uncovered": [i for i in I if i not in assign],
        "size": (m.NumVars, m.NumConstrs), "time": m.Runtime,
    }

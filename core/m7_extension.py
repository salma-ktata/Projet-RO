"""MODULE 7 (PLM) - Extension de la capacite radio sur plusieurs annees.

La demande augmente chaque annee. Sur chaque site ouvert, on peut ajouter de la capacite
radio : chaque intervention coute un montant fixe (deplacement, travaux) plus un cout par
Gbps ajoute, avec un budget annuel. Le trafic qui depasse la capacite est perdu (penalite).
Quels sites etendre, quelle annee, et de combien ?

Entrees : sites ouverts et charge de pointe de M1.
Sortie renvoyee a M3 : les nouvelles capacites des sites (voir expanded_data), pour
recalculer le revenu de la derniere annee.
Parametres : params.json, section "expansion" (valeurs par defaut ci-dessous).
"""
import gurobipy as gp
from gurobipy import GRB

from .data import Data

DEFAULTS = {"years": 3, "growth_pct": 15.0, "fixed_cost_kdt": 40.0, "cost_kdt_per_gbps": 25.0,
            "max_add_gbps": 6.0, "budget_kdt_per_year": 150.0, "penalty_kdt_per_gbps": 120.0}


def solve_m7(data, m1, **override):
    p = {**DEFAULTS, **data.params.get("expansion", {}), **override}
    cap = data.sites.set_index("site_id").capacity_gbps
    rho = data.params["overbooking"]
    J = list(m1["opened"])
    Y = list(range(1, int(p["years"]) + 1))
    g = 1 + p["growth_pct"] / 100
    # charge de pointe (Gbps) de chaque site ouvert, chaque annee
    load = {(j, t): m1["load"][j] * g ** t for j in J for t in Y}

    m = gp.Model("M7")
    m.Params.OutputFlag = 0
    z = m.addVars(J, Y, vtype=GRB.BINARY, name="z")   # 1 si on intervient sur j l'annee t
    q = m.addVars(J, Y, lb=0, name="q")               # capacite ajoutee (Gbps)
    lost = m.addVars(J, Y, lb=0, name="lost")         # trafic de pointe perdu (Gbps)

    # objectif : investissement + penalite du trafic perdu (kDT)
    m.setObjective(gp.quicksum(p["fixed_cost_kdt"] * z[j, t] + p["cost_kdt_per_gbps"] * q[j, t]
                               + p["penalty_kdt_per_gbps"] * lost[j, t] for j in J for t in Y),
                   GRB.MINIMIZE)
    # (1) capacite : charge <= surreservation x (capacite initiale + ajouts deja faits) + perte
    m.addConstrs((load[j, t] <= rho * (cap[j] + gp.quicksum(q[j, s] for s in Y if s <= t))
                  + lost[j, t] for j in J for t in Y), "capacite")
    # (2) on n'ajoute de la capacite que si on intervient (cout fixe), au plus max_add_gbps
    m.addConstrs((q[j, t] <= p["max_add_gbps"] * z[j, t] for j in J for t in Y), "intervention")
    # (3) budget annuel
    m.addConstrs((gp.quicksum(p["fixed_cost_kdt"] * z[j, t] + p["cost_kdt_per_gbps"] * q[j, t]
                              for j in J) <= p["budget_kdt_per_year"] for t in Y), "budget")

    m.optimize()
    if m.Status != GRB.OPTIMAL:
        return {"ok": False, "message": "M7 infaisable : vérifiez le budget et les paramètres."}

    added = {j: sum(q[j, t].X for t in Y) for j in J}
    plan = [{"annee": t,
             "sites etendus": [j for j in J if z[j, t].X > 0.5],
             "capacite ajoutee (Gbps)": round(sum(q[j, t].X for j in J), 2),
             "cout (kDT)": round(sum(p["fixed_cost_kdt"] * z[j, t].X + p["cost_kdt_per_gbps"] * q[j, t].X
                                     for j in J), 1),
             "trafic perdu (Gbps)": round(sum(lost[j, t].X for j in J), 2)} for t in Y]
    # sans extension : trafic perdu chaque annee (pour comparer)
    lost_without = {t: float(sum(max(0.0, load[j, t] - rho * cap[j]) for j in J)) for t in Y}
    return {
        "ok": True, "plan": plan, "added": added,
        "cost": sum(r["cout (kDT)"] for r in plan),
        "lost_without": lost_without, "demand_growth": g ** Y[-1], "params": p,
        "size": (m.NumVars, m.NumConstrs), "time": m.Runtime,
    }


def expanded_data(data, m7):
    """Copie des donnees avec les capacites des sites apres extension (pour relancer M3)."""
    sites = data.sites.copy()
    sites["capacity_gbps"] = [c + m7["added"].get(j, 0.0)
                              for j, c in zip(sites.site_id, sites.capacity_gbps)]
    return Data({**data.tables, "sites": sites}, data.params)
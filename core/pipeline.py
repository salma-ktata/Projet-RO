""" Enchainement des modules M1, M2 et M3 pour la resolution du probleme d'optimisation. """
from dataclasses import dataclass, field
import pandas as pd
from .m1_sites import solve_m1
from .m2_fibre import solve_m2
from .m3_bandwidth import solve_m3


@dataclass
class Scenario:
    name: str = "Reference"
    demand_mult: float = 1.0  # variation de la demande
    budget_mult: float = 1.0  # variation du budget
    fibre_cost_mult: float = 1.0  # variation du cout de la fibre
    closed_sites: list = field(default_factory=list)  # liste des sites fermes


PRESETS = [
    Scenario("Reference"),
    Scenario("Demande +30%", demand_mult=1.3),
    Scenario("Budget -20%", budget_mult=0.8),
    Scenario("Panne site S01", closed_sites=["S01"]),
    Scenario("Fibre +50%", fibre_cost_mult=1.5),
    Scenario("Panne site S03", closed_sites=["S03"]),

]


def run(data, sc=Scenario()):
    """Lance les 3 modules ; la sortie de chaque module est l'entrée du suivant."""
    res = {"name": sc.name, "error": None}
    res["m1"] = solve_m1(data, sc.demand_mult, sc.budget_mult, sc.closed_sites)
    if not res["m1"]["ok"]:
        res["error"] = res["m1"]["message"]
        return res
    res["m2"] = solve_m2(data, res["m1"], sc.fibre_cost_mult)
    if not res["m2"]["ok"]:
        res["error"] = res["m2"]["message"]
        return res
    res["m3"] = solve_m3(data, res["m1"], res["m2"], sc.demand_mult)
    if not res["m3"]["ok"]:
        res["error"] = res["m3"]["message"]
        return res
    return res


def kpis(res):
    """Indicateurs cles d'un scenario (une ligne du tableau de comparaison)."""

    k = {"Scenario": res["name"]}

    if res.get("m1", {}).get("ok"):
        m1 = res["m1"]

        k["Sites ouverts"] = len(m1["opened"])
        k["Couverture (%)"] = round(m1["coverage_pct"], 1)
        k["Cout sites (kDT)"] = round(m1["cost"])

        if res.get("m2", {}).get("ok"):
            m2 = res["m2"]

            k["Cout fibre (kDT)"] = round(m2["cost"])
            k["Fibre (km)"] = round(m2["km"], 1)
            k["Distance max coeur-site (km)"] = round(
                max(m2["dist_km"].values()), 1
            )

            k["Investissement total (kDT)"] = (
                k["Cout sites (kDT)"] + k["Cout fibre (kDT)"]
            )

        if res.get("m3", {}).get("ok"):
            k["Revenu / jour (DT)"] = round(res["m3"]["revenue"])
            k["Trafic servi (%)"] = round(res["m3"]["served_pct"], 1)

    k["Statut"] = "OK" if not res["error"] else "Infaisable"

    return k


def result_tables(data, res):
    """Resultats sous forme de tableaux (pour l'affichage et l'export Excel)."""

    t = {"KPI": pd.DataFrame([kpis(res)])}

    if res.get("m1", {}).get("ok"):
        m1 = res["m1"]
        zones = data.zones.set_index("zone_id")

        t["M1_zones"] = pd.DataFrame([
            {
                "zone": i,
                "nom": zones.name[i],
                "site": m1["assign"].get(i, "non couverte")
            }
            for i in zones.index
        ])

        cap = data.sites.set_index("site_id").capacity_gbps

        t["M1_sites"] = pd.DataFrame([
            {
                "site": j,
                "charge (Gbps)": round(m1["load"][j], 2),
                "capacite (Gbps)": cap[j]
            }
            for j in m1["opened"]
        ])

        if res.get("m2", {}).get("ok"):
            m2 = res["m2"]

            t["M2_liens"] = pd.DataFrame([
                {
                    "lien": e,
                    "de": m2["ends"][e][0],
                    "vers": m2["ends"][e][1],
                    "trafic (Gbps)": round(m2["traffic"][e], 2)
                }
                for e in m2["built"]
            ])

        if res.get("m3", {}).get("ok"):
            t["M3_periodes"] = pd.DataFrame(
                res["m3"]["by_period"]
            ).round(2)

    return t

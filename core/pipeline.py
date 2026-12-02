"""Enchainement des modules M1 -> M2 -> M4 -> M3 et scenarios.

M4 (securisation) s'insere entre M2 et M3 : M3 partage la bande passante sur le reseau
final (liens de M2 + liens de secours), puis M3 est relance apres la coupure de chaque
lien de M2 pour verifier que la qualite de service minimale tient toujours.
"""
from dataclasses import dataclass, field

import pandas as pd

from .data import with_total_demand

from .m1_sites import solve_m1
from .m2_fibre import solve_m2
from .m3_bandwidth import solve_m3
from .m4_resilience import cut_analysis, solve_m4
from .m5_energie import solve_m5
from .m6_maintenance import solve_m6
from .m7_extension import solve_m7

# niveau de protection de M4 -> (libelle, rho de solve_m4)
PROTECTION = {
    "qos": ("QoS minimale de M3", None),        # part minimale de chaque service (min_ratio)
    "full": ("Trafic total (100 %)", 1.0),
    "critical": ("Zones critiques seules", 0.0),
    "none": ("Aucune (M4 désactivé)", None),
}


@dataclass
class Scenario:
    name: str = "Reference"
    demand_mult: float = 1.0       # variation de la demande
    budget_mult: float = 1.0       # variation du budget
    fibre_cost_mult: float = 1.0   # variation du cout de la fibre
    closed_sites: list = field(default_factory=list)   # sites en panne
    protection: str = "qos"        # M4 : "qos", "full", "critical" ou "none"
    # modules complementaires : valeurs qui remplacent celles de params.json, par module
    # ex. {"m5": {"battery_kwh": 80}, "m6": {"workday_h": 6}, "m7": {"growth_pct": 25}}
    options: dict = field(default_factory=dict)


PRESETS = [
    Scenario("Reference"),
    Scenario("Demande +30%", demand_mult=1.3),
    Scenario("Budget -20%", budget_mult=0.8),
    Scenario("Panne site S01", closed_sites=["S01"]),
    Scenario("Fibre +50%", fibre_cost_mult=1.5),
    Scenario("Panne site S03", closed_sites=["S03"]),
    Scenario("Protection totale", protection="full"),
    Scenario("Zones critiques seules", protection="critical"),
    Scenario("Sans protection", protection="none"),
    Scenario("Batteries 80 kWh", options={"m5": {"battery_kwh": 80.0, "battery_kw": 20.0}}),
    Scenario("Journee de 6 h", options={"m6": {"workday_h": 6.0}}),
    Scenario("Croissance 25 %/an", options={"m7": {"growth_pct": 25.0}}),
]


def network(m2, m4):
    """Reseau final : liens construits par M2 + liens de secours de M4."""
    return {"ends": m2["ends"], "built": list(m2["built"]) + list(m4.get("added", []))}


def m3_under_cuts(data, m1, net, links, demand_mult=1.0):
    """Relance M3 apres la coupure de chacun des liens donnes, sur le reseau net."""
    rows = []
    for w in links:
        degraded = {"ends": net["ends"], "built": [e for e in net["built"] if e != w]}
        r = solve_m3(data, m1, degraded, demand_mult)
        rows.append({"link": w, "ok": r["ok"], "revenue": r.get("revenue"),
                     "served_pct": r.get("served_pct")})
    return rows


def run(data, sc=Scenario()):
    """Lance les 4 modules ; la sortie de chaque module est l'entree du suivant."""
    res = {"name": sc.name, "error": None}
    res["m1"] = solve_m1(with_total_demand(data), demand_mult=sc.demand_mult, budget_mult=sc.budget_mult,
                         closed_sites=sc.closed_sites)
    if not res["m1"]["ok"]:
        res["error"] = res["m1"]["message"]
        return res
    res["m2"] = solve_m2(data, res["m1"], sc.fibre_cost_mult)
    if not res["m2"]["ok"]:
        res["error"] = res["m2"]["message"]
        return res
    if sc.protection == "none":
        res["m4"] = cut_analysis(data, res["m1"], res["m2"])
    else:
        res["m4"] = solve_m4(data, res["m1"], res["m2"], PROTECTION[sc.protection][1],
                             sc.fibre_cost_mult, sc.demand_mult)
        if not res["m4"]["ok"]:
            res["error"] = res["m4"]["message"]
            return res
    net = network(res["m2"], res["m4"])
    res["m3"] = solve_m3(data, res["m1"], net, sc.demand_mult)
    if not res["m3"]["ok"]:
        res["error"] = res["m3"]["message"]
        return res
    res["m3_cuts"] = m3_under_cuts(data, res["m1"], net, res["m2"]["built"], sc.demand_mult)
    res["m5"] = solve_m5(data, res["m1"], sc.demand_mult, **sc.options.get("m5", {}))
    res["m6"] = solve_m6(data, res["m1"], res["m3"], **sc.options.get("m6", {}))
    res["m7"] = solve_m7(data, res["m1"], **sc.options.get("m7", {}))
    return res


def kpis(res):
    """Indicateurs cles d'un scenario (une ligne du tableau de comparaison)."""
    k = {"Scenario": res["name"]}
    m1, m2, m4, m3 = (res.get(x, {}) for x in ("m1", "m2", "m4", "m3"))
    if m1.get("ok"):
        k["Sites ouverts"] = len(m1["opened"])
        k["Couverture (%)"] = round(m1["coverage_pct"], 1)
        k["Cout sites (kDT)"] = round(m1["cost"])
    if m2.get("ok"):
        k["Cout fibre (kDT)"] = round(m2["cost"])
        k["Fibre (km)"] = round(m2["km"], 1)
        k["Distance max coeur-site (km)"] = round(
            max(m2["dist_km"].values()), 1)
    if m4.get("ok"):
        k["Cout secours (kDT)"] = round(m4["cost"])
        k["Liens de secours"] = len(m4["added"])
        k["Investissement total (kDT)"] = (k["Cout sites (kDT)"] + k["Cout fibre (kDT)"]
                                           + k["Cout secours (kDT)"])
        k["Pire coupure (%)"] = round(m4["worst_after"], 1)
    if m3.get("ok"):
        k["Revenu / jour (DT)"] = round(m3["revenue"])
        k["Trafic servi (%)"] = round(m3["served_pct"], 1)
        cuts = res.get("m3_cuts", [])
        if cuts:
            held = [c for c in cuts if c["ok"]]
            k["Coupures tenues par M3 (%)"] = round(100 * len(held) / len(cuts))
            # revenu garanti : defini seulement si M3 reste realisable apres toutes les coupures
            k["Revenu pire coupure (DT)"] = (round(min(c["revenue"] for c in held))
                                             if len(held) == len(cuts) else None)
    if res.get("m5", {}).get("ok"):
        k["Cout energie / jour (DT)"] = round(res["m5"]["cost"])
    if res.get("m6", {}).get("ok"):
        k["Sites visites (maintenance)"] = len(res["m6"]["visited"])
    if res.get("m7", {}).get("ok"):
        k["Cout extension (kDT)"] = round(res["m7"]["cost"])
    k["Statut"] = "OK" if not res["error"] else "Infaisable"
    return k


def result_tables(data, res):
    """Resultats sous forme de tableaux (pour l'affichage et l'export Excel)."""
    t = {"KPI": pd.DataFrame([kpis(res)])}
    if res.get("m1", {}).get("ok"):
        m1 = res["m1"]
        zones = data.zones.set_index("zone_id")
        t["M1_zones"] = pd.DataFrame([{"zone": i, "nom": zones.name[i],
                                       "site": m1["assign"].get(i, "non couverte")} for i in zones.index])
        cap = data.sites.set_index("site_id").capacity_gbps
        t["M1_sites"] = pd.DataFrame([{"site": j, "charge (Gbps)": round(m1["load"][j], 2),
                                       "capacite (Gbps)": cap[j]} for j in m1["opened"]])
    if res.get("m2", {}).get("ok"):
        m2 = res["m2"]
        t["M2_liens"] = pd.DataFrame([{"lien": e, "de": m2["ends"][e][0], "vers": m2["ends"][e][1],
                                       "trafic (Gbps)": round(m2["traffic"][e], 2)} for e in m2["built"]])
    if res.get("m4", {}).get("ok"):
        m4 = res["m4"]
        length = data.links.set_index("link_id").length_km
        t["M4_secours"] = pd.DataFrame(
            [{"lien": e, "de": m4["ends"][e][0], "vers": m4["ends"][e][1],
              "longueur (km)": length[e], "cout (kDT)": round(m4["link_cost"][e])}
             for e in m4["added"]],
            columns=["lien", "de", "vers", "longueur (km)", "cout (kDT)"])
        m3c = {c["link"]: c for c in res.get("m3_cuts", [])}
        t["M4_coupures"] = pd.DataFrame([{
            "lien coupe": c["link"], "de": c["u"], "vers": c["v"],
            "sites isoles sans M4": ", ".join(c["isolated_before"]) or "aucun",
            "zones critiques sans service (sans M4)": ", ".join(c["critical_lost_before"]) or "aucune",
            "trafic acheminable sans M4 (%)": round(c["before"], 1),
            "trafic acheminable avec M4 (%)": round(c["after"], 1),
            "M3 faisable apres coupure": ("oui" if m3c[c["link"]]["ok"] else "non")
            if c["link"] in m3c else "",
            "revenu M3 apres coupure (DT)": round(m3c[c["link"]]["revenue"])
            if m3c.get(c["link"], {}).get("ok") else None,
        } for c in m4["cuts"]])
    if res.get("m5", {}).get("ok"):
        t["M5_energie"] = pd.DataFrame(res["m5"]["per_period"]).round(2)
    if res.get("m3", {}).get("ok"):
        t["M3_periodes"] = pd.DataFrame(res["m3"]["by_period"]).round(2)
    return t

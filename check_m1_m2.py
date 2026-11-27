"""Verifie M1 et M2 sans interface. Usage : python check_m1_m2.py"""
from core.data import load_folder
from core.m1_sites import solve_m1
from core.m2_fibre import solve_m2

data = load_folder()
zones = data.zones.set_index("zone_id")
sites = data.sites.set_index("site_id")
errors = []


def check(condition, message):
    print(("  OK    " if condition else "  ERREUR ") + message)
    if not condition:
        errors.append(message)


print("M1 - scenario de reference")
m1 = solve_m1(data)
check(m1["ok"], "M1 trouve une solution")
for key in ["opened", "assign", "load", "cost", "covered_pop", "coverage_pct", "uncovered", "size", "time"]:
    check(key in m1, f"la cle '{key}' existe")
print(f"  -> sites ouverts : {m1['opened']}")
print(f"  -> couverture {m1['coverage_pct']:.1f} %, cout {m1['cost']} kDT")
check(m1["cost"] <= data.params["budget_kdt"], "budget respecte")
check(all(j in m1["opened"] for j in m1["assign"].values()), "chaque zone est servie par un site ouvert")
check(all(i in m1["assign"] for i in zones.index[zones.critical == 1]), "zones critiques couvertes")
check(all(m1["load"][j] <= data.params["overbooking"] * sites.capacity_gbps[j] + 1e-6
          for j in m1["opened"]), "capacite des sites respectee")
check(len(m1["opened"]) == 10 and round(m1["coverage_pct"], 1) == 77.6,
      "resultat attendu : 10 sites, 77.6 %")

print("M1 - scenarios")
r = solve_m1(data, closed_sites=["S01"])
check(r["ok"] and "S01" not in r["opened"], "panne S01 : S01 n'est pas ouvert")
r = solve_m1(data, closed_sites=["S03"])
check(not r["ok"] and "message" in r, "panne S03 : infaisable avec un message")
r = solve_m1(data, budget_mult=0.8)
check(r["ok"] and r["cost"] <= 0.8 * data.params["budget_kdt"], "budget -20 % respecte")

print("M2 - scenario de reference")
m2 = solve_m2(data, m1)
check(m2["ok"], "M2 trouve une solution")
for key in ["built", "ends", "traffic", "cost", "km", "dist_km", "size", "time"]:
    check(key in m2, f"la cle '{key}' existe")
print(f"  -> {len(m2['built'])} liens, {m2['km']:.1f} km, cout {m2['cost']:.0f} kDT")
check(len(m2["ends"]) == len(data.links), "'ends' contient TOUS les liens")
check(all(t <= data.params["link_capacity_gbps"] + 1e-6 for t in m2["traffic"].values()),
      "capacite des liens respectee")
check(all(m2["dist_km"][j] is not None for j in m1["opened"]), "chaque site ouvert est relie au coeur")
check(round(m2["cost"]) == 4470 and round(m2["km"], 1) == 74.5, "resultat attendu : 4470 kDT, 74.5 km")

print("M2 - scenario")
r = solve_m2(data, m1, fibre_cost_mult=1.5)
check(r["ok"] and abs(r["cost"] - 1.5 * m2["cost"]) < 1, "fibre +50 % : cout x 1.5")

print("\nTOUT EST BON" if not errors else f"\n{len(errors)} ERREUR(S) : corrige avant de pousser")
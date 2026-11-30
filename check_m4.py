"""Verifie M4 (securisation contre les coupures) sans interface. Usage : python check_m4.py"""
from core.data import load_folder
from core.m1_sites import solve_m1
from core.m2_fibre import solve_m2
from core.m4_resilience import SIZE_LIMIT, reachable, required_traffic, solve_m4, verify
from core.pipeline import m3_under_cuts, network

data = load_folder()
zones = data.zones.set_index("zone_id")
U = data.params["link_capacity_gbps"]
errors = []


def check(condition, message):
    print(("  OK    " if condition else "  ERREUR ") + message)
    if not condition:
        errors.append(message)


m1 = solve_m1(data)
m2 = solve_m2(data, m1)

print("Reseau de M2 (avant M4)")
nodes = {n for e in m2["built"] for n in m2["ends"][e]}
check(len(m2["built"]) == len(nodes) - 1, f"c'est un arbre ({len(m2['built'])} liens, "
                                          f"{len(nodes)} noeuds)")
isolating = [w for w in m2["built"]
             if any(j not in reachable([e for e in m2["built"] if e != w], m2["ends"])
                    for j in m1["opened"])]
check(len(isolating) == len(m2["built"]), "chaque coupure isole au moins un site ouvert")

print("M4 - scenario de reference (protection : QoS minimale de M3)")
m4 = solve_m4(data, m1, m2)
check(m4["ok"], "M4 trouve une solution")
for key in ["added", "cost", "km", "required", "cuts", "worst_before", "worst_after",
            "verified", "optimal", "size", "time"]:
    check(key in m4, f"la cle '{key}' existe")
print(f"  -> liens de secours : {m4['added']}")
print(f"  -> {m4['km']:.1f} km, cout {m4['cost']:.0f} kDT, modele {m4['size'][0]} variables "
      f"et {m4['size'][1]} contraintes, {m4['time']:.2f} s")
check(m4["optimal"], "solution optimale prouvee")
check(not set(m4["added"]) & set(m2["built"]), "les liens de secours sont des liens nouveaux")
check(max(m4["size"]) <= SIZE_LIMIT, "modele compatible avec la licence limitee (2000)")
check(m4["verified"], "garantie verifiee par Edmonds-Karp (sans Gurobi)")
final = m2["built"] + m4["added"]
R = required_traffic(data, m1)
check(all(verify(final, m2["ends"], U, R, final).values()),
      "garantie aussi apres la coupure d'un lien de secours")
check(all(c["after"] >= 100 * sum(R.values()) / sum(m1["load"].values()) - 1e-6
          for c in m4["cuts"]), "apres chaque coupure, le trafic acheminable couvre le garanti")
check(not any(c["critical_lost_after"] for c in m4["cuts"]),
      "aucune zone critique ne perd le service apres une coupure")
check(len(m4["added"]) == 5 and round(m4["cost"]) == 2537,
      "resultat attendu : 5 liens de secours, 2537 kDT")

print("M4 -> M3 : M3 relance apres chaque coupure")
cuts = m3_under_cuts(data, m1, network(m2, m4), m2["built"])
check(all(c["ok"] for c in cuts), f"M3 reste faisable apres les {len(cuts)} coupures")
cuts0 = m3_under_cuts(data, m1, m2, m2["built"])
check(not any(c["ok"] for c in cuts0), "sans M4, M3 est infaisable apres chaque coupure")
print(f"  -> revenu minimal sur les coupures : {min(c['revenue'] for c in cuts):.0f} DT/jour")

print("M4 - niveaux de protection")
crit = solve_m4(data, m1, m2, rho=0.0)
full = solve_m4(data, m1, m2, rho=1.0)
print(f"  -> zones critiques seules {crit['cost']:.0f} kDT | QoS {m4['cost']:.0f} kDT | "
      f"totale {full['cost']:.0f} kDT")
check(crit["cost"] <= m4["cost"] <= full["cost"], "le cout croit avec le niveau de protection")
check(abs(full["worst_after"] - 100) < 1e-6, "protection totale : 100 % du trafic apres coupure")
again = solve_m4(data, m1, {**m2, "built": final})
check(again["ok"] and not again["added"], "un reseau deja securise n'a besoin d'aucun lien")

print("\nTOUT EST BON" if not errors else f"\n{len(errors)} ERREUR(S) : corrige avant de pousser")

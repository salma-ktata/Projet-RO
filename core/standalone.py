"""Entrees d'un module teste seul (pages « Modules » de l'interface).

Chaque module a besoin des sorties des modules precedents. Pour le tester seul, on part des
sorties de la chaine de reference et on remplace ce que l'utilisateur veut tester. Ces
fonctions construisent ces entrees dans le format exact attendu par les modules
(m1_sites, m2_fibre, m4_resilience, m3_bandwidth), qui ne sont pas modifies.
"""
from .data import Data
from .m2_fibre import dijkstra
from .m4_resilience import CORE, reachable


def with_params(data, **changes):
    """Copie des donnees avec des parametres modifies (params.json)."""
    return Data(data.tables, {**data.params, **changes})


def with_tables(data, **tables):
    """Copie des donnees avec des tables remplacees (ex. services, periods)."""
    return Data({**data.tables, **tables}, data.params)


def m1_from_loads(data, loads, base_m1):
    """Entree « M1 » construite a la main : sites ouverts et leur charge (Gbps).

    Le rattachement des zones vient de base_m1 (M1 de reference), limite aux sites gardes :
    il sert a la carte, aux zones critiques de M4 et aux zones de chaque site dans M3.
    Cout et couverture sont recalcules pour ces sites et ces zones (memes cles que solve_m1).
    """
    opened = list(loads)
    zones = data.zones.set_index("zone_id")
    cost = data.sites.set_index("site_id").cost_kdt
    assign = {i: j for i, j in base_m1["assign"].items() if j in loads}
    covered = sum(zones.population_k[i] for i in assign)
    return {"ok": True, "opened": opened,
            "load": {j: float(loads[j]) for j in opened},
            "assign": assign,
            "cost": sum(cost[j] for j in opened),
            "covered_pop": covered,
            "coverage_pct": 100 * covered / zones.population_k.sum(),
            "uncovered": [i for i in zones.index if i not in assign]}


def network_from_links(data, built, fibre_cost_mult=1.0):
    """Entree « M2 » construite a la main : liste des liens construits.

    Renvoie les cles de M2 utiles a M4 et M3 (ends, built), son cout et sa longueur, et les
    distances coeur -> site (Dijkstra). Le trafic n'est pas calcule ici (NaN, affiche « – »).
    """
    links = data.links.set_index("link_id")
    ends = {e: (links.u[e], links.v[e]) for e in links.index}
    built = [e for e in built if e in ends]
    km = sum(links.length_km[e] for e in built)
    dist = dijkstra([(ends[e][0], ends[e][1], links.length_km[e]) for e in built], CORE)
    return {"ok": True, "ends": ends, "built": built, "km": km,
            "cost": km * data.params["fibre_cost_kdt_per_km"] * fibre_cost_mult,
            "dist_km": {n: d for n, d in dist.items() if n != CORE},
            "traffic": {e: float("nan") for e in built}}


def unreachable_sites(network, sites):
    """Sites qui ne sont pas relies au coeur par les liens du reseau."""
    linked = reachable(network["built"], network["ends"])
    return [j for j in sites if j not in linked]


def check_loads(data, loads):
    """Verifie un tableau site -> charge saisi a la main. Renvoie une liste de problemes."""
    problems = []
    known = set(data.sites.site_id)
    unknown = [j for j in loads if j not in known]
    if unknown:
        problems.append(f"site inconnu : {', '.join(map(str, unknown))}")
    negative = [j for j, x in loads.items() if not x >= 0]
    if negative:
        problems.append(f"charge négative ou vide pour : {', '.join(map(str, negative))}")
    if not loads:
        problems.append("aucun site ouvert")
    return problems

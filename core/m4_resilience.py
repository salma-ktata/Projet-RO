"""MODULE 4 (PLM) - Securisation du reseau fibre contre les coupures.

Le reseau de M2 est construit au moindre cout : c'est un arbre, donc chaque lien est
un point unique de defaillance (une seule coupure isole des sites).
Quels liens fibre de secours ajouter, au moindre cout, pour qu'apres la coupure de
N'IMPORTE QUEL lien le reseau achemine encore le trafic garanti de chaque site ?
+ PL (trafic acheminable apres chaque coupure) et Edmonds-Karp (verification).

Trafic garanti R_j (Gbps) d'un site ouvert j, calcule sur les zones que M1 lui rattache :
  - zone critique (hopital, aeroport...) : 100 % de sa demande ;
  - autre zone : la part minimale de chaque service (min_ratio, celle de M3),
    ou une part rho identique pour tous les services (etude de sensibilite).
Avec la regle par defaut (min_ratio), M3 reste realisable apres toute coupure.

Modele (un flot de secours par scenario de coupure w ; flot signe : f > 0 de u vers v)
  min  sum_{e candidat} c_e z_e
  (1)  conservation : ce qui entre - ce qui sort d'un noeud = R_n      (chaque w, n != CORE)
  (2)  |f^w_e| <= U          lien construit par M2, e != w           (bornes des variables)
  (3)  |f^w_e| <= U z_e      lien de secours candidat                 (2 contraintes)
  (4)  le lien coupe w ne transporte rien                              (variable absente)
  (5)  au moins 2 liens arrivent a chaque site avec R_j > 0            (inegalite valide)

Scenarios = coupure de chaque lien de M2 qui ne garantit plus R. La coupure d'un lien de
secours laisse le reseau M2 intact, qui achemine deja 100 % du trafic : inutile de la
modeliser. Flot signe : un flot optimal n'emprunte jamais un lien dans les deux sens, donc
|f_e| <= U equivaut a f_uv + f_vu <= U (M2, M3) avec deux fois moins de variables.
"""
from collections import deque

import gurobipy as gp
from gurobipy import GRB

CORE = "CORE"
TOL = 1e-6
SIZE_LIMIT = 2000   # licence limitee fournie avec gurobipy : 2000 variables et 2000 contraintes


def required_traffic(data, m1, rho=None, demand_mult=1.0):
    """Trafic garanti R_j (Gbps) de chaque site ouvert apres une coupure.

    rho = None : part minimale de chaque service (min_ratio de M3) ;
    rho = nombre entre 0 et 1 : meme part pour tous les services.
    Les zones critiques sont toujours garanties a 100 %.
    """
    zones = data.zones.set_index("zone_id")
    services = data.services.set_index("service")
    share = {s: (services.min_ratio[s] if rho is None else rho) for s in services.index}
    req = {j: 0.0 for j in m1["opened"]}
    for i, j in m1["assign"].items():
        for s in services.index:
            r = 1.0 if zones.critical[i] == 1 else share[s]
            req[j] += r * zones.loc[i, "dem_" + s] / 1000 * demand_mult
    return req


def _incidence(nodes, links, ends):
    """inc[n] = [(lien, signe)] : +1 si le lien arrive en n (sens u -> v), -1 s'il en part."""
    inc = {n: [] for n in nodes}
    for e in links:
        u, v = ends[e]
        inc[u].append((e, -1))
        inc[v].append((e, +1))
    return inc


def reachable(links, ends, source=CORE):
    """Noeuds relies a source par les liens donnes (parcours en largeur)."""
    neighbours = {}
    for e in links:
        u, v = ends[e]
        neighbours.setdefault(u, []).append(v)
        neighbours.setdefault(v, []).append(u)
    seen, todo = {source}, [source]
    while todo:
        for v in neighbours.get(todo.pop(), []):
            if v not in seen:
                seen.add(v)
                todo.append(v)
    return seen


def max_flow(nodes, links, ends, U, cap):
    """PL : trafic maximal que le coeur peut envoyer a chaque site j (au plus cap[j])
    sur les liens donnes, de capacite U. Renvoie ({site: Gbps recus}, temps de calcul)."""
    inc = _incidence(nodes, links, ends)
    m = gp.Model("M4_flot")
    m.Params.OutputFlag = 0
    f = m.addVars(links, lb=-U, ub=U, name="f")
    s = m.addVars(list(cap), lb=0, ub=[cap[j] for j in cap], name="s")
    m.setObjective(s.sum(), GRB.MAXIMIZE)
    for n in nodes:
        if n != CORE:
            m.addConstr(gp.quicksum(sign * f[e] for e, sign in inc[n])
                        == (s[n] if n in cap else 0), f"flot_{n}")
    m.optimize()
    return {j: s[j].X for j in cap}, m.Runtime


def edmonds_karp(arcs, source, sink):
    """Flot maximal de source a sink (algorithme d'Edmonds-Karp, chapitre graphes).
    arcs : {(u, v): capacite}. Un lien non oriente = deux arcs opposes de meme capacite."""
    residual, neighbours = {}, {}
    for (u, v), c in arcs.items():
        residual[u, v] = residual.get((u, v), 0.0) + c
        residual.setdefault((v, u), 0.0)
        neighbours.setdefault(u, set()).add(v)
        neighbours.setdefault(v, set()).add(u)
    total = 0.0
    while True:
        # plus court chemin augmentant (en nombre d'arcs) : parcours en largeur
        parent, todo = {source: None}, deque([source])
        while todo and sink not in parent:
            u = todo.popleft()
            for v in neighbours.get(u, ()):
                if v not in parent and residual[u, v] > TOL:
                    parent[v] = u
                    todo.append(v)
        if sink not in parent:
            return total
        path, v = [], sink
        while parent[v] is not None:
            path.append((parent[v], v))
            v = parent[v]
        push = min(residual[a] for a in path)
        for u, v in path:
            residual[u, v] -= push
            residual[v, u] += push
        total += push


def verify(links, ends, U, R, cuts):
    """Verification independante (sans Gurobi) : apres chaque coupure, le coeur peut-il
    envoyer R_j a chaque site en meme temps ? Puits fictif relie a chaque site (capacite R_j)."""
    need = sum(R.values())
    result = {}
    for w in cuts:
        arcs = {}
        for e in links:
            if e != w:
                u, v = ends[e]
                arcs[u, v] = arcs.get((u, v), 0.0) + U
                arcs[v, u] = arcs.get((v, u), 0.0) + U
        for j, r in R.items():
            arcs[j, "_PUITS"] = r
        result[w] = edmonds_karp(arcs, CORE, "_PUITS") >= need - 1e-5
    return result


def _cut_rows(data, m1, ends, nodes, U, E0, final):
    """Pour chaque lien de M2 coupe : trafic acheminable (PL, % de la demande de pointe),
    sites isoles et zones critiques privees de service, sur le reseau M2 puis le reseau final."""
    zones = data.zones.set_index("zone_id")
    J = list(m1["opened"])
    D = {j: m1["load"][j] for j in J}
    total = sum(D.values())
    critical_of = {j: [i for i, jj in m1["assign"].items()
                       if jj == j and zones.critical[i] == 1] for j in J}
    rows, lp_time = [], 0.0
    for w in E0:
        row = {"link": w, "u": ends[w][0], "v": ends[w][1]}
        for when, net in (("before", E0), ("after", final)):
            alive = [e for e in net if e != w]
            got, t = max_flow(nodes, alive, ends, U, D)
            lp_time += t
            linked = reachable(alive, ends)
            isolated = [j for j in J if j not in linked]
            row[when] = 100 * sum(got.values()) / total
            row["isolated_" + when] = isolated
            row["critical_lost_" + when] = [i for j in isolated for i in critical_of[j]]
        rows.append(row)
    return rows, lp_time


def cut_analysis(data, m1, m2):
    """Sans securisation (M4 desactive) : diagnostic des coupures du reseau M2 seul."""
    nodes = [CORE] + list(data.sites.site_id)
    U = data.params["link_capacity_gbps"]
    rows, t = _cut_rows(data, m1, m2["ends"], nodes, U, m2["built"], m2["built"])
    worst = min((c["before"] for c in rows), default=100.0)
    return {"ok": True, "skipped": True, "added": [], "ends": m2["ends"], "link_cost": {},
            "cost": 0.0, "km": 0.0,
            "required": {}, "rho": None, "scenarios": [], "cuts": rows,
            "worst_before": worst, "worst_after": worst, "verified": None,
            "optimal": True, "gap": 0.0, "size": (0, 0), "time": t}


def solve_m4(data, m1, m2, rho=None, fibre_cost_mult=1.0, demand_mult=1.0, time_limit=60):
    links = data.links.set_index("link_id")
    E = list(links.index)
    ends = m2["ends"]
    nodes = [CORE] + list(data.sites.site_id)
    U = data.params["link_capacity_gbps"]
    cost = {e: links.length_km[e] * data.params["fibre_cost_kdt_per_km"] * fibre_cost_mult
            for e in E}
    E0 = list(m2["built"])                       # reseau construit par M2
    E0_set = set(E0)
    cand = [e for e in E if e not in E0_set]     # liens de secours possibles
    J = list(m1["opened"])
    R = required_traffic(data, m1, rho, demand_mult)
    lp_time = 0.0

    # --- scenarios : coupures du reseau M2 apres lesquelles R n'est plus garanti (PL)
    need = []
    for w in E0:
        got, t = max_flow(nodes, [e for e in E0 if e != w], ends, U, R)
        lp_time += t
        if sum(got.values()) < sum(R.values()) - TOL:
            need.append(w)

    # --- faisabilite : meme en construisant tous les liens candidats ?
    for w in need:
        got, t = max_flow(nodes, [e for e in E if e != w], ends, U, R)
        lp_time += t
        short = [j for j in J if got[j] < R[j] - TOL]
        if short:
            verb = "ne peut pas recevoir son" if len(short) == 1 else "ne peuvent pas recevoir leur"
            return {"ok": False, "message":
                    f"M4 infaisable : après la coupure de {w} ({ends[w][0]}–{ends[w][1]}), "
                    f"même en construisant tous les liens candidats, {', '.join(short)} {verb} "
                    f"trafic garanti (capacité d'un lien : {U:g} Gbps)."}

    # --- PLM : liens de secours au moindre cout
    m = gp.Model("M4")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = time_limit
    inc = _incidence(nodes, E, ends)
    # 1 si le lien de secours e est construit
    z = m.addVars(cand, vtype=GRB.BINARY, name="z")
    # flot (Gbps) sur le lien e quand le lien w est coupe ; (2) bornes ; (4) pas de variable e = w
    f = m.addVars([(w, e) for w in need for e in E if e != w], lb=-U, ub=U, name="f")

    # objectif : cout des liens de secours
    m.setObjective(gp.quicksum(cost[e] * z[e] for e in cand), GRB.MINIMIZE)
    for w in need:
        # (1) conservation du flot : le coeur fournit le trafic garanti de chaque site
        for n in nodes[1:]:
            m.addConstr(gp.quicksum(sign * f[w, e] for e, sign in inc[n] if e != w)
                        == R.get(n, 0.0), f"flot_{w}_{n}")
        # (3) un lien de secours ne transporte du trafic que s'il est construit
        for e in cand:
            m.addConstr(f[w, e] <= U * z[e], f"secours_{w}_{e}")
            m.addConstr(-f[w, e] <= U * z[e], f"secours_inv_{w}_{e}")
    # (5) un site a proteger doit avoir au moins 2 liens (sinon la coupure du seul lien l'isole)
    for j in J:
        degree = sum(1 for e, _ in inc[j] if e in E0_set)
        if R[j] > TOL and degree < 2:
            m.addConstr(gp.quicksum(z[e] for e, _ in inc[j] if e not in E0_set) >= 2 - degree,
                        f"degre_{j}")

    m.update()
    size = (m.NumVars, m.NumConstrs)
    try:
        m.optimize()
    except gp.GurobiError as err:
        if err.errno == GRB.Error.SIZE_LIMIT_EXCEEDED:
            return {"ok": False, "message":
                    f"M4 dépasse la licence limitée de Gurobi ({size[0]} variables, {size[1]} "
                    f"contraintes ; limite {SIZE_LIMIT}). Choisissez une protection moins "
                    "exigeante, un scénario avec moins de liens fibre, ou une licence "
                    "académique (gratuite)."}
        raise
    if m.Status == GRB.INFEASIBLE:
        return {"ok": False, "message": "M4 infaisable : aucun ensemble de liens de secours ne "
                                        "garantit le trafic après chaque coupure."}
    if m.SolCount == 0:
        return {"ok": False, "message": f"M4 sans solution (statut Gurobi {m.Status}, "
                                        f"limite de temps {time_limit} s)."}

    added = [e for e in cand if z[e].X > 0.5]
    final = E0 + added
    rows, t = _cut_rows(data, m1, ends, nodes, U, E0, final)
    checked = verify(final, ends, U, R, E0)
    return {
        "ok": True, "skipped": False, "added": added, "ends": ends,
        "link_cost": {e: cost[e] for e in added},
        "cost": sum(cost[e] for e in added),
        "km": sum(links.length_km[e] for e in added),
        "required": R, "rho": rho, "scenarios": need, "cuts": rows,
        "worst_before": min((c["before"] for c in rows), default=100.0),
        "worst_after": min((c["after"] for c in rows), default=100.0),
        "verified": all(checked.values()),
        "optimal": m.Status == GRB.OPTIMAL, "gap": m.MIPGap,
        "size": size, "time": m.Runtime + lp_time + t,
    }


def protection_curve(data, m1, m2, rhos=None, fibre_cost_mult=1.0, demand_mult=1.0):
    """Cout de securisation pour plusieurs niveaux de protection (zones critiques toujours
    a 100 %). Abscisse : part du trafic non critique garantie apres une coupure (%).
    La premiere ligne est la regle par defaut (part minimale de M3, service par service)."""
    rhos = [round(0.05 * k, 2) for k in range(21)] if rhos is None else rhos
    zones = data.zones.set_index("zone_id")
    services = data.services.set_index("service")
    normal = [i for i in m1["assign"] if zones.critical[i] != 1]
    dem = {s: sum(zones.loc[i, "dem_" + s] for i in normal) for s in services.index}
    qos_share = (sum(services.min_ratio[s] * dem[s] for s in dem) / sum(dem.values())
                 if sum(dem.values()) else 0.0)
    rows = []
    for rho in [None] + list(rhos):
        r = solve_m4(data, m1, m2, rho, fibre_cost_mult, demand_mult)
        rows.append({"rule": "qos" if rho is None else "uniform",
                     "share": 100 * (qos_share if rho is None else rho),
                     "ok": r["ok"], "cost": r.get("cost"),
                     "links": len(r["added"]) if r["ok"] else None,
                     "message": None if r["ok"] else r["message"]})
    return rows

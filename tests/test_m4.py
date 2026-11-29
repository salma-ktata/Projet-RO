"""Tests du module M4 (securisation contre les coupures) : python -m pytest -q"""
import pytest

from core.data import load_folder
from core.m1_sites import solve_m1
from core.m2_fibre import solve_m2
from core.m4_resilience import (SIZE_LIMIT, edmonds_karp, reachable, required_traffic,
                                solve_m4, verify)
from core.pipeline import Scenario, run


@pytest.fixture(scope="module")
def ref():
    data = load_folder()
    m1 = solve_m1(data)
    m2 = solve_m2(data, m1)
    return data, m1, m2, solve_m4(data, m1, m2)


def test_edmonds_karp():
    # deux chemins disjoints A->D : capacite 3 + 2 = 5
    arcs = {("A", "B"): 3, ("B", "D"): 4, ("A", "C"): 2, ("C", "D"): 5}
    assert edmonds_karp(arcs, "A", "D") == 5


def test_m2_reference_is_a_tree(ref):
    """Motivation de M4 : chaque coupure du reseau de M2 isole au moins un site ouvert."""
    _, m1, m2, _ = ref
    nodes = {n for e in m2["built"] for n in m2["ends"][e]}
    assert len(m2["built"]) == len(nodes) - 1
    for w in m2["built"]:
        linked = reachable([e for e in m2["built"] if e != w], m2["ends"])
        assert any(j not in linked for j in m1["opened"]), w


def test_m2_traffic_is_net_flow(ref):
    """Le trafic affiche par M2 est le flot net : dans un arbre, la demande en aval du lien."""
    _, m1, m2, _ = ref
    for w in m2["built"]:
        linked = reachable([e for e in m2["built"] if e != w], m2["ends"])
        downstream = sum(m1["load"][j] for j in m1["opened"] if j not in linked)
        assert m2["traffic"][w] == pytest.approx(downstream, abs=1e-6), w


def test_m4_reference(ref):
    data, m1, m2, m4 = ref
    assert m4["ok"] and m4["optimal"]
    assert m4["added"] and not set(m4["added"]) & set(m2["built"])   # liens nouveaux
    assert set(m4["added"]) <= set(data.links.link_id)
    assert m4["cost"] == pytest.approx(sum(m4["link_cost"].values()))
    assert max(m4["size"]) <= SIZE_LIMIT                              # licence limitee
    assert m4["verified"]


def test_guarantee_checked_without_gurobi(ref):
    """Apres chaque coupure, chaque site recoit au moins R_j (Edmonds-Karp, sans le PLM)."""
    data, m1, m2, m4 = ref
    final = m2["built"] + m4["added"]
    R = required_traffic(data, m1)
    U = data.params["link_capacity_gbps"]
    assert all(verify(final, m2["ends"], U, R, final).values())   # y compris les liens de secours
    assert not any(verify(m2["built"], m2["ends"], U, R, m2["built"]).values())   # sans M4


def test_critical_zones_keep_service(ref):
    _, _, _, m4 = ref
    assert any(c["critical_lost_before"] for c in m4["cuts"])
    assert not any(c["critical_lost_after"] for c in m4["cuts"])
    assert not any(c["isolated_after"] for c in m4["cuts"])


def test_securing_a_secured_network_adds_nothing(ref):
    data, m1, m2, m4 = ref
    secured = {**m2, "built": m2["built"] + m4["added"]}
    again = solve_m4(data, m1, secured)
    assert again["ok"] and again["added"] == [] and again["scenarios"] == []


def test_cost_grows_with_protection(ref):
    data, m1, m2, m4 = ref
    critical = solve_m4(data, m1, m2, rho=0.0)
    full = solve_m4(data, m1, m2, rho=1.0)
    assert critical["cost"] <= m4["cost"] <= full["cost"]
    assert full["worst_after"] == pytest.approx(100)


def test_m3_survives_every_cut():
    data = load_folder()
    res = run(data)
    assert res["error"] is None
    assert all(c["ok"] for c in res["m3_cuts"])
    # M3 nominal inchange : la fibre ne limite pas le debit dans le scenario de reference
    none = run(data, Scenario("sans", protection="none"))
    assert not any(c["ok"] for c in none["m3_cuts"])
    assert res["m3"]["revenue"] == pytest.approx(none["m3"]["revenue"])


def test_infeasible_protection_has_a_message():
    res = run(load_folder(), Scenario("extreme", demand_mult=1.6, budget_mult=1.5,
                                      protection="full"))
    assert res["error"] and res["error"].startswith("M4 infaisable")
    assert "m3" not in res

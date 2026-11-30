"""Tests des entrees construites a la main (pages « Modules ») : python -m pytest -q"""
import math

import pytest

from core.data import load_folder
from core.m2_fibre import solve_m2
from core.m3_bandwidth import solve_m3
from core.m4_resilience import solve_m4
from core.pipeline import result_tables, run
from core.standalone import (check_loads, m1_from_loads, network_from_links, unreachable_sites,
                             with_params, with_tables)


@pytest.fixture(scope="module")
def ref():
    data = load_folder()
    return data, run(data)


def test_reference_loads_give_the_same_network(ref):
    """M2 seul, avec les sites et charges de M1 : meme reseau que dans la chaine."""
    data, res = ref
    m1 = m1_from_loads(data, res["m1"]["load"], res["m1"])
    m2 = solve_m2(data, m1)
    assert m2["built"] == res["m2"]["built"]
    assert m2["cost"] == pytest.approx(res["m2"]["cost"])


def test_hand_built_m1_has_the_keys_of_m1(ref):
    """Les memes sites et charges que M1 : memes cout, couverture et zones non couvertes."""
    data, res = ref
    m1 = m1_from_loads(data, res["m1"]["load"], res["m1"])
    for key in ("opened", "assign", "uncovered"):
        assert m1[key] == res["m1"][key], key
    assert m1["cost"] == pytest.approx(res["m1"]["cost"])
    assert m1["coverage_pct"] == pytest.approx(res["m1"]["coverage_pct"])


def test_chained_pages_give_complete_tables(ref):
    """Page M2 -> page M4 : les tableaux de resultats se construisent (pas de cle manquante)."""
    data, res = ref
    loads = {j: x for j, x in res["m1"]["load"].items() if j != "S14"}   # un site retire
    m1 = m1_from_loads(data, loads, res["m1"])
    m2 = solve_m2(data, m1)
    net = network_from_links(data, m2["built"])
    m4 = solve_m4(data, m1, net)
    tables = result_tables(data, {"name": "x", "error": None, "m1": m1, "m2": net, "m4": m4})
    assert {"KPI", "M1_zones", "M2_liens", "M4_secours", "M4_coupures"} <= set(tables)
    assert "S14" not in set(tables["M1_zones"].site)


def test_network_from_links_matches_m2(ref):
    data, res = ref
    net = network_from_links(data, res["m2"]["built"])
    assert net["km"] == pytest.approx(res["m2"]["km"])
    assert net["cost"] == pytest.approx(res["m2"]["cost"])
    for j in res["m1"]["opened"]:
        assert net["dist_km"][j] == pytest.approx(res["m2"]["dist_km"][j])
    assert all(math.isnan(t) for t in net["traffic"].values())   # pas calcule ici


def test_m4_alone_matches_the_chain(ref):
    data, res = ref
    m4 = solve_m4(data, res["m1"], network_from_links(data, res["m2"]["built"]))
    assert m4["added"] == res["m4"]["added"]


def test_m3_alone_on_the_secured_network(ref):
    data, res = ref
    net = network_from_links(data, res["m2"]["built"] + res["m4"]["added"])
    m3 = solve_m3(data, res["m1"], net)
    assert m3["revenue"] == pytest.approx(res["m3"]["revenue"])


def test_cut_on_the_m2_tree_isolates_a_site(ref):
    data, res = ref
    net = network_from_links(data, [e for e in res["m2"]["built"] if e != "L01"])
    assert unreachable_sites(net, res["m1"]["opened"]) == ["S01"]
    assert not solve_m3(data, res["m1"], net)["ok"]


def test_check_loads():
    data = load_folder()
    assert check_loads(data, {"S01": 2.0}) == []
    assert check_loads(data, {}) == ["aucun site ouvert"]
    assert "site inconnu : S99" in check_loads(data, {"S99": 1.0})
    assert any("négative" in p for p in check_loads(data, {"S01": -1.0}))
    assert any("négative" in p for p in check_loads(data, {"S01": float("nan")}))


def test_copies_leave_the_session_data_unchanged():
    data = load_folder()
    budget = data.params["budget_kdt"]
    changed = with_params(data, budget_kdt=1)
    assert changed.params["budget_kdt"] == 1 and data.params["budget_kdt"] == budget
    services = data.services.assign(revenue_per_gbps=0)
    assert with_tables(data, services=services).services.revenue_per_gbps.sum() == 0
    assert data.services.revenue_per_gbps.sum() > 0

"""Tests du module M7 (extension de capacite, PLM) : python -m pytest -q tests/test_m7.py"""
from core.data import load_folder
from core.m3_bandwidth import solve_m3
from core.m7_extension import expanded_data, solve_m7
from core.pipeline import Scenario, network, run


def test_m7_respects_the_yearly_budget():
    data = load_folder()
    res = run(data)
    m7 = solve_m7(data, res["m1"])
    assert m7["ok"]
    assert all(r["cout (kDT)"] <= m7["params"]["budget_kdt_per_year"] + 1e-6 for r in m7["plan"])
    assert sum(r["trafic perdu (Gbps)"] for r in m7["plan"]) <= sum(m7["lost_without"].values())


def test_m7_new_capacities_help_m3():
    """Lien M7 -> M3 : avec les capacites etendues, M3 sert plus de trafic la derniere annee."""
    data = load_folder()
    res = run(data)
    m7 = solve_m7(data, res["m1"])
    net = network(res["m2"], res["m4"])
    before = solve_m3(data, res["m1"], net, m7["demand_growth"])
    after = solve_m3(expanded_data(data, m7), res["m1"], net, m7["demand_growth"])
    assert before["ok"] and after["ok"]
    assert after["revenue"] >= before["revenue"]
    assert after["served_pct"] >= before["served_pct"]


def test_m7_zero_budget_means_no_extension():
    """Sans budget, aucune intervention : tout le trafic en trop est perdu."""
    data = load_folder()
    res = run(data)
    m7 = solve_m7(data, res["m1"], budget_kdt_per_year=0)
    assert m7["ok"]
    assert all(r["sites etendus"] == [] for r in m7["plan"])
    assert all(abs(v) < 1e-6 for v in m7["added"].values())
    lost = sum(r["trafic perdu (Gbps)"] for r in m7["plan"])
    assert abs(lost - sum(m7["lost_without"].values())) < 0.05


def test_m7_does_not_change_the_chain():
    """M7 est un module complementaire : la chaine de reference garde ses resultats."""
    res = run(load_folder())
    assert res["error"] is None and res["m7"]["ok"]
    assert round(res["m1"]["coverage_pct"], 1) == 77.6 and round(res["m3"]["revenue"]) == 36420


def test_m7_reacts_to_the_demand_scenario():
    """Plus de demande dans le scenario : plus d'extension a financer."""
    data = load_folder()
    base = run(data)["m7"]["cost"]
    high = run(data, Scenario("Demande +30%", demand_mult=1.3))["m7"]["cost"]
    assert high > base

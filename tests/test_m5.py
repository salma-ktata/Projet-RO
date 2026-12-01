
"""Tests du module M5 (optimisation energetique)."""

from core.data import load_folder
from core.pipeline import run
from core.m5_energie import solve_m5


def test_m5_minimizes_energy_cost_with_batteries():
    """Le cout avec batteries doit etre inferieur au cout sans batteries."""
    data = load_folder()
    res = run(data)

    m5 = solve_m5(data, res["m1"])

    assert m5["ok"]
    assert m5["cost"] >= 0
    assert m5["cost_without_battery"] >= 0
    assert m5["cost"] <= m5["cost_without_battery"] + 1e-6
    assert m5["saving_pct"] >= 0


def test_m5_returns_results_for_all_periods():
    """Le modele doit fournir les resultats de chaque periode."""
    data = load_folder()
    res = run(data)

    m5 = solve_m5(data, res["m1"])

    assert m5["ok"]
    assert len(m5["per_period"]) == len(data.periods)

    for period in m5["per_period"]:
        assert period["energy_kwh"] >= 0
        assert period["buy_kwh"] >= 0
        assert period["charge_kwh"] >= 0
        assert period["discharge_kwh"] >= 0


def test_m5_rejects_negative_demand_multiplier():
    """Un multiplicateur de demande negatif doit etre refuse."""
    data = load_folder()
    res = run(data)

    m5 = solve_m5(data, res["m1"], demand_mult=-1)

    assert not m5["ok"]
    assert "invalides" in m5["message"]


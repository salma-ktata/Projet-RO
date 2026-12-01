"""Tests du module M6 (maintenance, PLNE) : python -m pytest -q tests/test_m6.py"""
from core.data import load_folder
from core.m6_maintenance import solve_m6
from core.pipeline import run


def test_m6_respects_the_workday_and_visits_priorities():
    data = load_folder()
    res = run(data)
    m6 = solve_m6(data, res["m1"], res["m3"])
    assert m6["ok"]
    assert m6["tour"][0] == m6["tour"][-1] == "CORE"
    assert m6["hours"] <= m6["params"]["workday_h"] + 1e-6
    assert all(j in m6["visited"] for j, w in m6["priority"].items() if w == 3)


def test_m6_long_day_visits_every_site():
    data = load_folder()
    res = run(data)
    m6 = solve_m6(data, res["m1"], res["m3"], workday_h=16)
    assert sorted(m6["visited"]) == sorted(res["m1"]["opened"])


def test_m6_too_short_day_gives_a_message():
    data = load_folder()
    res = run(data)
    r = solve_m6(data, res["m1"], res["m3"], workday_h=0.2)
    assert not r["ok"] and "M6" in r["message"]
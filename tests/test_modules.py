"""Tests : python -m pytest -q"""

from core.pipeline import Scenario, run
from core.m2_fibre import dijkstra
from core.data import load_folder
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_dijkstra():
    dist = dijkstra(
        [("A", "B", 4), ("A", "C", 1), ("C", "B", 2)],
        "A"
    )
    assert dist["B"] == 3


def test_reference():
    data = load_folder()
    res = run(data)

    assert res["error"] is None
    assert res["m1"]["cost"] <= data.params["budget_kdt"]  # budget respecte

    critical = data.zones[data.zones.critical == 1].zone_id
    assert all(z in res["m1"]["assign"]
               for z in critical)  # zones critiques couvertes

    assert all(
        t <= data.params["link_capacity_gbps"] + 1e-6
        for t in res["m2"]["traffic"].values()
    )  # capacite des liens

    assert 0 < res["m3"]["served_pct"] <= 100


def test_site_failure():
    res = run(load_folder(), Scenario("panne", closed_sites=["S01"]))
    assert "S01" not in res["m1"]["opened"]

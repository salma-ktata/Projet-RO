"""Scenarios : reglages des modules complementaires (M5, M6, M7) dans un scenario."""
import pytest

from core.data import load_folder
from core.pipeline import PRESETS, Scenario, kpis, run


@pytest.fixture(scope="module")
def data():
    return load_folder()


@pytest.fixture(scope="module")
def ref(data):
    return run(data, Scenario("Reference"))


def test_preset_names_are_unique():
    names = [s.name for s in PRESETS]
    assert len(names) == len(set(names))


def test_options_change_only_their_module(data, ref):
    res = run(data, Scenario("Batteries", options={"m5": {"battery_kwh": 80.0,
                                                          "battery_kw": 20.0}}))
    assert res["m5"]["cost"] < ref["m5"]["cost"]
    assert res["m3"]["revenue"] == pytest.approx(ref["m3"]["revenue"])
    assert res["m7"]["cost"] == pytest.approx(ref["m7"]["cost"])


def test_shorter_workday_and_faster_growth(data, ref):
    res = run(data, Scenario("Options", options={"m6": {"workday_h": 6.0},
                                                 "m7": {"growth_pct": 25.0}}))
    assert len(res["m6"]["visited"]) < len(ref["m6"]["visited"])
    assert res["m7"]["cost"] > ref["m7"]["cost"]
    assert kpis(res)["Statut"] == "OK"


def test_options_equal_to_params_give_the_reference(data, ref):
    same = {"m5": data.params["energy"], "m6": data.params["maintenance"],
            "m7": data.params["expansion"]}
    res = run(data, Scenario("Identique", options=same))
    assert kpis(res) | {"Scenario": "Reference"} == kpis(ref)

"""Tests de la verification et de la sauvegarde des donnees : python -m pytest -q"""
import json
import os
import shutil

import pytest

from core.data import DATA_DIR, Data, DataError, TABLES, check, load_folder, save_folder


def copy_tables():
    data = load_folder()
    return {name: df.copy() for name, df in data.tables.items()}, dict(data.params)


def test_reference_is_valid():
    tables, params = copy_tables()
    check(tables)            # appel historique, sans parametres
    check(tables, params)


def test_missing_column_still_reported():
    tables, _ = copy_tables()
    tables["sites"] = tables["sites"].drop(columns="radius_km")
    with pytest.raises(ValueError, match="colonnes manquantes"):
        check(tables)


def test_unknown_link_endpoint():
    tables, _ = copy_tables()
    tables["fibre_links"].loc[0, "v"] = "S99"
    with pytest.raises(DataError, match=r"fibre_links.*L01 \(v = S99\)"):
        check(tables)


def test_duplicate_site_id():
    tables, _ = copy_tables()
    tables["sites"].loc[1, "site_id"] = "S01"
    with pytest.raises(DataError, match=r"'site_id' en double : S01"):
        check(tables)


def test_negative_capacity():
    tables, _ = copy_tables()
    tables["sites"].loc[2, "capacity_gbps"] = -1
    with pytest.raises(DataError, match=r"'capacity_gbps' doit être strictement positif.*S03"):
        check(tables)


def test_bad_values_are_all_reported():
    tables, _ = copy_tables()
    tables["zones"].loc[0, "critical"] = 2
    tables["services"].loc[0, "min_ratio"] = 1.5
    tables["zones"].loc[1, "zone_id"] = ""
    with pytest.raises(DataError) as err:
        check(tables)
    text = str(err.value)
    assert "'critical' doit valoir 0 ou 1 (zone_id : Z01)" in text
    assert "'min_ratio' doit être compris entre 0 et 1 (service : voice)" in text
    assert "'zone_id' vide aux lignes 2" in text
    assert len(err.value.problems) == 3


def test_bad_params():
    tables, params = copy_tables()
    params["budget_kdt"] = 0
    params["overbooking"] = "abc"
    with pytest.raises(DataError) as err:
        check(tables, params)
    assert len(err.value.problems) == 2
    assert "budget_kdt" in str(err.value)


def test_save_folder_with_backup(tmp_path):
    folder = tmp_path / "data"
    shutil.copytree(DATA_DIR, folder, ignore=shutil.ignore_patterns("backup"))
    tables, params = copy_tables()
    tables["sites"].loc[0, "cost_kdt"] = 999
    params["budget_kdt"] = 5000

    backup = save_folder(Data(tables, params), folder)

    # les anciens fichiers sont dans la sauvegarde
    for name in list(TABLES) + ["params"]:
        ext = ".json" if name == "params" else ".csv"
        assert os.path.exists(os.path.join(backup, name + ext))
    with open(os.path.join(backup, "params.json"), encoding="utf-8") as f:
        assert json.load(f)["budget_kdt"] == load_folder().params["budget_kdt"]
    # les nouveaux fichiers se relisent avec les modifications
    saved = load_folder(folder)
    assert saved.sites.cost_kdt[0] == 999
    assert saved.params["budget_kdt"] == 5000
    assert saved.params["core"] == params["core"]


def test_save_refuses_invalid_data(tmp_path):
    folder = tmp_path / "data"
    shutil.copytree(DATA_DIR, folder, ignore=shutil.ignore_patterns("backup"))
    tables, params = copy_tables()
    tables["fibre_links"].loc[0, "u"] = "X"
    with pytest.raises(DataError):
        save_folder(Data(tables, params), folder)
    assert not (folder / "backup").exists()   # rien n'a ete ecrit

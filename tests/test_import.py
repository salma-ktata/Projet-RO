"""Import de fichiers CSV, service ajoute, site ajoute sans lien fibre."""
import io

import pandas as pd
import pytest

from core.data import DataError, check, load_csv, load_folder, with_total_demand
from core.m1_sites import solve_m1


class Upload(io.BytesIO):
    """Fichier envoye par l'interface : un nom et des octets."""
    def __init__(self, name, text):
        super().__init__(text.encode("utf-8"))
        self.name = name


@pytest.fixture(scope="module")
def data():
    return load_folder()


def test_reference_demand_is_unchanged(data):
    assert with_total_demand(data) is data


def test_added_service_is_counted_by_m1(data):
    services = pd.concat([data.services, pd.DataFrame(
        [{"service": "iot", "label": "IoT", "revenue_per_gbps": 300, "min_ratio": 0.5}])])
    zones = data.zones.assign(dem_iot=data.zones.dem_data * 0.4)
    tables = {**data.tables, "services": services, "zones": zones}
    check(tables, data.params)
    new = with_total_demand(type(data)(tables, data.params))
    total = zones.dem_voice + zones.dem_video + zones.dem_data + zones.dem_iot
    assert (new.zones.dem_voice + new.zones.dem_video + new.zones.dem_data).round(6).equals(
        total.round(6))
    before, after = solve_m1(data), solve_m1(new)
    assert sum(after["load"].values()) > sum(before["load"].values())


def test_negative_demand_of_an_added_service_is_refused(data):
    services = pd.concat([data.services, pd.DataFrame(
        [{"service": "iot", "label": "IoT", "revenue_per_gbps": 300, "min_ratio": 0.5}])])
    zones = data.zones.assign(dem_iot=-1)
    with pytest.raises(DataError, match="dem_iot"):
        check({**data.tables, "services": services, "zones": zones}, data.params)


def test_site_without_link_is_refused(data):
    site = {"site_id": "S21", "name": "Nouveau", "lat": 36.83, "lon": 10.19, "cost_kdt": 300,
            "capacity_gbps": 6, "radius_km": 2.5}
    sites = pd.concat([data.sites, pd.DataFrame([site])])
    with pytest.raises(DataError, match="aucun lien fibre possible pour S21"):
        check({**data.tables, "sites": sites}, data.params)


def test_wrong_longitude_is_refused(data):
    zones = data.zones.copy()
    zones.loc[0, "lon"] = 999
    with pytest.raises(DataError, match="longitude"):
        check({**data.tables, "zones": zones}, data.params)


def test_csv_import_replaces_only_its_tables(data):
    zones = data.zones.copy()
    zones.loc[0, "population_k"] = 99
    french = zones.to_csv(index=False, sep=";", decimal=",")     # format Excel en francais
    new = load_csv([Upload("zones.csv", french)], data)
    assert new.zones.population_k.iloc[0] == 99
    assert new.zones.lat.equals(data.zones.lat)
    assert new.sites is data.sites and new.params is data.params


def test_csv_with_an_unknown_name_is_refused(data):
    with pytest.raises(DataError, match="nom doit être celui d'une table"):
        load_csv([Upload("mes_zones.csv", data.zones.to_csv(index=False))], data)

"""Chargement des donnees : dossier de CSV, classeur Excel ou fichier JSON."""
import io
import json
import os

import pandas as pd


DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data"
)

# Tables obligatoires et leurs colonnes
TABLES = {
    "zones": [
        "zone_id", "name", "lat", "lon", "population_k", "critical",
        "dem_voice", "dem_video", "dem_data"
    ],
    "sites": [
        "site_id", "name", "lat", "lon", "cost_kdt",
        "capacity_gbps", "radius_km"
    ],
    "fibre_links": ["link_id", "u", "v", "length_km"],
    "services": ["service", "label", "revenue_per_gbps", "min_ratio"],
    "periods": ["period", "label", "load_factor"],
}


class Data:
    """Regroupe toutes les tables (DataFrames) et les parametres (dict)."""

    def __init__(self, tables, params):
        self.tables = tables
        self.params = params
        self.zones = tables["zones"]
        self.sites = tables["sites"]
        self.links = tables["fibre_links"]
        self.services = tables["services"]
        self.periods = tables["periods"]


def check(tables):
    """Verifie que chaque table contient les colonnes attendues."""
    for name, cols in TABLES.items():
        missing = [c for c in cols if c not in tables[name].columns]
        if missing:
            raise ValueError(
                f"Table '{name}' : colonnes manquantes {missing}"
            )


def load_folder(folder=DATA_DIR):
    tables = {
        name: pd.read_csv(os.path.join(folder, name + ".csv"))
        for name in TABLES
    }

    with open(
        os.path.join(folder, "params.json"),
        encoding="utf-8"
    ) as f:
        params = json.load(f)

    check(tables)
    return Data(tables, params)


def load_excel(file):
    """Une feuille par table ; les parametres restent ceux du dossier data/."""
    sheets = pd.read_excel(file, sheet_name=None)
    tables = {name: sheets[name] for name in TABLES}

    check(tables)
    return Data(tables, load_folder().params)


def load_json(file):
    """{"zones": [...], "sites": [...], ..., "params": {...}}"""
    raw = json.load(file)
    tables = {
        name: pd.DataFrame(raw[name])
        for name in TABLES
    }

    check(tables)
    return Data(tables, raw.get("params", load_folder().params))


def to_excel(tables):
    """Ecrit un dictionnaire de DataFrames dans un classeur Excel (bytes)."""
    buf = io.BytesIO()

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in tables.items():
            df.to_excel(
                writer,
                sheet_name=name[:31],
                index=False
            )

    return buf.getvalue()

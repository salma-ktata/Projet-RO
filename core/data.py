"""Chargement des donnees : dossier de CSV, fichiers CSV, classeur Excel ou fichier JSON."""
import io
import json
import os
import shutil
from datetime import datetime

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

# Colonne qui identifie une ligne de chaque table (pour les messages d'erreur)
ID_COLUMN = {
    "zones": "zone_id",
    "sites": "site_id",
    "fibre_links": "link_id",
    "services": "service",
    "periods": "period",
}

# Regles sur les valeurs : (table, colonne) -> regle
#   ">=0" positif ou nul, ">0" strictement positif, "num" numerique,
#   "01" valeur 0 ou 1, "[0,1]" entre 0 et 1
VALUE_RULES = [
    ("zones", "lat", "lat"), ("zones", "lon", "lon"),
    ("zones", "population_k", ">=0"), ("zones", "critical", "01"),
    ("zones", "dem_voice", ">=0"), ("zones", "dem_video", ">=0"),
    ("zones", "dem_data", ">=0"),
    ("sites", "lat", "lat"), ("sites", "lon", "lon"),
    ("sites", "cost_kdt", ">=0"), ("sites", "capacity_gbps", ">0"),
    ("sites", "radius_km", ">0"),
    ("fibre_links", "length_km", ">0"),
    ("services", "revenue_per_gbps", ">=0"), ("services", "min_ratio", "[0,1]"),
    ("periods", "load_factor", ">=0"),
]

RULE_TEXT = {
    "num": "doit être un nombre",
    ">=0": "doit être positif ou nul",
    ">0": "doit être strictement positif",
    "01": "doit valoir 0 ou 1",
    "[0,1]": "doit être compris entre 0 et 1",
    "lat": "doit être une latitude (entre -90 et 90)",
    "lon": "doit être une longitude (entre -180 et 180)",
}

# Parametres numeriques (params.json) qui doivent etre > 0
PARAMS = {
    "budget_kdt": "budget (kDT)",
    "overbooking": "taux de surréservation",
    "fibre_cost_kdt_per_km": "coût de la fibre (kDT/km)",
    "link_capacity_gbps": "capacité d'un lien (Gbps)",
}

MAX_IDS = 8   # nombre d'identifiants cites au plus dans un message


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


def demand_columns(services):
    """Colonnes de demande de la table zones : une par service (dem_<service>)."""
    return ["dem_" + str(s) for s in services.service]


def with_total_demand(data):
    """Donnees pour M1, qui additionne dem_voice + dem_video + dem_data : ces trois colonnes
    sont remplacees par la demande totale des services de la table services (un service
    ajoute est alors compte, un service retire ne l'est plus). M1 n'est pas modifie."""
    cols = demand_columns(data.services)
    if sorted(cols) == ["dem_data", "dem_video", "dem_voice"]:
        return data
    zones = data.zones.copy()
    zones["dem_data"] = zones[cols].sum(axis=1)
    zones["dem_voice"] = zones["dem_video"] = 0.0
    return Data({**data.tables, "zones": zones}, data.params)


class DataError(ValueError):
    """Donnees invalides ; .problems contient un message par probleme."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


def _ids(values):
    """Liste lisible d'identifiants : 'S01, S02, ... (+3)'."""
    values = [str(v) for v in values]
    text = ", ".join(values[:MAX_IDS])
    if len(values) > MAX_IDS:
        text += f", ... (+{len(values) - MAX_IDS})"
    return text


def _empty(series):
    """Masque des cellules vides (NaN ou texte vide)."""
    return series.isna() | (series.astype(str).str.strip() == "")


def _row_labels(df, name):
    """Identifiant de chaque ligne, ou 'ligne N' si l'identifiant est vide."""
    ids = df[ID_COLUMN[name]]
    return [f"ligne {pos + 1}" if _empty(pd.Series([v])).iloc[0] else str(v)
            for pos, v in enumerate(ids)]


def _check_params(params):
    problems = []
    for key, label in PARAMS.items():
        value = params.get(key)
        if value is None:
            problems.append(f"Paramètres : '{key}' ({label}) est manquant")
            continue
        try:
            ok = not isinstance(value, bool) and float(value) > 0
        except (TypeError, ValueError):
            ok = False
        if not ok:
            problems.append(f"Paramètres : '{key}' ({label}) doit être un nombre "
                            f"strictement positif (valeur : {value!r})")
    core = params.get("core")
    try:
        float(core["lat"]), float(core["lon"])
    except (TypeError, KeyError, ValueError):
        problems.append("Paramètres : 'core' doit contenir 'lat' et 'lon' numériques "
                        "(position du coeur de réseau)")
    return problems


def check(tables, params=None):
    """Verifie les colonnes puis les valeurs des tables (et des parametres si donnes).

    Leve DataError (sous-classe de ValueError) avec un message par probleme.
    """
    # 1) tables et colonnes : sans elles, on ne peut pas verifier les valeurs
    problems = []
    for name, cols in TABLES.items():
        if name not in tables:
            problems.append(f"Table '{name}' manquante")
            continue
        missing = [c for c in cols if c not in tables[name].columns]
        if missing:
            problems.append(f"Table '{name}' : colonnes manquantes {missing}")
    if problems:
        raise DataError(problems)

    # 2) identifiants non vides et uniques
    for name, col in ID_COLUMN.items():
        ids = tables[name][col]
        empty = _empty(ids)
        if empty.any():
            rows = [i + 1 for i, e in enumerate(empty) if e]
            problems.append(f"Table '{name}' : '{col}' vide aux lignes {_ids(rows)}")
        dup = ids[~empty & ids.duplicated(keep=False)].unique()
        if len(dup):
            problems.append(f"Table '{name}' : '{col}' en double : {_ids(dup)}")

    # 3) valeurs numeriques (dont la demande des services ajoutes : dem_<service>)
    extra = [("zones", c, ">=0") for c in demand_columns(tables["services"])
             if c in tables["zones"].columns and c not in ("dem_voice", "dem_video", "dem_data")]
    for name, col, rule in VALUE_RULES + extra:
        df = tables[name]
        num = pd.to_numeric(df[col], errors="coerce")
        bad = num.isna()
        if rule == ">=0":
            bad |= num < 0
        elif rule == ">0":
            bad |= num <= 0
        elif rule == "01":
            bad |= ~num.isin([0, 1])
        elif rule == "[0,1]":
            bad |= (num < 0) | (num > 1)
        elif rule == "lat":
            bad |= num.abs() > 90
        elif rule == "lon":
            bad |= num.abs() > 180
        if bad.any():
            labels = [lab for lab, b in zip(_row_labels(df, name), bad) if b]
            problems.append(f"Table '{name}' : '{col}' {RULE_TEXT[rule]} "
                            f"({ID_COLUMN[name]} : {_ids(labels)})")

    # 4) coherence entre tables
    site_ids = set(tables["sites"].site_id.astype(str))
    if "CORE" in site_ids:
        problems.append("Table 'sites' : 'CORE' est réservé au coeur de réseau "
                        "et ne peut pas être un site_id")
    links = tables["fibre_links"]
    nodes = site_ids | {"CORE"}
    for end in ("u", "v"):
        unknown = links[~links[end].astype(str).isin(nodes)]
        if len(unknown):
            pairs = [f"{lid} ({end} = {val})"
                     for lid, val in zip(unknown.link_id, unknown[end])]
            problems.append(f"Table 'fibre_links' : extrémité '{end}' inconnue, "
                            f"ce doit être un site_id ou 'CORE' : {_ids(pairs)}")
    linked = set(links.u.astype(str)) | set(links.v.astype(str))
    alone = [j for j in tables["sites"].site_id.astype(str) if j not in linked]
    if alone:
        problems.append(f"Table 'sites' : aucun lien fibre possible pour {_ids(alone)}. Les liens "
                        "ne sont pas créés automatiquement : ajoutez dans 'fibre_links' au moins "
                        "un lien (u = le site, v = un autre site ou CORE), deux pour que M4 "
                        "puisse le sécuriser")
    loops = links[links.u.astype(str) == links.v.astype(str)]
    if len(loops):
        problems.append(f"Table 'fibre_links' : lien qui relie un noeud à lui-même : "
                        f"{_ids(loops.link_id)}")
    pair = links.apply(lambda r: tuple(sorted((str(r.u), str(r.v)))), axis=1)
    if len(links) and pair.duplicated(keep=False).any():
        dup = links.link_id[pair.duplicated(keep=False)]
        problems.append(f"Table 'fibre_links' : plusieurs liens relient les mêmes "
                        f"extrémités : {_ids(dup)}")
    no_demand = [s for s in tables["services"].service.astype(str)
                 if "dem_" + s not in tables["zones"].columns]
    if no_demand:
        problems.append(f"Table 'services' : aucune colonne de demande 'dem_<service>' "
                        f"dans 'zones' pour : {_ids(no_demand)}")

    # 5) parametres
    if params is not None:
        problems += _check_params(params)

    if problems:
        raise DataError(problems)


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

    check(tables, params)
    return Data(tables, params)


def load_excel(file):
    """Une feuille par table ; les parametres restent ceux du dossier data/."""
    sheets = pd.read_excel(file, sheet_name=None)
    missing = [name for name in TABLES if name not in sheets]
    if missing:
        raise DataError([f"Feuille '{name}' manquante dans le classeur" for name in missing])
    tables = {name: sheets[name] for name in TABLES}
    params = load_folder().params

    check(tables, params)
    return Data(tables, params)


def read_csv(file):
    """Un fichier CSV : separateur , ou ; (Excel en francais : ; et virgule decimale)."""
    raw = file.read()
    text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    first = text.splitlines()[0] if text.strip() else ""
    sep = ";" if first.count(";") > first.count(",") else ","
    return pd.read_csv(io.StringIO(text), sep=sep, decimal="," if sep == ";" else ".")


def load_csv(files, base):
    """Fichiers CSV nommes comme les tables (zones.csv, sites.csv...) : ils remplacent ces
    tables ; les autres tables et les parametres restent ceux de base (donnees actuelles)."""
    tables = dict(base.tables)
    problems = []
    for file in files:
        name = os.path.splitext(os.path.basename(file.name))[0]
        if name not in TABLES:
            problems.append(f"Fichier '{file.name}' : le nom doit être celui d'une table ("
                            + ", ".join(t + ".csv" for t in TABLES) + ")")
            continue
        tables[name] = read_csv(file)
    if problems:
        raise DataError(problems)
    check(tables, base.params)
    return Data(tables, base.params)


def load_json(file):
    """{"zones": [...], "sites": [...], ..., "params": {...}}"""
    raw = json.load(file)
    missing = [name for name in TABLES if name not in raw]
    if missing:
        raise DataError([f"Clé '{name}' manquante dans le fichier JSON" for name in missing])
    tables = {
        name: pd.DataFrame(raw[name])
        for name in TABLES
    }
    # parametres absents du fichier : ceux du dossier data/
    params = {**load_folder().params, **raw.get("params", {})}

    check(tables, params)
    return Data(tables, params)


def save_folder(data, folder=DATA_DIR):
    """Ecrit les tables (CSV) et les parametres (params.json) dans folder.

    Les fichiers actuels sont d'abord copies dans folder/backup/<horodatage>/.
    Renvoie le chemin de ce dossier de sauvegarde.
    """
    check(data.tables, data.params)

    files = [name + ".csv" for name in TABLES] + ["params.json"]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = os.path.join(folder, "backup", stamp)
    n = 2
    while os.path.exists(backup):
        backup = os.path.join(folder, "backup", f"{stamp}-{n}")
        n += 1
    os.makedirs(backup)
    for f in files:
        if os.path.exists(os.path.join(folder, f)):
            shutil.copy2(os.path.join(folder, f), os.path.join(backup, f))

    # ecriture dans un fichier temporaire puis remplacement : pas de fichier a moitie ecrit
    for name in TABLES:
        path = os.path.join(folder, name + ".csv")
        data.tables[name].to_csv(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    path = os.path.join(folder, "params.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data.params, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    return backup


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

"""Interface Streamlit - NetPlan 5G Tunis (4 modules : M1 -> M2 -> M4 -> M3).
Lancement : streamlit run app.py
"""

import base64
import os
import time

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from core import charts
from core import theme as th
from core.data import (Data, check, load_excel, load_folder, load_json,
                       save_folder, to_excel)
from core.m4_resilience import protection_curve
from core.pipeline import PRESETS, PROTECTION, Scenario, kpis, result_tables, run
from core.theme import num, pct

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, "assets")

st.set_page_config(page_title="NetPlan 5G Tunis",
                   page_icon=os.path.join(ASSETS, "logo-icon.png"), layout="wide")

ss = st.session_state
if "data" not in ss:
    ss.data = load_folder()
    ss.source = "Référence (data/)"
# chaque cle est initialisee separement : une session ouverte avant l'ajout d'une cle
# (application relancee apres une mise a jour du code) la recoit aussi
for key, value in {
    "result": None,           # dernier calcul (page Optimisation)
    "result_data": None,      # donnees utilisees pour ce calcul
    "result_scenario": None,
    "comparison": None,       # tableau des KPI (page Comparer)
    "comparison_data": None,
    "m4_curve": None,         # courbe cout / protection de M4 ...
    "m4_curve_for": None,     # ... et le calcul auquel elle se rapporte
    "version": 0,             # change -> les editeurs de tables repartent des donnees
}.items():
    ss.setdefault(key, value)


# ============================================================ libelles et format

# indicateurs de kpis() -> (libelle, decimales, unite)
KPI_LABELS = {
    "Sites ouverts": ("Sites ouverts", 0, ""),
    "Couverture (%)": ("Couverture", 1, "%"),
    "Cout sites (kDT)": ("Coût des sites", 0, "kDT"),
    "Cout fibre (kDT)": ("Coût de la fibre", 0, "kDT"),
    "Cout secours (kDT)": ("Coût des secours", 0, "kDT"),
    "Investissement total (kDT)": ("Investissement total", 0, "kDT"),
    "Fibre (km)": ("Fibre construite", 1, "km"),
    "Distance max coeur-site (km)": ("Distance max coeur → site", 1, "km"),
    "Liens de secours": ("Liens de secours", 0, ""),
    "Pire coupure (%)": ("Trafic pire coupure", 1, "%"),
    "Revenu / jour (DT)": ("Revenu par jour", 0, "DT"),
    "Trafic servi (%)": ("Trafic servi", 1, "%"),
    "Coupures tenues par M3 (%)": ("Coupures tenues par M3", 0, "%"),
    "Revenu pire coupure (DT)": ("Revenu pire coupure", 0, "DT"),
}
SCENARIO_LABELS = {"Reference": "Référence"}


def kpi_label(key):
    label, _, unit = KPI_LABELS[key]
    return f"{label} ({unit})" if unit else label


def scenario_label(name):
    return SCENARIO_LABELS.get(name, name)


def factor(x):
    return "×" + num(x, 1)


# colonnes des tables -> (libelle affiche, aide). Les noms des colonnes ne changent pas.
COLUMNS = {
    "zone_id": ("Zone", "zone_id"), "site_id": ("Site", "site_id"),
    "link_id": ("Lien", "link_id"), "name": ("Nom", "name"),
    "lat": ("Latitude", "lat"), "lon": ("Longitude", "lon"),
    "population_k": ("Population (k hab.)", "population_k, en milliers d'habitants"),
    "critical": ("Critique (0/1)", "critical : 1 = la zone doit être couverte"),
    "dem_voice": ("Voix (Mbps)", "dem_voice"), "dem_video": ("Vidéo (Mbps)", "dem_video"),
    "dem_data": ("Internet (Mbps)", "dem_data"),
    "cost_kdt": ("Coût (kDT)", "cost_kdt"), "capacity_gbps": ("Capacité (Gbps)", "capacity_gbps"),
    "radius_km": ("Rayon (km)", "radius_km"),
    "u": ("De", "u : site_id ou CORE"), "v": ("Vers", "v : site_id ou CORE"),
    "length_km": ("Longueur (km)", "length_km"),
    "service": ("Service", "service : voice, video ou data"), "label": ("Libellé", "label"),
    "revenue_per_gbps": ("Revenu (DT/Gbps)", "revenue_per_gbps"),
    "min_ratio": ("Part minimale servie", "min_ratio, entre 0 et 1"),
    "period": ("Période", "period"), "load_factor": ("Facteur de charge", "load_factor"),
}


def column_config(df):
    return {c: st.column_config.Column(COLUMNS[c][0], help=COLUMNS[c][1])
            for c in df.columns if c in COLUMNS}


# ============================================================ styles

st.html(f"""<style>
[data-testid="stMainBlockContainer"] {{ padding-top: 2.5rem; max-width: 1440px; }}
h1 {{ letter-spacing: -0.015em; }}
.np-sub {{ color: {th.TEXT_2}; font-size: 16px; margin: -0.5rem 0 1.3rem; }}
/* cartes KPI : une couleur par module */
.np-kpis {{ display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px;
            margin: 0.3rem 0 0.5rem; }}
@media (max-width: 1700px) {{ .np-kpis {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }} }}
.np-kpi {{ border: 1px solid {th.BORDER}; border-left: 4px solid var(--c); border-radius: 4px;
           padding: 11px 15px 12px; background: {th.BG}; }}
.np-kpi .l {{ display: flex; justify-content: space-between; align-items: baseline;
              font-size: 14px; font-weight: 600; color: {th.TEXT}; }}
.np-kpi .tag {{ font-size: 11px; font-weight: 700; color: var(--c); background: var(--t);
                border-radius: 3px; padding: 1px 6px; }}
.np-kpi .v {{ font-size: 30px; font-weight: 700; color: {th.TEXT}; line-height: 1.3;
              margin-top: 2px; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.np-kpi .v.na {{ color: {th.NEUTRAL}; }}
.np-kpi .u {{ font-size: 15px; font-weight: 600; color: var(--c); margin-left: 5px; }}
.np-kpi .s {{ font-size: 13px; color: {th.TEXT_2}; line-height: 1.4; }}
.np-kpi .s.warn {{ color: {th.ACCENT_TEXT}; font-weight: 600; }}
.np-status {{ font-size: 13.5px; color: {th.TEXT_2}; margin-bottom: 0.5rem;
              font-variant-numeric: tabular-nums; }}
.np-status b {{ font-weight: 700; color: {th.TEXT}; }}
.np-status .ok {{ color: {th.PRIMARY}; font-weight: 600; }}
.np-status .err {{ color: {th.ERROR}; font-weight: 600; }}
.np-note {{ font-size: 14px; color: {th.ACCENT_TEXT}; border-left: 3px solid {th.ACCENT};
            padding: 2px 0 2px 10px; margin: 0.2rem 0 0.8rem; }}
/* tableau des modules (accueil) */
.np-table {{ border-collapse: collapse; width: 100%; font-size: 15px; }}
.np-table th {{ text-align: left; font-weight: 700; color: {th.TEXT_2}; font-size: 13px;
                border-bottom: 2px solid {th.BORDER}; padding: 6px 12px 7px 0; }}
.np-table td {{ border-bottom: 1px solid {th.BORDER}; padding: 10px 12px 10px 0;
                vertical-align: top; }}
.np-table .badge {{ display: inline-block; font-weight: 700; font-size: 13px; color: #fff;
                    border-radius: 3px; padding: 2px 8px; }}
/* onglets et navigation */
[data-testid="stTab"] p {{ font-size: 15.5px; font-weight: 600; }}
[data-testid="stSidebarNav"] a span {{ font-size: 15px; }}
[data-testid="stSidebarNav"] a[aria-current="page"] span {{ font-weight: 700;
                                                             color: {th.PRIMARY}; }}
/* barre laterale */
.np-side {{ font-size: 14px; color: {th.TEXT}; font-variant-numeric: tabular-nums; }}
.np-side h4 {{ font-size: 12px; font-weight: 700; color: {th.PRIMARY}; text-transform: uppercase;
               letter-spacing: 0.05em; margin: 0 0 6px; padding: 0; }}
.np-side dl {{ display: grid; grid-template-columns: auto 1fr; gap: 3px 12px; margin: 0 0 6px;
               padding: 0; }}
.np-side dt {{ color: {th.TEXT_2}; margin: 0; padding: 0; font-weight: 400; }}
.np-side dd {{ margin: 0; padding: 0; text-align: right; font-weight: 700; }}
.np-side .muted {{ color: {th.TEXT_2}; font-size: 13px; }}
.np-side .name {{ font-weight: 600; }}
.np-side .err {{ color: {th.ERROR}; font-weight: 600; }}
.np-side .warn {{ color: {th.ACCENT_TEXT}; font-weight: 600; font-size: 13px; }}
.np-side .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%;
                 margin-right: 7px; vertical-align: 1px; }}
.np-side hr {{ border: 0; border-top: 1px solid {th.BORDER}; margin: 14px 0; }}
.stMultiSelect [data-tag] {{ background-color: {th.PRIMARY_4} !important;
                             color: {th.TEXT} !important; font-weight: 600; }}
.stMultiSelect [data-tag] button {{ color: {th.TEXT_2} !important; }}
</style>""")


def page_header(title, subtitle=None):
    st.title(title)
    if subtitle:
        st.html(f'<div class="np-sub">{subtitle}</div>')


def show_problems(err):
    """Message d'erreur : une ligne par probleme trouve dans les donnees."""
    problems = getattr(err, "problems", [str(err)])
    st.error("Données refusées. Corrigez les points suivants puis recommencez :\n\n"
             + "\n".join(f"- {p}" for p in problems))


def flash(message):
    """Message de confirmation affiche apres le rechargement de la page."""
    ss.flash = message
    st.rerun()


def replace_data(new, source):
    ss.data = new
    ss.source = source
    ss.version += 1   # les editeurs de tables repartent des nouvelles donnees


def kept(key, default):
    """Cle d'un widget dont la valeur est conservee quand on change de page."""
    if "w_" + key not in ss:
        ss["w_" + key] = ss.get("keep_" + key, default)
    return "w_" + key


def keep(key):
    ss["keep_" + key] = ss["w_" + key]


def show_map(fmap, key, height):
    st_folium(fmap, key=key, height=height, use_container_width=True, returned_objects=[])


def plot(fig):
    st.plotly_chart(fig, theme=None, config=th.PLOTLY_CONFIG)


# ============================================================ ACCUEIL

def page_accueil():
    data = ss.data
    with open(os.path.join(ASSETS, "logo-icon.svg"), "rb") as f:
        icon = base64.b64encode(f.read()).decode()
    st.html(f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:2px">'
            f'<img src="data:image/svg+xml;base64,{icon}" width="30" height="30" alt="">'
            f'<span style="font-size:1.6rem;font-weight:600">NetPlan 5G Tunis</span></div>')
    st.html('<div class="np-sub" style="margin-top:0">Planification du déploiement '
            "d'un réseau 5G dans le Grand Tunis</div>")

    p = data.params
    st.markdown(
        f"Le réseau doit desservir **{len(data.zones)} zones de demande** "
        f"({num(data.zones.population_k.sum())}{th.NBSP}k habitants, dont "
        f"{int((data.zones.critical == 1).sum())} zones critiques à couvrir obligatoirement). "
        f"Les antennes peuvent être installées sur **{len(data.sites)} sites candidats**, "
        f"avec un budget de {num(p['budget_kdt'], unit='kDT')}. Les sites ouverts sont reliés au "
        f"coeur de réseau ({p['core']['name']}) par fibre, parmi **{len(data.links)} liens "
        f"possibles**. Des liens de secours sont ajoutés pour que le réseau résiste à la "
        f"coupure de n'importe quel lien fibre. La capacité est ensuite partagée entre "
        f"{len(data.services)} services sur {len(data.periods)} périodes de la journée.")

    st.subheader("Enchaînement des modules")
    f, t, t2, n = th.FONT.replace("'", ""), th.TEXT, th.TEXT_2, th.TEXT_2
    c, tint = th.MODULE_COLORS, th.MODULE_TINTS

    def node(name, title, model, color, fill):
        return (f'{name} [label=<<b>{title}</b><br/><font point-size="13">{model}</font>>, '
                f'color="{color}", fillcolor="{fill}"];')

    st.graphviz_chart(f"""digraph {{ rankdir=LR; bgcolor="transparent"; nodesep=0.2; ranksep=0.45;
    node [shape=box, style="rounded,filled", fontname="{f}", fontsize=15, fontcolor="{t}",
          penwidth=2, margin="0.14,0.08"];
    edge [color="{n}", fontname="{f}", fontsize=12.5, fontcolor="{t2}", arrowsize=0.75,
          penwidth=1.4];
    {node("D", "Données", "CSV, Excel<br/>JSON", th.NEUTRAL, th.BG_2)}
    {node("M1", "M1<br/>Sites 5G", "PLNE", c["m1"], tint["m1"])}
    {node("M2", "M2<br/>Réseau fibre", "PLM + Dijkstra", c["m2"], tint["m2"])}
    {node("M4", "M4<br/>Sécurisation", "PLM + PL", c["m4"], tint["m4"])}
    {node("M3", "M3<br/>Bande passante", "PL", c["m3"], tint["m3"])}
    D -> M1; M1 -> M2 [label="sites ouverts\\net leur charge"];
    M2 -> M4 [label="liens\nconstruits"]; M4 -> M3 [label="réseau\nsécurisé"];
    M1 -> M4 [label="zones critiques\net demande"];
    M1 -> M3 [label="zones de\nchaque site"]; }}""",
                      width="stretch")

    rows = [
        ("M1", "Sites 5G", "Quels sites ouvrir, dans le budget, pour couvrir le plus "
         "d'habitants ?", "PLNE", "sites ouverts, zones rattachées, charge de chaque site"),
        ("M2", "Réseau fibre", "Quels liens fibre construire pour relier ces sites au coeur "
         "de réseau au moindre coût ?", "PLM + Dijkstra", "liens construits, trafic, distances"),
        ("M4", "Sécurisation", "Quels liens de secours ajouter, au moindre coût, pour que le "
         "réseau résiste à la coupure de n'importe quel lien ?", "PLM + PL",
         "liens de secours, trafic après chaque coupure, M3 relancé après chaque coupure"),
        ("M3", "Bande passante", "Quel débit servir par service et par période pour "
         "maximiser le revenu ?", "PL", "débit servi, sites saturés (valeurs duales)"),
    ]
    st.html('<table class="np-table"><tr><th>Module</th><th>Question</th><th>Modèle</th>'
            "<th>Résultat</th></tr>" + "".join(
                f'<tr><td><span class="badge" style="background:{th.MODULE_COLORS[m.lower()]}">'
                f"{m}</span></td><td><b>{name}</b> · {q}</td><td><b>{model}</b></td>"
                f"<td>{out}</td></tr>" for m, name, q, model, out in rows) + "</table>")

    st.write("")
    c1, c2, _ = st.columns([1.2, 1.2, 3], vertical_alignment="center")
    if c1.button("Lancer une optimisation", type="primary", width="stretch"):
        st.switch_page(PAGES["optimisation"])
    c2.page_link(PAGES["donnees"], label="Vérifier les données")


# ============================================================ DONNEES

def page_donnees():
    data = ss.data
    page_header("Données", f"Source : {ss.source} · {len(data.zones)} zones · "
                f"{len(data.sites)} sites · {len(data.links)} liens fibre")
    if ss.get("flash"):
        st.success(ss.pop("flash"))

    # ---------------------------------------------------- import / export
    with st.container(border=True):
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.markdown("**Importer**")
            file = st.file_uploader("Classeur Excel (une feuille par table) ou fichier JSON",
                                    type=["xlsx", "json"])
            if st.button("Importer", disabled=file is None):
                try:
                    new = load_excel(file) if file.name.endswith("xlsx") else load_json(file)
                    replace_data(new, f"Import ({file.name})")
                    flash(f"{file.name} importé et vérifié.")
                except ValueError as err:
                    show_problems(err)
                except Exception as err:
                    st.error(f"Import impossible : {err}. Vérifiez que le fichier suit le "
                             "format attendu (une feuille ou une clé par table).")
        with right:
            st.markdown("**Exporter et sauvegarder**")
            st.download_button("Télécharger les données (Excel)", to_excel(data.tables),
                               "donnees.xlsx", width="stretch")
            if st.button("Revenir aux données de référence", width="stretch"):
                replace_data(load_folder(), "Référence (data/)")
                flash("Données de référence rechargées depuis data/.")
            confirm = st.checkbox("Je confirme le remplacement des fichiers de data/",
                                  key=f"confirm_{ss.version}",
                                  help="Les fichiers actuels sont d'abord copiés dans "
                                       "data/backup/<date-heure>/.")
            if st.button("Sauvegarder dans data/", disabled=not confirm, width="stretch"):
                try:
                    backup = save_folder(ss.data)
                    ss.version += 1           # decoche la confirmation
                    ss.source = "Référence (data/)"
                    flash(f"Données écrites dans data/. Anciens fichiers copiés dans "
                          f"{os.path.relpath(backup, ROOT)}")
                except ValueError as err:
                    show_problems(err)
                except OSError as err:
                    st.error(f"Écriture impossible : {err}. Fermez les fichiers de data/ "
                             "ouverts dans un autre programme, puis recommencez.")

    # ---------------------------------------------------- tables et parametres
    v = ss.version
    edited = dict(data.tables)
    tab_dem, tab_net, tab_par = st.tabs(["Demande", "Réseau", "Paramètres"])

    def editor(name, height="auto"):
        edited[name] = st.data_editor(data.tables[name], num_rows="dynamic", key=f"{name}_{v}",
                                      column_config=column_config(data.tables[name]),
                                      hide_index=True, width="stretch", height=height)

    with tab_dem:
        st.markdown("**Zones de demande** · demande de pointe en Mbps")
        editor("zones", 320)
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown("**Services**")
            editor("services")
        with c2:
            st.markdown("**Périodes de la journée**")
            editor("periods")
    with tab_net:
        st.markdown("**Sites candidats**")
        editor("sites", 320)
        st.markdown("**Liens fibre possibles** · u et v : site_id ou CORE")
        editor("fibre_links", 320)
    with tab_par:
        p = data.params

        def clamp(x, lo, hi, kind=int):
            return kind(min(max(kind(x), lo), hi))

        c = st.columns(4)
        budget = c[0].number_input("Budget des sites (kDT)", 100, 20000,
                                   clamp(p["budget_kdt"], 100, 20000), 100, key=f"p_budget_{v}")
        over = c[1].number_input("Surréservation (coefficient)", 1.0, 3.0,
                                 clamp(p["overbooking"], 1.0, 3.0, float), 0.05, format="%.2f",
                                 key=f"p_over_{v}")
        fibre = c[2].number_input("Coût de la fibre (kDT/km)", 1, 500,
                                  clamp(p["fibre_cost_kdt_per_km"], 1, 500), 5,
                                  key=f"p_fibre_{v}")
        link = c[3].number_input("Capacité d'un lien (Gbps)", 1, 100,
                                 clamp(p["link_capacity_gbps"], 1, 100), 1, key=f"p_link_{v}")
        st.caption(f"Coeur de réseau : {p['core']['name']} ({num(p['core']['lat'], 3)}, "
                   f"{num(p['core']['lon'], 3)}). Les paramètres appliqués servent au prochain "
                   "calcul.")
        if st.button("Appliquer les paramètres", type="primary"):
            params = {**p, "budget_kdt": budget, "overbooking": over,
                      "fibre_cost_kdt_per_km": fibre, "link_capacity_gbps": link}
            try:
                check(data.tables, params)
                ss.data = data = Data(data.tables, params)
                st.success("Paramètres appliqués.")
            except ValueError as err:
                show_problems(err)

    c1, c2 = st.columns([1, 3], vertical_alignment="center")
    if c1.button("Enregistrer les modifications", width="stretch"):
        try:
            check(edited, data.params)
            replace_data(Data(edited, data.params), "Modifiée dans l'interface")
            flash("Modifications vérifiées et enregistrées dans la session.")
        except ValueError as err:
            show_problems(err)
    c2.caption("Vérifie les tables puis les utilise pour les prochains calculs. Les fichiers "
               "de data/ ne changent qu'avec « Sauvegarder dans data/ ».")

    # ---------------------------------------------------- carte
    st.subheader("Aperçu du réseau")
    show_map(charts.network_map(ss.data), "map_data", 440)


# ============================================================ OPTIMISATION

def failure_hint(res, sc, data):
    """Ce que l'utilisateur peut changer quand un module n'a pas de solution."""
    if not res["m1"]["ok"]:
        budget = data.params["budget_kdt"] * sc.budget_mult
        fixes = [f"augmentez le budget (actuellement {num(budget, unit='kDT')})"]
        if sc.closed_sites:
            fixes.append(f"retirez {', '.join(sc.closed_sites)} des sites en panne")
        if sc.demand_mult > 1:
            fixes.append("réduisez la demande (la capacité des sites limite la couverture)")
        return ("M1 n'a pas de solution : au moins une zone critique ne peut pas être couverte. "
                "Pour corriger : " + ", ou ".join(fixes) + ".")
    if not res["m2"]["ok"]:
        cap = num(data.params["link_capacity_gbps"], unit="Gbps")
        return ("M2 n'a pas de solution : avec " + cap + " par lien, le réseau fibre ne peut pas "
                "acheminer le trafic des sites ouverts. Pour corriger : augmentez la capacité "
                "d'un lien (Données, onglet Paramètres) ou réduisez la demande.")
    if not res["m4"]["ok"]:
        return (res["m4"]["message"] + " Pour corriger : choisissez une protection moins "
                "exigeante (QoS minimale de M3 ou zones critiques seules), augmentez la capacité "
                "d'un lien (Données, onglet Paramètres) ou réduisez la demande.")
    return ("M3 n'a pas de solution : la part minimale de chaque service ne peut pas être servie "
            "avec les capacités disponibles. Pour corriger : réduisez la demande, baissez "
            "min_ratio des services (Données, onglet Demande) ou augmentez la capacité d'un lien.")


def kpi_cards(res, data):
    m1, m2, m4, m3 = (res.get(k, {}) for k in ("m1", "m2", "m4", "m3"))
    cards = []

    def card(module, label, value, unit, sub, warn=False):
        # module = "m1".."m4", ou "total" pour un indicateur qui cumule plusieurs modules
        color = th.MODULE_COLORS.get(module, th.TEXT_2)
        tint = th.MODULE_TINTS.get(module, th.BG_2)
        tag = module.upper() if module in th.MODULE_COLORS else "Total"
        head = (f'<div class="np-kpi" style="--c:{color};--t:{tint}"><div class="l">{label}'
                f'<span class="tag">{tag}</span></div>')
        if value is None:
            cards.append(head + '<div class="v na">–</div><div class="s">non calculé</div></div>')
        else:
            cards.append(head + f'<div class="v">{value}<span class="u">{unit}</span></div>'
                         f'<div class="s{" warn" if warn else ""}">{sub}</div></div>')

    pop = data.zones.population_k.sum()
    if m1.get("ok"):
        card("m1", "Couverture", num(m1["coverage_pct"], 1), "%",
             f"{num(m1['covered_pop'])} k sur {num(pop)} k hab.")
        card("m1", "Sites ouverts", num(len(m1["opened"])), "",
             f"sur {len(data.sites)} candidats · {num(m1['cost'], unit='kDT')}")
    else:
        card("m1", "Couverture", None, "", "")
        card("m1", "Sites ouverts", None, "", "")
    if m1.get("ok") and m2.get("ok"):
        if m4.get("ok"):
            card("total", "Investissement", num(m1["cost"] + m2["cost"] + m4["cost"]), "kDT",
                 f"sites {num(m1['cost'])} · fibre {num(m2['cost'])} · "
                 f"secours {num(m4['cost'])} kDT")
        else:
            card("total", "Investissement", num(m1["cost"] + m2["cost"]), "kDT",
                 f"sites {num(m1['cost'])} · fibre {num(m2['cost'])} kDT · secours non calculé",
                 warn=True)
    else:
        card("total", "Investissement", None, "", "")
    cuts = res.get("m3_cuts", [])
    if m4.get("ok") and cuts:
        held = sum(c["ok"] for c in cuts)
        if m4["skipped"]:
            sub = "M4 désactivé : chaque coupure isole des sites"
        else:
            sub = (f"pire coupure : {num(m4['worst_before'])} → {num(m4['worst_after'])} % "
                   "du trafic")
        card("m4", "Coupures supportées", f"{held}/{len(cuts)}", "", sub,
             warn=held < len(cuts))
    elif m4.get("ok"):
        card("m4", "Pire coupure", num(m4["worst_after"]), "%",
             f"sans M4 : {num(m4['worst_before'])} % du trafic")
    else:
        card("m4", "Coupures supportées", None, "", "")
    if m3.get("ok"):
        n_sat = len(m3["saturated"])
        card("m3", "Revenu par jour", num(m3["revenue"]), "DT",
             f"{len(data.services)} services · {len(data.periods)} périodes")
        card("m3", "Trafic servi", num(m3["served_pct"], 1), "%",
             f"{n_sat} site{'s' if n_sat > 1 else ''} saturé{'s' if n_sat > 1 else ''}"
             if n_sat else "aucun site saturé", warn=n_sat > 0)
    else:
        card("m3", "Revenu par jour", None, "", "")
        card("m3", "Trafic servi", None, "", "")
    st.html(f'<div class="np-kpis">{"".join(cards)}</div>')


def solve_status(res):
    parts = [f'<b>{res["name"]}</b>']
    order = ("m1", "m2", "m4", "m3")
    if res["error"]:
        failed = next(k for k in order if not res.get(k, {}).get("ok", True))
        parts.append(f'<span class="err">infaisable ({failed.upper()})</span>')
    elif not res.get("m4", {}).get("optimal", True):
        parts.append(f'<span class="err">M4 non prouvé optimal (écart '
                     f'{pct(100 * res["m4"]["gap"], 1)})</span>')
    else:
        parts.append('<span class="ok">solution optimale</span>')
    times = [f"{k.upper()} {th.seconds(res[k]['time'])}" for k in order
             if res.get(k, {}).get("ok")]
    if times:
        parts.append("résolu en " + th.seconds(sum(res[k]["time"] for k in order
                                                   if res.get(k, {}).get("ok")))
                     + " (" + ", ".join(times) + ")")
    if res.get("wall"):
        parts.append(f"temps total {th.seconds(res['wall'])}")
    st.html(f'<div class="np-status">{" · ".join(parts)}</div>')


def m4_tab(data, res, sc, tables):
    """Onglet M4 : liens de secours, effet de chaque coupure, courbe cout / protection."""
    m1, m2, m4 = res["m1"], res["m2"], res["m4"]
    cuts = res.get("m3_cuts", [])
    held = sum(c["ok"] for c in cuts)
    if m4["skipped"]:
        st.html('<div class="np-note">M4 est désactivé pour ce scénario (protection : aucune). '
                "Diagnostic du réseau de M2 seul : c'est un arbre, donc chaque coupure isole des "
                "sites et M3 n'est plus faisable.</div>")
    else:
        extra = 100 * m4["cost"] / m2["cost"] if m2["cost"] else 0.0
        st.markdown(f"**{len(m4['added'])} liens de secours** · {num(m4['km'], 1, 'km')} de "
                    f"fibre · coût {num(m4['cost'], unit='kDT')} (+{pct(extra, 0)} du coût de "
                    f"la fibre de M2) · protection : {PROTECTION[sc.protection][0]}")
        text = [f"Après la coupure de n'importe quel lien, chaque site reçoit au moins son trafic "
                f"garanti ({num(sum(m4['required'].values()), 1, 'Gbps')} au total, zones "
                f"critiques à 100 %)."]
        if cuts:
            text.append(f"M3 reste faisable après {held} coupures sur {len(cuts)}.")
        if m4["verified"]:
            text.append("Garantie vérifiée indépendamment par l'algorithme d'Edmonds-Karp "
                        "(sans Gurobi).")
        st.caption(" ".join(text))
    plot(charts.cut_chart(m4))

    if not m4["skipped"]:
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.markdown("**Liens de secours**")
            if m4["added"]:
                st.dataframe(tables["M4_secours"].rename(columns={
                    "lien": "Lien", "de": "De", "vers": "Vers", "longueur (km)": "Longueur (km)",
                    "cout (kDT)": "Coût (kDT)"}), hide_index=True, width="stretch",
                    column_config={"Longueur (km)": st.column_config.NumberColumn(
                        format="localized"), "Coût (kDT)": st.column_config.NumberColumn(
                        format="localized")})
            else:
                st.caption("Aucun lien de secours nécessaire : le réseau de M2 garantit déjà "
                           "le trafic après chaque coupure.")
        with right:
            st.markdown("**Trafic garanti par site** · après n'importe quelle coupure")
            zones = data.zones.set_index("zone_id")
            rows = [{"Site": j, "Pointe (Gbps)": round(m1["load"][j], 2),
                     "Garanti (Gbps)": round(m4["required"][j], 2),
                     "Part garantie": round(100 * m4["required"][j] / m1["load"][j])
                     if m1["load"][j] else 0,
                     "Zones critiques": ", ".join(i for i, jj in m1["assign"].items()
                                                  if jj == j and zones.critical[i] == 1)}
                    for j in m1["opened"]]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
                "Pointe (Gbps)": st.column_config.NumberColumn(format="localized"),
                "Garanti (Gbps)": st.column_config.NumberColumn(format="localized"),
                "Part garantie": st.column_config.ProgressColumn(format="%d %%", min_value=0,
                                                                 max_value=100)})

    st.markdown("**Effet de chaque coupure** · trafic acheminable en % de la demande de pointe")
    table = tables["M4_coupures"].rename(columns={
        "lien coupe": "Lien coupé", "de": "De", "vers": "Vers",
        "sites isoles sans M4": "Sites isolés sans M4",
        "zones critiques sans service (sans M4)": "Zones critiques sans service",
        "trafic acheminable sans M4 (%)": "Trafic sans M4 (%)",
        "trafic acheminable avec M4 (%)": "Trafic avec M4 (%)",
        "M3 faisable apres coupure": "M3 faisable", "revenu M3 apres coupure (DT)": "Revenu M3 (DT)"})
    if m4["skipped"]:
        table = table.drop(columns="Trafic avec M4 (%)").rename(
            columns={"Sites isolés sans M4": "Sites isolés", "Trafic sans M4 (%)": "Trafic (%)"})
    st.dataframe(table, hide_index=True, width="stretch", height="content",
                 column_config={
                     c: st.column_config.NumberColumn(format="localized")
                     for c in ("Trafic sans M4 (%)", "Trafic avec M4 (%)", "Trafic (%)",
                               "Revenu M3 (DT)") if c in table.columns})
    st.caption("La coupure d'un lien de secours laisse intact le réseau de M2, qui achemine déjà "
               "tout le trafic : seules les coupures des liens de M2 sont listées.")

    with st.expander("Courbe coût / niveau de protection"):
        st.caption("Coût minimal des liens de secours selon la part du trafic non critique "
                   "garantie après une coupure (zones critiques toujours à 100 %). Chaque point "
                   "est une résolution de M4 sur ce scénario.")
        if st.button("Tracer la courbe"):
            with st.spinner("Résolution de M4 pour 22 niveaux de protection…"):
                ss.m4_curve = protection_curve(data, m1, m2, fibre_cost_mult=sc.fibre_cost_mult,
                                               demand_mult=sc.demand_mult)
                ss.m4_curve_for = res
        if ss.m4_curve is not None and ss.m4_curve_for is res:
            plot(charts.curve_chart(ss.m4_curve))
            failed = [r for r in ss.m4_curve if not r["ok"]]
            if failed:
                st.caption("Sans solution pour : " + ", ".join(
                    pct(r["share"], 0) for r in failed) + f". {failed[0]['message']}")


def page_optimisation():
    data = ss.data
    page_header("Optimisation", "Choisissez un scénario puis lancez M1 → M2 → M4 → M3. "
                "Chaque module utilise les résultats du précédent.")

    steps = [round(0.5 + 0.1 * i, 1) for i in range(16)]
    with st.container(border=True):
        c = st.columns([1.6, 1, 1, 1], gap="medium")
        c[0].text_input("Nom du scénario", key=kept("name", "Mon scénario"))
        c[1].select_slider("Demande", [s for s in steps if s <= 1.6],
                           format_func=factor, key=kept("demand", 1.0))
        c[2].select_slider("Budget des sites", [s for s in steps if s <= 1.5],
                           format_func=factor, key=kept("budget", 1.0))
        c[3].select_slider("Coût de la fibre", [s for s in steps if s <= 2.0],
                           format_func=factor, key=kept("fibre", 1.0))
        site_ids = list(data.sites.site_id)
        if "w_closed" in ss:
            ss.w_closed = [s for s in ss.w_closed if s in site_ids]
        elif "keep_closed" in ss:
            ss.keep_closed = [s for s in ss.keep_closed if s in site_ids]
        c2 = st.columns([1.6, 1.4, 1], gap="medium", vertical_alignment="bottom")
        c2[0].multiselect("Sites en panne", site_ids, key=kept("closed", []),
                          placeholder="Aucun : tous les sites sont disponibles")
        c2[1].selectbox("Protection contre les coupures (M4)", list(PROTECTION),
                        format_func=lambda k: PROTECTION[k][0], key=kept("protection", "qos"),
                        help="Trafic garanti sur chaque site après la coupure de n'importe quel "
                             "lien fibre. Les zones critiques sont toujours garanties à 100 %. "
                             "QoS minimale de M3 : la part minimale de chaque service (M3 reste "
                             "faisable après toute coupure).")
        go = c2[2].button("Lancer M1 → M2 → M4 → M3", type="primary", width="stretch")
        for k in ("name", "demand", "budget", "fibre", "closed", "protection"):
            keep(k)
        p = data.params
        st.caption(
            f"Budget des sites {num(p['budget_kdt'] * ss.w_budget, unit='kDT')} · "
            f"fibre {num(p['fibre_cost_kdt_per_km'] * ss.w_fibre, unit='kDT/km')} · "
            f"capacité d'un lien {num(p['link_capacity_gbps'], unit='Gbps')} · "
            f"surréservation {num(p['overbooking'], 2)}")

    if go:
        sc = Scenario(ss.w_name.strip() or "Mon scénario", ss.w_demand, ss.w_budget,
                      ss.w_fibre, list(ss.w_closed), protection=ss.w_protection)
        with st.spinner("Résolution de M1, M2, M4 puis M3…"):
            t0 = time.perf_counter()
            res = run(data, sc)
            res["wall"] = time.perf_counter() - t0
        ss.result, ss.result_data, ss.result_scenario = res, data, sc

    res = ss.result
    if not res:
        st.caption("Aucun calcul pour l'instant.")
        return
    rd, sc = ss.result_data, ss.result_scenario
    if rd is not ss.data:
        st.html('<div class="np-note">Les données ou les paramètres ont changé depuis ce calcul. '
                "Relancez-le pour en tenir compte.</div>")
    if res["error"]:
        st.error(failure_hint(res, sc, rd))
    kpi_cards(res, rd)
    solve_status(res)

    tables = result_tables(rd, res)
    m1, m2, m4, m3 = (res.get(k, {}) for k in ("m1", "m2", "m4", "m3"))
    tab_map, tab1, tab2, tab4, tab3 = st.tabs(["Carte", "M1 · Sites", "M2 · Fibre",
                                               "M4 · Sécurisation", "M3 · Bande passante"])
    with tab_map:
        show_map(charts.network_map(rd, res, sc.closed_sites), "map_result", 560)

    with tab1:
        if not m1.get("ok"):
            st.caption("M1 n'a pas de solution pour ce scénario.")
        else:
            plot(charts.site_load_chart(rd, m1))
            left, right = st.columns([1, 1], gap="large")
            with left:
                st.markdown("**Sites ouverts**")
                sites = tables["M1_sites"].rename(columns={
                    "site": "Site", "charge (Gbps)": "Charge (Gbps)",
                    "capacite (Gbps)": "Capacité (Gbps)"})
                sites["Utilisation"] = sites["Charge (Gbps)"] / sites["Capacité (Gbps)"]
                st.dataframe(sites, hide_index=True, width="stretch", column_config={
                    "Charge (Gbps)": st.column_config.NumberColumn(format="localized"),
                    "Capacité (Gbps)": st.column_config.NumberColumn(format="localized"),
                    "Utilisation": st.column_config.ProgressColumn(
                        format="percent", min_value=0, max_value=rd.params["overbooking"])})
            with right:
                n_unc = len(m1["uncovered"])
                st.markdown(f"**Rattachement des zones** · {n_unc} zone"
                            f"{'s' if n_unc > 1 else ''} non couverte{'s' if n_unc > 1 else ''}")
                st.dataframe(tables["M1_zones"].rename(
                    columns={"zone": "Zone", "nom": "Nom", "site": "Site"}),
                    hide_index=True, width="stretch", height=320)

    with tab2:
        if not m2.get("ok"):
            st.caption("M2 n'a pas été résolu pour ce scénario.")
        else:
            st.markdown(f"**{len(m2['built'])} liens construits** · "
                        f"{num(m2['km'], 1, 'km')} de fibre · coût {num(m2['cost'], unit='kDT')}")
            left, right = st.columns([1, 1], gap="large")
            with left:
                links = tables["M2_liens"].rename(columns={
                    "lien": "Lien", "de": "De", "vers": "Vers", "trafic (Gbps)": "Trafic (Gbps)"})
                links.insert(3, "Longueur (km)",
                             links["Lien"].map(rd.links.set_index("link_id").length_km))
                st.dataframe(links, hide_index=True, width="stretch", column_config={
                    "Longueur (km)": st.column_config.NumberColumn(format="localized"),
                    "Trafic (Gbps)": st.column_config.ProgressColumn(
                        format="localized", min_value=0, max_value=rd.params["link_capacity_gbps"])})
            with right:
                plot(charts.distance_chart(m2))

    with tab4:
        if not m4.get("ok"):
            st.caption("M4 n'a pas été résolu pour ce scénario.")
        else:
            m4_tab(rd, res, sc, tables)

    with tab3:
        if not m3.get("ok"):
            st.caption("M3 n'a pas été résolu pour ce scénario.")
        else:
            if m4.get("added"):
                st.caption(f"M3 partage la bande passante sur le réseau sécurisé (liens de M2 + "
                           f"{len(m4['added'])} liens de secours de M4).")
            plot(charts.bandwidth_chart(m3))
            plot(charts.duals_chart(m3))
            st.caption("Une case colorée signale un site saturé à cette période : c'est le "
                       "revenu supplémentaire (DT) qu'apporterait 1 Gbps de capacité radio en "
                       "plus sur ce site.")
            with st.expander("Détail par période et par service"):
                st.dataframe(tables["M3_periodes"].rename(columns={
                    "period": "Période", "service": "Service", "demand": "Demande (Gbps)",
                    "served": "Servi (Gbps)"}), hide_index=True, width="stretch")

    st.download_button("Exporter les résultats (Excel)", to_excel(tables), "resultats.xlsx")


# ============================================================ COMPARAISON

def page_comparer():
    data = ss.data
    page_header("Comparer des scénarios", "Chaque scénario relance M1 → M2 → M4 → M3 sur les "
                "données de la session.")
    names = [s.name for s in PRESETS]
    with st.container(border=True):
        c = st.columns([3, 1.3, 1], gap="medium", vertical_alignment="bottom")
        chosen = c[0].multiselect("Scénarios", names, format_func=scenario_label,
                                  key=kept("chosen", names))
        go = c[2].button("Lancer la comparaison", type="primary", width="stretch",
                         disabled=not chosen)
        ref_options = chosen or names
        if ss.get("w_ref") not in ref_options:
            ss.pop("w_ref", None)
        if ss.get("keep_ref") not in ref_options:
            ss.keep_ref = "Reference" if "Reference" in ref_options else ref_options[0]
        c[1].selectbox("Référence", ref_options, format_func=scenario_label,
                       key=kept("ref", ref_options[0]))
        keep("chosen")
        keep("ref")
    if go:
        with st.spinner(f"Calcul de {len(chosen)} scénarios…"):
            rows = [kpis(run(data, s)) for s in PRESETS if s.name in chosen]
        ss.comparison, ss.comparison_data = pd.DataFrame(rows), data

    df = ss.comparison
    if df is None:
        st.caption("Aucune comparaison pour l'instant.")
        return
    if ss.comparison_data is not ss.data:
        st.html('<div class="np-note">Les données ont changé depuis cette comparaison. '
                "Relancez-la pour en tenir compte.</div>")
    ref = ss.w_ref if ss.w_ref in list(df.Scenario) else df.Scenario.iloc[0]
    metrics = [k for k in KPI_LABELS if k in df.columns]
    cols = [scenario_label(s) for s in df.Scenario]
    ref_col = scenario_label(ref)
    ref_row = df[df.Scenario == ref].iloc[0]

    # tableau des valeurs
    values = pd.DataFrame(index=[kpi_label(k) for k in metrics] + ["Statut"], columns=cols)
    deltas = pd.DataFrame(index=[kpi_label(k) for k in metrics], columns=cols)
    for col, (_, row) in zip(cols, df.iterrows()):
        for k in metrics:
            _, dec, _ = KPI_LABELS[k]
            x, r = row[k], ref_row[k]
            values.loc[kpi_label(k), col] = num(x, dec)
            if col == ref_col:
                deltas.loc[kpi_label(k), col] = "référence"
            elif th.missing(x) or th.missing(r):
                deltas.loc[kpi_label(k), col] = "–"
            else:
                rel = f" ({pct(100 * (x - r) / r, 1, sign=True)})" if r else ""
                deltas.loc[kpi_label(k), col] = num(x - r, dec, sign=True) + rel
        values.loc["Statut", col] = "Infaisable" if row["Statut"] != "OK" else "Optimal"

    def style(table):
        def cell(v):
            return f"color: {th.ERROR}" if v == "Infaisable" else ""
        return (table.style
                .map(cell)
                .set_properties(subset=[ref_col], **{"background-color": th.PRIMARY_4,
                                                     "font-weight": "600"}))

    st.markdown(f"**Indicateurs par scénario** · colonne surlignée : {ref_col}")
    st.dataframe(style(values), width="stretch", height="content")
    st.markdown(f"**Écart par rapport à {ref_col}** · en valeur et en pourcentage")
    st.dataframe(style(deltas), width="stretch", height="content")

    st.write("")
    left, _ = st.columns([1, 2])
    metric = left.selectbox("Indicateur du graphique", metrics, format_func=kpi_label,
                            key=kept("metric", "Couverture (%)"))
    keep("metric")
    shown = df.assign(Scenario=cols)
    plot(charts.compare_chart(shown, metric, ref_col, title=kpi_label(metric)))
    st.download_button("Exporter la comparaison (Excel)", to_excel({"comparaison": df}),
                       "comparaison.xlsx")


# ============================================================ navigation et barre laterale

PAGES = {
    "accueil": st.Page(page_accueil, title="Accueil", default=True),
    "donnees": st.Page(page_donnees, title="Données", url_path="donnees"),
    "optimisation": st.Page(page_optimisation, title="Optimisation", url_path="optimisation"),
    "comparer": st.Page(page_comparer, title="Comparer des scénarios", url_path="comparer"),
}

st.logo(os.path.join(ASSETS, "logo.svg"), icon_image=os.path.join(ASSETS, "logo-icon.svg"),
        size="large")
current = st.navigation(list(PAGES.values()))
current.run()


def sidebar_summary():
    data = ss.data
    html = ['<div class="np-side"><hr><h4>Données chargées</h4><dl>',
            f"<dt>Zones</dt><dd>{len(data.zones)}</dd>",
            f"<dt>Sites candidats</dt><dd>{len(data.sites)}</dd>",
            f"<dt>Liens fibre</dt><dd>{len(data.links)}</dd>",
            f"<dt>Budget</dt><dd>{num(data.params['budget_kdt'], unit='kDT')}</dd></dl>",
            f'<div class="muted">{ss.source}</div><hr><h4>Dernier calcul</h4>']
    res = ss.result
    if not res:
        html.append('<div class="muted">Aucun calcul</div>')
    else:
        ok = not res["error"]
        color = th.PRIMARY if ok else th.ERROR
        html.append(f'<div class="name"><span class="dot" style="background:{color}"></span>'
                    f'{res["name"]}</div>')
        detail = "Optimal" if ok else '<span class="err">Infaisable</span>'
        if res.get("wall"):
            detail += f" · {th.seconds(res['wall'])}"
        html.append(f'<div class="muted">{detail}</div>')
        if ss.result_data is not ss.data:
            html.append('<div class="warn">Données modifiées depuis : à relancer</div>')
    html.append("</div>")
    st.sidebar.html("".join(html))


sidebar_summary()

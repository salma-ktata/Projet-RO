
"""Interface Streamlit - NetPlan 5G Tunis (version 3 modules).
Lancement : streamlit run app.py
"""

import json

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from core import charts
from core.data import Data, TABLES, check, load_excel, load_folder, load_json, to_excel
from core.pipeline import PRESETS, Scenario, kpis, result_tables, run

st.set_page_config(page_title="NetPlan 5G Tunis", layout="wide")

if "data" not in st.session_state:
    st.session_state.data = load_folder()
    st.session_state.result = None
    st.session_state.comparison = None

data = st.session_state.data

st.sidebar.title("NetPlan 5G Tunis")
page = st.sidebar.radio(
    "Menu", ["Accueil", "Données", "Optimisation", "Comparer des scénarios"])

# ---------------------------------------------------------------- ACCUEIL
if page == "Accueil":
    st.title("NetPlan 5G Tunis")
    st.write("Aide à la décision pour déployer un réseau 5G dans le Grand Tunis, en trois étapes "
             "reliées : chaque module utilise les résultats du précédent.")
    st.graphviz_chart("""digraph { rankdir=LR; node [shape=box, style="rounded,filled"];
    D [label="Données\\n(CSV, Excel, JSON)", fillcolor="#eeeeee"];
    M1 [label="M1 Sites 5G\\nPLNE", fillcolor="#d6eaf8"];
    M2 [label="M2 Réseau fibre\\nPLM + Dijkstra", fillcolor="#e8daef"];
    M3 [label="M3 Bande passante\\nPL", fillcolor="#d5f5e3"];
    D -> M1; M1 -> M2 [label="sites ouverts\\net leur charge"];
    M2 -> M3 [label="liens construits"]; M1 -> M3 [label="zones de chaque site"]; }""")
    c1, c2, c3 = st.columns(3)
    c1.info(
        "**M1** - Quels sites ouvrir, avec le budget, pour couvrir le plus d'habitants ?")
    c2.info(
        "**M2** - Quels liens fibre construire pour relier ces sites au coeur de réseau ?")
    c3.info(
        "**M3** - Quel débit servir par service et par heure pour maximiser le revenu ?")

# ---------------------------------------------------------------- DONNEES
elif page == "Données":
    st.title("Données")
    file = st.file_uploader("Importer un classeur Excel (une feuille par table) ou un fichier JSON",
                            type=["xlsx", "json"])
    if file and st.button("Importer"):
        try:
            st.session_state.data = load_excel(
                file) if file.name.endswith("xlsx") else load_json(file)
            st.success("Données importées.")
        except Exception as err:
            st.error(f"Import impossible : {err}")
    if st.button("Revenir aux données de référence"):
        st.session_state.data = load_folder()
    data = st.session_state.data
    st.download_button("Télécharger les données actuelles (Excel)",
                       to_excel(data.tables), "donnees.xlsx")

    st.subheader("Modifier les tables")
    edited = {}
    for name, tab in zip(TABLES, st.tabs(list(TABLES))):
        with tab:
            edited[name] = st.data_editor(
                data.tables[name], num_rows="dynamic", key=name)
    if st.button("Enregistrer les modifications"):
        try:
            check(edited)
            st.session_state.data = Data(edited, data.params)
            st.success("Modifications enregistrées.")
        except ValueError as err:
            st.error(str(err))
    st_folium(charts.network_map(data), height=400,
              use_container_width=True, returned_objects=[])

# ---------------------------------------------------------------- OPTIMISATION
elif page == "Optimisation":
    st.title("Optimisation")
    with st.form("scenario"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Nom du scénario", "Mon scénario")
        demand = c1.slider("Demande (x)", 0.5, 1.6, 1.0, 0.1)
        budget = c1.slider("Budget (x)", 0.5, 1.5, 1.0, 0.1)
        fibre = c2.slider("Coût de la fibre (x)", 0.5, 2.0, 1.0, 0.1)
        closed = c2.multiselect("Sites en panne", list(data.sites.site_id))
        go = st.form_submit_button("Lancer M1 → M2 → M3", type="primary")
    if go:
        st.session_state.result = run(data, Scenario(
            name, demand, budget, fibre, closed))
    res = st.session_state.result
    if res:
        if res["error"]:
            st.error(res["error"])
        k = kpis(res)
        cols = st.columns(5)
        for col, key in zip(cols, ["Couverture (%)", "Sites ouverts", "Investissement total (kDT)",
                                   "Revenu / jour (DT)", "Trafic servi (%)"]):
            col.metric(key, k.get(key, "-"))
        tables = result_tables(data, res)
        tab_map, tab1, tab2, tab3 = st.tabs(
            ["Carte", "M1 Sites", "M2 Fibre", "M3 Bande passante"])
        with tab_map:
            st_folium(charts.network_map(data, res), height=550, use_container_width=True,
                      returned_objects=[])
        if res["m1"]["ok"]:
            with tab1:
                st.plotly_chart(charts.site_load_chart(
                    data, res["m1"]), use_container_width=True)
                st.dataframe(tables["M1_zones"], use_container_width=True)
        if res.get("m2", {}).get("ok"):
            with tab2:
                st.write(
                    f"Coût : **{res['m2']['cost']:.0f} kDT** pour **{res['m2']['km']:.1f} km** de fibre.")
                st.dataframe(tables["M2_liens"], use_container_width=True)
                st.write("Distance fibre coeur → site (Dijkstra) :",
                         {j: round(d, 1) for j, d in res["m2"]["dist_km"].items()})
        if res.get("m3", {}).get("ok"):
            with tab3:
                st.plotly_chart(charts.bandwidth_chart(
                    res["m3"]), use_container_width=True)
                st.plotly_chart(charts.duals_chart(
                    res["m3"]), use_container_width=True)
                st.caption("Une case non nulle = site saturé à cette heure : c'est le revenu gagné "
                           "avec 1 Gbps de capacité en plus.")
        st.download_button("Exporter les résultats (Excel)",
                           to_excel(tables), "resultats.xlsx")

# ---------------------------------------------------------------- COMPARAISON
elif page == "Comparer des scénarios":
    st.title("Comparer des scénarios")
    chosen = st.multiselect("Scénarios", [s.name for s in PRESETS], default=[
                            s.name for s in PRESETS])
    if st.button("Lancer la comparaison", type="primary"):
        rows = [kpis(run(data, s)) for s in PRESETS if s.name in chosen]
        st.session_state.comparison = pd.DataFrame(rows)
    df = st.session_state.comparison
    if df is not None:
        table = df.set_index("Scenario").T.fillna(
            "-").astype(str).replace(r"\.0$", "", regex=True)
        st.dataframe(table, use_container_width=True)
        metric = st.selectbox("Indicateur à comparer", [
                              c for c in df.columns if c not in ("Scenario", "Statut")])
        st.plotly_chart(charts.compare_chart(
            df, metric), use_container_width=True)
        st.download_button("Exporter la comparaison (Excel)", to_excel({"comparaison": df}),
                           "comparaison.xlsx")

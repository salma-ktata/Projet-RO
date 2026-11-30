"""Page Donnees : import / export, tables modifiables, parametres, sauvegarde, apercu."""
import os

import streamlit as st

from core import charts
from core.data import Data, check, load_excel, load_folder, load_json, save_folder, to_excel
from core.theme import num

from ..common import (ROOT, column_config, flash, page_header, replace_data, show_map,
                      show_problems, ss)


def page():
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

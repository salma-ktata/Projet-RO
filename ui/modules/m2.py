"""Interface du module M2 (PLM + Dijkstra) : reseau fibre."""
import pandas as pd
import streamlit as st

from core import charts
from core.m2_fibre import solve_m2
from core.pipeline import result_tables
from core.standalone import check_loads, m1_from_loads, with_params
from core.theme import num

from ..common import (View, card, data_key, factor, kept, keep, kpi_row, model_status, note,
                      page_result, pick_source, plot, reference_chain, show_map, ss)
from .spec import ModuleSpec, from_upstream, module_header


def show_result(v):
    """Resultats de M2 : liens construits, trafic, distances coeur -> site (Dijkstra)."""
    m2 = v.res["m2"]
    st.markdown(f"**{len(m2['built'])} liens construits** · {num(m2['km'], 1, 'km')} de fibre · "
                f"coût {num(m2['cost'], unit='kDT')}")
    left, right = st.columns([1, 1], gap="large")
    with left:
        links = v.tables["M2_liens"].rename(columns={
            "lien": "Lien", "de": "De", "vers": "Vers", "trafic (Gbps)": "Trafic (Gbps)"})
        links.insert(3, "Longueur (km)", links["Lien"].map(v.data.links.set_index("link_id").length_km))
        st.dataframe(links, hide_index=True, width="stretch", column_config={
            "Longueur (km)": st.column_config.NumberColumn(format="localized"),
            "Trafic (Gbps)": st.column_config.ProgressColumn(
                format="localized", min_value=0, max_value=v.data.params["link_capacity_gbps"])})
    with right:
        plot(charts.distance_chart(m2))


def hint(res, sc, data):
    cap = num(data.params["link_capacity_gbps"], unit="Gbps")
    return ("M2 n'a pas de solution : avec " + cap + " par lien, le réseau fibre ne peut pas "
            "acheminer le trafic des sites ouverts. Pour corriger : augmentez la capacité "
            "d'un lien (Données, onglet Paramètres) ou réduisez la demande.")


def _reference_loads(m1):
    return pd.DataFrame({"Site": m1["opened"], "Charge (Gbps)": [m1["load"][j] for j in m1["opened"]]})


def page():
    """M2 seul : sites ouverts et charges de M1 (chaine de reference ou page M1), modifiables."""
    data = ss.data
    module_header(SPEC)
    ref = reference_chain()
    if not ref["m1"]["ok"]:
        st.error("M1 n'a pas de solution sur les données actuelles : il n'y a pas de sites "
                 "ouverts par défaut. " + ref["m1"]["message"])
        return
    page_m1 = page_result("m1")
    src, source, changed = pick_source("m2", [
        ("ref", "Chaîne de référence", ref),
        ("m1", "Résultat de la page M1", page_m1)])
    m1_in = source["m1"] if src == "ref" else source["res"]["m1"]
    demand = 1.0 if src == "ref" else source["demand"]
    origin = ("de la chaîne de référence" if src == "ref" else
              f"de la page M1 (demande {factor(demand)})")
    from_upstream(SPEC, f"Entrée venant de <b>M1</b> : les <b>sites ouverts</b> et leur "
                        f"<b>charge</b> (Gbps), ici ceux {origin} ({len(m1_in['opened'])} sites). "
                        "Modifiez une charge, retirez un site ou ajoutez-en un dans le tableau : "
                        "M2 cherche alors le réseau fibre le moins cher pour ces sites.")

    # tableau des charges : repart de la source quand elle change (ou quand les donnees changent)
    if changed or ss.get("m2_loads_for") is not data:
        ss.m2_loads, ss.m2_loads_for = _reference_loads(m1_in), data
        ss.m2_editor = ss.get("m2_editor", 0) + 1
    p = data.params
    with st.container(border=True):
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.markdown("**Sites ouverts et charge**")
            edited = st.data_editor(
                ss.m2_loads, num_rows="dynamic", hide_index=True, width="stretch",
                key=f"m2_loads_editor_{ss.m2_editor}", column_config={
                    "Site": st.column_config.SelectboxColumn(
                        options=list(data.sites.site_id), required=True),
                    "Charge (Gbps)": st.column_config.NumberColumn(
                        min_value=0.0, step=0.01, format="localized", required=True)})
        with right:
            fibre_key, cap_key = data_key("m2_fibre"), data_key("m2_cap")
            st.number_input("Coût de la fibre (kDT/km)", 1, 500, step=5,
                            key=kept(fibre_key, int(min(max(p["fibre_cost_kdt_per_km"], 1), 500))))
            st.number_input("Capacité d'un lien (Gbps)", 1, 100, step=1,
                            key=kept(cap_key, int(min(max(p["link_capacity_gbps"], 1), 100))))
            keep(fibre_key, cap_key)
            go = st.button("Résoudre M2", type="primary", width="stretch")
            if st.button("Revenir aux sites de M1", width="stretch"):
                ss.m2_loads = _reference_loads(m1_in)
                ss.m2_editor += 1
                st.rerun()

    if go:
        rows = edited.dropna(subset=["Site"])
        duplicated = sorted(set(rows.Site[rows.Site.duplicated()]))
        loads = dict(zip(rows["Site"], pd.to_numeric(rows["Charge (Gbps)"], errors="coerce")))
        problems = check_loads(data, loads)
        if duplicated:
            problems.append(f"site en double : {', '.join(duplicated)}")
        if problems:
            st.error("Entrées refusées : " + " ; ".join(problems) + ".")
            return
        else:
            ss.m2_loads = rows.reset_index(drop=True)      # garde la saisie ...
            ss.m2_editor += 1                              # ... et repart d'un editeur propre
            d = with_params(data, fibre_cost_kdt_per_km=ss["w_" + fibre_key],
                            link_capacity_gbps=ss["w_" + cap_key])
            m1 = m1_from_loads(data, loads, m1_in)
            ss.alone["m2"] = {"data": d, "for": data, "demand": demand,
                              "origin": "page M1" if src == "m1" else "chaîne de référence",
                              "res": {"name": "M2 seul", "error": None, "m1": m1,
                                      "m2": solve_m2(d, m1)}}
            st.rerun()

    out = ss.alone.get("m2")
    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M2 ».")
        return
    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")
    d, res = out["data"], out["res"]
    m1, m2 = res["m1"], res["m2"]
    model_status("M2", m2)
    if not m2["ok"]:
        st.error(m2["message"] + " Pour corriger : augmentez la capacité d'un lien ou réduisez "
                 "les charges des sites.")
        return
    far = max(m2["dist_km"], key=lambda j: m2["dist_km"][j] or 0)
    kpi_row([
        card("m2", "Liens construits", num(len(m2["built"])), "",
             f"pour {len(m1['opened'])} sites · {num(sum(m1['load'].values()), 1, 'Gbps')}"),
        card("m2", "Fibre", num(m2["km"], 1), "km", f"{len(d.links)} liens possibles"),
        card("m2", "Coût de la fibre", num(m2["cost"]), "kDT",
             f"{num(d.params['fibre_cost_kdt_per_km'], unit='kDT/km')}"),
        card("m2", "Distance max", num(m2["dist_km"][far], 1), "km", f"coeur → {far} (Dijkstra)"),
    ])
    tab_res, tab_map = st.tabs(["Résultats", "Carte"])
    with tab_res:
        show_result(View(d, res, result_tables(d, {"name": "", "error": None, "m2": m2}), key="m2"))
    with tab_map:
        show_map(charts.network_map(d, res), "map_m2", 520)


SPEC = ModuleSpec(
    key="m2", title="Réseau fibre", tab="M2 · Fibre", model="PLM + Dijkstra",
    question="Quels liens fibre construire pour relier ces sites au coeur de réseau au moindre "
             "coût ?",
    output="liens construits, trafic, distances",
    inputs=(("m1", "sites ouverts\net leur charge"),),
    show_result=show_result, page=page, hint=hint, url="module-m2")

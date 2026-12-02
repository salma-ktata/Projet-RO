"""Interface du module M1 (PLNE) : choix des sites d'antennes."""
import streamlit as st

from core import charts
from core.data import with_total_demand
from core.m1_sites import solve_m1
from core.pipeline import result_tables
from core.standalone import with_params
from core.theme import num

from ..common import (View, card, data_key, factor, kept, keep, kpi_row, model_status, note,
                      plot, show_map, ss)
from .spec import ModuleSpec, from_upstream, module_header


def show_result(v):
    """Resultats de M1 : charge des sites ouverts, sites, rattachement des zones."""
    m1 = v.res["m1"]
    plot(charts.site_load_chart(v.data, m1))
    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown("**Sites ouverts**")
        sites = v.tables["M1_sites"].rename(columns={
            "site": "Site", "charge (Gbps)": "Charge (Gbps)", "capacite (Gbps)": "Capacité (Gbps)"})
        sites["Utilisation"] = sites["Charge (Gbps)"] / sites["Capacité (Gbps)"]
        st.dataframe(sites, hide_index=True, width="stretch", column_config={
            "Charge (Gbps)": st.column_config.NumberColumn(format="localized"),
            "Capacité (Gbps)": st.column_config.NumberColumn(format="localized"),
            "Utilisation": st.column_config.ProgressColumn(
                format="percent", min_value=0, max_value=v.data.params["overbooking"])})
    with right:
        n_unc = len(m1["uncovered"])
        st.markdown(f"**Rattachement des zones** · {n_unc} zone"
                    f"{'s' if n_unc > 1 else ''} non couverte{'s' if n_unc > 1 else ''}")
        st.dataframe(v.tables["M1_zones"].rename(
            columns={"zone": "Zone", "nom": "Nom", "site": "Site"}),
            hide_index=True, width="stretch", height=320)


def hint(res, sc, data):
    budget = data.params["budget_kdt"] * sc.budget_mult
    fixes = [f"augmentez le budget (actuellement {num(budget, unit='kDT')})"]
    if sc.closed_sites:
        fixes.append(f"retirez {', '.join(sc.closed_sites)} des sites en panne")
    if sc.demand_mult > 1:
        fixes.append("réduisez la demande (la capacité des sites limite la couverture)")
    return ("M1 n'a pas de solution : au moins une zone critique ne peut pas être couverte. "
            "Pour corriger : " + ", ou ".join(fixes) + ".")


def page():
    """M1 seul : aucune entree d'un autre module, seulement les donnees et les parametres."""
    data = ss.data
    module_header(SPEC)
    from_upstream(SPEC, "M1 est le premier module : il part directement des <b>données</b> "
                        "(zones, sites candidats) et des paramètres. Réglez-les ci-dessous sans "
                        "modifier les données de la session.")
    p = data.params
    steps = [round(0.5 + 0.1 * i, 1) for i in range(12)]
    with st.container(border=True):
        c = st.columns([1, 1, 1, 1.6], gap="medium")
        c[0].select_slider("Demande", steps, format_func=factor, key=kept("m1_demand", 1.0))
        budget_key, over_key = data_key("m1_budget"), data_key("m1_over")
        c[1].number_input("Budget des sites (kDT)", 100, 20000, step=100,
                          key=kept(budget_key, int(min(max(p["budget_kdt"], 100), 20000))))
        c[2].number_input("Surréservation", 1.0, 3.0, step=0.05, format="%.2f",
                          key=kept(over_key, float(min(max(p["overbooking"], 1.0), 3.0))))
        site_ids = list(data.sites.site_id)
        if "w_m1_closed" in ss:
            ss.w_m1_closed = [s for s in ss.w_m1_closed if s in site_ids]
        c[3].multiselect("Sites en panne", site_ids, key=kept("m1_closed", []),
                         placeholder="Aucun")
        keep("m1_demand", "m1_closed", budget_key, over_key)
        go = st.button("Résoudre M1", type="primary")

    if go:
        d = with_params(data, budget_kdt=ss["w_" + budget_key], overbooking=ss["w_" + over_key])
        m1 = solve_m1(with_total_demand(d), demand_mult=ss.w_m1_demand, closed_sites=list(ss.w_m1_closed))
        ss.alone["m1"] = {"data": d, "for": data, "closed": list(ss.w_m1_closed),
                          "demand": ss.w_m1_demand,
                          "res": {"name": "M1 seul", "error": None, "m1": m1}}

    out = ss.alone.get("m1")
    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M1 ».")
        return
    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")
    d, res = out["data"], out["res"]
    m1 = res["m1"]
    model_status("M1", m1)
    if not m1["ok"]:
        st.error(m1["message"] + " Pour corriger : augmentez le budget, retirez des sites en "
                 "panne ou réduisez la demande.")
        return
    kpi_row([
        card("m1", "Couverture", num(m1["coverage_pct"], 1), "%",
             f"{num(m1['covered_pop'])} k sur {num(d.zones.population_k.sum())} k hab."),
        card("m1", "Sites ouverts", num(len(m1["opened"])), "", f"sur {len(d.sites)} candidats"),
        card("m1", "Coût des sites", num(m1["cost"]), "kDT",
             f"budget {num(d.params['budget_kdt'], unit='kDT')}"),
        card("m1", "Zones non couvertes", num(len(m1["uncovered"])), "",
             ", ".join(m1["uncovered"][:6]) or "toutes couvertes"),
    ])
    tab_res, tab_map = st.tabs(["Résultats", "Carte"])
    with tab_res:
        show_result(View(d, res, result_tables(d, res), key="m1"))
    with tab_map:
        show_map(charts.network_map(d, res, out["closed"]), "map_m1", 520)


SPEC = ModuleSpec(
    key="m1", title="Sites 5G", tab="M1 · Sites", model="PLNE",
    question="Quels sites ouvrir, dans le budget, pour couvrir le plus d'habitants ?",
    output="sites ouverts, zones rattachées, charge de chaque site",
    inputs=(("D", ""),),
    show_result=show_result, page=page, hint=hint, url="module-m1")

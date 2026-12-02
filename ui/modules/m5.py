
"""Interface du module M5 : optimisation energetique et batteries."""

import streamlit as st

from core.m5_energie import solve_m5
from core.pipeline import result_tables
from core.theme import num

from ..common import (
    View, card, kpi_row, model_status, note, page_result,
    pick_source, reference_chain, ss,
)
from .spec import ModuleSpec, from_upstream, module_header


def show_result(v):
    """Affiche les resultats energetiques de M5."""
    m5 = v.res["m5"]

    st.markdown(
        f"**Cout energetique journalier : {num(m5['cost'], unit='DT')}** "
        f"· Economie de {num(m5['saving_pct'], 2, '%')} grace aux batteries"
    )

    periods = v.tables["M5_energie"]

    left, right = st.columns([3, 2], gap="large")

    with left:
        st.markdown("**Consommation et achat d'energie par periode**")
        st.dataframe(periods, hide_index=True, width="stretch")

    with right:
        st.markdown("**Cout energetique par periode**")
        chart_data = periods.set_index("label")[["cost_dt"]]
        st.bar_chart(chart_data)


def hint(res, sc, data):
    return (
        "M5 ne peut pas optimiser le cout energetique. "
        "Verifiez les parametres energetiques, les prix et les periodes "
        "dans les donnees du projet."
    )


def page():
    """M5 seul : optimisation energetique des sites ouverts par M1."""

    data = ss.data
    module_header(SPEC)

    ref = reference_chain()

    if not ref["m1"]["ok"]:
        st.error(
            "M1 n'a pas de solution sur les donnees actuelles : "
            + ref["m1"]["message"]
        )
        return

    page_m1 = page_result("m1")

    src, source, changed = pick_source("m5", [
        ("ref", "Chaine de reference", ref),
        ("m1", "Resultat de la page M1", page_m1),
    ])

    m1_in = source["m1"] if src == "ref" else source["res"]["m1"]
    demand = 1.0 if src == "ref" else source["demand"]

    origin = (
        "de la chaine de reference"
        if src == "ref"
        else "de la page M1"
    )

    from_upstream(
        SPEC,
        f"Entree venant de <b>M1</b> : les <b>{len(m1_in['opened'])} sites "
        f"ouverts</b> et leur affectation, ici ceux {origin}. "
        "M5 optimise ensuite les achats d'electricite et l'utilisation "
        "des batteries selon les prix des differentes periodes."
    )

    st.markdown("**Parametres energetiques**")
    p = data.params["energy"]

    left, right = st.columns(2)

    with left:
        st.metric("Puissance au repos", f"{p['idle_kw']} kW")
        st.metric("Consommation par Gbps", f"{p['kw_per_gbps']} kW/Gbps")

    with right:
        st.metric("Capacite de la batterie", f"{p['battery_kwh']} kWh")
        st.metric("Puissance de la batterie", f"{p['battery_kw']} kW")

    st.caption(f"Demande utilisee : {demand:.2f} × la demande de reference")

    go = st.button(
        "Lancer l'optimisation M5",
        type="primary",
        width="stretch",
    )

    if go:
        m5 = solve_m5(data, m1_in, demand_mult=demand)

        ss.alone["m5"] = {
            "data": data,
            "for": data,
            "demand": demand,
            "res": {
                "name": "M5 seul",
                "error": None if m5["ok"] else m5.get("message"),
                "m1": m1_in,
                "m5": m5,
            },
        }

        st.rerun()

    out = ss.alone.get("m5")

    if not out:
        st.info("Cliquez sur « Lancer l'optimisation M5 » pour commencer.")
        return

    if out["for"] is not ss.data:
        note("Les donnees ont change depuis ce calcul. Relancez l'optimisation.")

    d = out["data"]
    res = out["res"]
    m5 = res["m5"]

    model_status("M5", m5)

    if not m5["ok"]:
        st.error(m5.get("message", "Erreur pendant l'optimisation M5."))
        return

    saving = m5["cost_without_battery"] - m5["cost"]

    kpi_row([
        card(
            "m5", "Cout avec batteries",
            num(m5["cost"]), "DT/jour",
            "Cout optimise de l'energie"
        ),
        card(
            "m5", "Cout sans batteries",
            num(m5["cost_without_battery"]), "DT/jour",
            "Achat direct de toute l'energie"
        ),
        card(
            "m5", "Economie realisee",
            num(m5["saving_pct"], 2), "%",
            f"{num(saving, 2)} DT economises par jour"
        ),
    ])

    show_result(
        View(
            d,
            res,
            result_tables(d, res),
            key="m5",
        )
    )


SPEC = ModuleSpec(
    key="m5",
    title="Optimisation energetique",
    tab="M5 · Energie",
    model="Optimisation lineaire avec batteries",
    question=(
        "Comment minimiser le cout energetique du reseau "
        "en utilisant le stockage par batteries ?"
    ),
    output="cout energetique, economies et utilisation des batteries",
    inputs=(("m1", "sites ouverts et affectation"),),
    show_result=show_result,
    page=page,
    hint=hint,
    url="module-m5",
)

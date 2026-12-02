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

# colonnes du tableau par periode -> libelles affiches
COLUMNS = {"label": "Période", "price": "Prix (DT/kWh)", "energy_kwh": "Besoin (kWh)",
           "buy_kwh": "Achat (kWh)", "charge_kwh": "Charge batterie (kWh)",
           "discharge_kwh": "Décharge batterie (kWh)", "cost_dt": "Coût (DT)"}


def show_result(v):
    """Affiche les resultats energetiques de M5."""
    m5 = v.res["m5"]

    st.markdown(
        f"**Coût énergétique journalier : {num(m5['cost'], unit='DT')}** "
        f"· Économie de {num(m5['saving_pct'], 2, '%')} grâce aux batteries"
    )

    periods = v.tables["M5_energie"].rename(columns=COLUMNS)[list(COLUMNS.values())]

    left, right = st.columns([3, 2], gap="large")

    with left:
        st.markdown("**Consommation et achat d'énergie par période**")
        st.dataframe(periods, hide_index=True, width="stretch")

    with right:
        st.markdown("**Coût énergétique par période**")
        chart_data = periods.set_index("Période")[["Coût (DT)"]]
        st.bar_chart(chart_data)


def hint(res, sc, data):
    return (
        "M5 ne peut pas optimiser le coût énergétique. "
        "Vérifiez les paramètres énergétiques, les prix et les périodes "
        "dans les données du projet."
    )


def page():
    """M5 seul : optimisation energetique des sites ouverts par M1."""

    data = ss.data
    module_header(SPEC)

    ref = reference_chain()

    if not ref["m1"]["ok"]:
        st.error(
            "M1 n'a pas de solution sur les données actuelles : "
            + ref["m1"]["message"]
        )
        return

    page_m1 = page_result("m1")

    src, source, changed = pick_source("m5", [
        ("ref", "Chaîne de référence", ref),
        ("m1", "Résultat de la page M1", page_m1),
    ])

    m1_in = source["m1"] if src == "ref" else source["res"]["m1"]
    demand = 1.0 if src == "ref" else source["demand"]

    origin = (
        "de la chaîne de référence"
        if src == "ref"
        else "de la page M1"
    )

    from_upstream(
        SPEC,
        f"Entrée venant de <b>M1</b> : les <b>{len(m1_in['opened'])} sites "
        f"ouverts</b> et leur affectation, ici ceux {origin}. "
        "M5 optimise ensuite les achats d'électricité et l'utilisation "
        "des batteries selon les prix des différentes périodes."
    )

    st.markdown("**Paramètres énergétiques**")
    p = data.params["energy"]

    left, right = st.columns(2)

    with left:
        st.metric("Puissance au repos", f"{p['idle_kw']} kW")
        st.metric("Consommation par Gbps", f"{p['kw_per_gbps']} kW/Gbps")

    with right:
        st.metric("Capacité de la batterie", f"{p['battery_kwh']} kWh")
        st.metric("Puissance de la batterie", f"{p['battery_kw']} kW")

    st.caption(f"Demande utilisée : {num(demand, 2)} × la demande de référence")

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
        note("Les données ont changé depuis ce calcul. Relancez l'optimisation.")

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
            "m5", "Coût avec batteries",
            num(m5["cost"]), "DT/jour",
            "Coût optimisé de l'énergie"
        ),
        card(
            "m5", "Coût sans batteries",
            num(m5["cost_without_battery"]), "DT/jour",
            "Achat direct de toute l'énergie"
        ),
        card(
            "m5", "Économie réalisée",
            num(m5["saving_pct"], 2), "%",
            f"{num(saving, 2)} DT économisés par jour"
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
    title="Énergie",
    tab="M5 · Énergie",
    model="PL",
    question=(
        "Comment minimiser le coût énergétique du réseau "
        "en utilisant le stockage par batteries ?"
    ),
    output="coût énergétique, économies et utilisation des batteries",
    inputs=(("m1", "sites ouverts\net affectation"),),
    show_result=show_result,
    page=page,
    hint=hint,
    url="module-m5",
)

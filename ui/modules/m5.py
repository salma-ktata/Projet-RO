"""Interface du module M5 : optimisation energetique et batteries."""

import plotly.graph_objects as go
import streamlit as st

from core import theme as th
from core.m5_energie import DEFAULTS, solve_m5
from core.pipeline import result_tables
from core.theme import num

from ..common import (
    View, card, data_key, keep, kept, kpi_row, model_status, note, page_result,
    pick_source, plot, reference_chain, ss,
)
from .spec import ModuleSpec, from_upstream, module_header

# colonnes du tableau par periode -> libelles affiches
COLUMNS = {"label": "Période", "price": "Prix (DT/kWh)", "energy_kwh": "Besoin (kWh)",
           "buy_kwh": "Achat (kWh)", "charge_kwh": "Charge batterie (kWh)",
           "discharge_kwh": "Décharge batterie (kWh)", "cost_dt": "Coût (DT)"}

# parametres modifiables sur la page : cle de params.json -> (libelle, min, max, pas)
INPUTS = {
    "idle_kw": ("Consommation au repos (kW)", 0.0, 50.0, 0.5),
    "kw_per_gbps": ("Consommation par Gbps (kW)", 0.0, 20.0, 0.1),
    "battery_kwh": ("Capacité d'une batterie (kWh)", 0.0, 500.0, 5.0),
    "battery_kw": ("Puissance d'une batterie (kW)", 0.0, 200.0, 1.0),
    "efficiency": ("Rendement des batteries", 0.1, 1.0, 0.05),
}


def cost_chart(periods):
    """Cout de l'energie achetee par periode, avec le prix de l'electricite sous chaque periode."""
    labels = [f"{p}<br>{num(price, 2, 'DT/kWh')}"
              for p, price in zip(periods["Période"], periods["Prix (DT/kWh)"])]
    fig = go.Figure()
    fig.add_bar(x=labels, y=periods["Coût (DT)"], marker_color=th.MODULE_COLORS["m5"],
                text=[num(c, unit="DT") for c in periods["Coût (DT)"]], textposition="outside",
                hovertemplate="%{x} : %{y:.2f} DT<extra></extra>")
    fig.update_layout(template=th.TEMPLATE, height=360, showlegend=False,
                      title="M5 · Coût de l'énergie achetée par période",
                      yaxis=dict(title="DT", range=[0, periods["Coût (DT)"].max() * 1.25 or 1]))
    return fig


def show_result(v):
    """Affiche les resultats energetiques de M5."""
    m5 = v.res["m5"]

    st.markdown(
        f"**Coût énergétique journalier : {num(m5['cost'], unit='DT')}** "
        f"· Économie de {num(m5['saving_pct'], 1, '%')} grâce aux batteries"
    )

    periods = v.tables["M5_energie"].rename(columns=COLUMNS)[list(COLUMNS.values())]

    plot(cost_chart(periods))
    st.markdown("**Consommation et achat d'énergie par période**")
    st.dataframe(periods, hide_index=True, width="stretch", column_config={
        col: st.column_config.NumberColumn(format="localized")
        for col in list(COLUMNS.values())[1:]})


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
        "des batteries selon les prix des différentes périodes. Valeurs par défaut : "
        "section <code>energy</code> de <code>params.json</code>."
    )

    # parametres energetiques modifiables (valeurs par defaut lues dans params.json)
    p = {**DEFAULTS, **data.params.get("energy", {})}
    keys = {name: data_key(f"m5_{name}") for name in INPUTS}
    with st.container(border=True):
        c = st.columns(3, gap="medium", vertical_alignment="bottom")
        for i, (name, (label, lo, hi, step)) in enumerate(INPUTS.items()):
            c[i % 3].number_input(label, lo, hi, step=step,
                                  key=kept(keys[name], min(max(float(p[name]), lo), hi)))
        go_ = c[2].button("Résoudre M5", type="primary", width="stretch")
        keep(*keys.values())
        st.caption(f"Demande utilisée : {num(demand, 2)} × la demande de référence"
                   + ("" if src == "ref" else " (choisie sur la page M1)"))

    if go_:
        m5 = solve_m5(data, m1_in, demand_mult=demand,
                      **{name: ss["w_" + key] for name, key in keys.items()})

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

    out = ss.alone.get("m5")

    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M5 ».")
        return

    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")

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
            num(m5["saving_pct"], 1), "%",
            f"{num(saving)} DT économisés par jour"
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

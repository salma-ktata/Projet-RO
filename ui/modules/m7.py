"""Interface du module M7 (PLM) : extension de la capacite radio sur plusieurs annees."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import theme as th
from core.m3_bandwidth import solve_m3
from core.m7_extension import DEFAULTS, expanded_data, solve_m7
from core.pipeline import network
from core.theme import num

from ..common import (View, card, data_key, kept, keep, kpi_row, model_status, note, page_result,
                      pick_source, plot, reference_chain, ss)
from .spec import ModuleSpec, from_upstream, module_header


def plan_chart(m7):
    """Investissement de chaque annee (barres), budget annuel (ligne), sites etendus (texte)."""
    color = th.MODULE_COLORS["m7"]
    years = [f"Année {r['annee']}" for r in m7["plan"]]
    costs = [r["cout (kDT)"] for r in m7["plan"]]
    sites = [", ".join(r["sites etendus"]) or "aucune intervention" for r in m7["plan"]]
    budget = m7["params"]["budget_kdt_per_year"]

    fig = go.Figure()
    fig.add_bar(x=years, y=costs, name="Investissement", marker_color=color,
                text=sites, textposition="outside")
    fig.add_scatter(x=years, y=[budget] * len(years), mode="lines", name="Budget annuel",
                    line=dict(color=th.TEXT, dash="dash"))
    fig.update_layout(template=th.TEMPLATE, height=380,
                      title="M7 · Investissement par année",
                      yaxis_title="kDT",
                      legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
                      yaxis_range=[0, (max([budget] + costs) * 1.25) or 1])
    return fig


def show_result(v):
    """Resultats de M7 : plan d'extension, puis M3 relance la derniere annee avec ces capacites."""
    m7, res = v.res["m7"], v.res
    last = m7["plan"][-1]
    st.markdown(f"**{num(m7['cost'], 1, 'kDT')} sur {len(m7['plan'])} ans** · demande × "
                f"{num(m7['demand_growth'], 2)} à la fin · budget de "
                f"{num(m7['params']['budget_kdt_per_year'], 0, 'kDT')} par an")
    left, right = st.columns([3, 2], gap="large")
    with left:
        plot(plan_chart(m7))
    with right:
        st.markdown("**Plan d'extension**")
        st.dataframe(pd.DataFrame([{"Année": r["annee"], "Sites": ", ".join(r["sites etendus"]) or "–",
                                    "Ajout (Gbps)": r["capacite ajoutee (Gbps)"],
                                    "Coût (kDT)": r["cout (kDT)"]} for r in m7["plan"]]),
                     hide_index=True, width="stretch")
    st.markdown(f"Trafic de pointe perdu l'année {last['annee']} : "
                f"**{num(last['trafic perdu (Gbps)'], 2, 'Gbps')}** avec l'extension, contre "
                f"{num(m7['lost_without'][last['annee']], 2, 'Gbps')} sans extension.")

    # retour vers M3 : revenu de la derniere annee sans puis avec les nouvelles capacites
    m2, m4 = res.get("m2"), res.get("m4")
    if m2 and m2.get("ok"):
        net = network(m2, m4 or {})
        demand = v.demand_mult * m7["demand_growth"]     # scenario x croissance sur les annees
        before = solve_m3(v.data, res["m1"], net, demand)
        after = solve_m3(expanded_data(v.data, m7), res["m1"], net, demand)
        if before["ok"] and after["ok"]:
            st.markdown(f"**M3 relancé pour l'année {last['annee']}** : revenu "
                        f"{num(before['revenue'], 0)} → **{num(after['revenue'], 0)} DT par jour**, "
                        f"trafic servi {num(before['served_pct'], 1, '%')} → "
                        f"**{num(after['served_pct'], 1, '%')}**")
        else:
            st.caption("M3 n'a pas de solution avec la demande de la dernière année.")
    else:
        st.caption("Le retour vers M3 (revenu de la dernière année) demande le réseau fibre de la "
                   "chaîne : choisissez la chaîne de référence comme source.")


def hint(res, sc, data):
    return res["m7"]["message"]


def page():
    """M7 seul : sites de M1 (et reseau de la chaine de reference pour le retour vers M3)."""
    data = ss.data
    module_header(SPEC)
    ref = reference_chain()
    if not ref["m1"]["ok"]:
        st.error("M1 n'a pas de solution sur les données actuelles. " + ref["m1"]["message"])
        return
    src, source, _ = pick_source("m7", [("ref", "Chaîne de référence", ref),
                                        ("m1", "Résultat de la page M1", page_result("m1"))])
    if src == "ref":
        m1, m2, m4 = source["m1"], source.get("m2"), source.get("m4")
    else:
        m1, m2, m4 = source["res"]["m1"], None, None   # page M1 seule : pas de reseau fibre
    from_upstream(SPEC, f"Entrées venant de <b>M1</b> ({len(m1['opened'])} sites ouverts et leur "
                  "charge de pointe). Le réseau fibre de la chaîne de référence sert au retour "
                  "vers <b>M3</b>. Coûts, croissance et budget : section <code>expansion</code> "
                  "de <code>params.json</code>.")

    p = {**DEFAULTS, **data.params.get("expansion", {})}
    with st.container(border=True):
        c = st.columns([1, 1, 1], gap="medium", vertical_alignment="bottom")
        growth_key, budget_key = data_key("m7_growth"), data_key("m7_budget")
        c[0].number_input("Croissance de la demande (% par an)", 0.0, 100.0, step=1.0,
                          key=kept(growth_key, float(p["growth_pct"])))
        c[1].number_input("Budget annuel (kDT)", 0.0, 1000.0, step=10.0,
                          key=kept(budget_key, float(p["budget_kdt_per_year"])))
        go_ = c[2].button("Résoudre M7", type="primary", width="stretch")
        keep(growth_key, budget_key)

    if go_:
        m7 = solve_m7(data, m1, growth_pct=ss["w_" + growth_key],
                      budget_kdt_per_year=ss["w_" + budget_key])
        ss.alone["m7"] = {"data": data, "for": data, "res": {
            "name": "M7 seul", "error": None if m7["ok"] else m7["message"],
            "m1": m1, "m2": m2, "m4": m4, "m7": m7}}

    out = ss.alone.get("m7")
    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M7 ».")
        return
    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")
    m7 = out["res"]["m7"]
    model_status("M7", m7)
    if not m7["ok"]:
        st.error(m7["message"])
        return
    last = m7["plan"][-1]
    extended = {j for r in m7["plan"] for j in r["sites etendus"]}
    kpi_row([card("m7", "Coût de l'extension", num(m7["cost"], 1), "kDT",
                  f"sur {len(m7['plan'])} ans"),
             card("m7", "Sites étendus", str(len(extended)), "",
                  f"{num(sum(r['capacite ajoutee (Gbps)'] for r in m7['plan']), 2)} Gbps ajoutés"),
             card("m7", "Trafic perdu", num(last["trafic perdu (Gbps)"], 2), "Gbps",
                  f"année {last['annee']} · sans extension : "
                  f"{num(m7['lost_without'][last['annee']], 2)} Gbps")])
    show_result(View(out["data"], out["res"], {}, key="m7"))


SPEC = ModuleSpec(
    key="m7", title="Extension", tab="M7 · Extension", model="PLM",
    question="Quels sites étendre, quelle année et de combien, pour suivre la croissance de la "
             "demande avec un budget annuel ?",
    output="plan d'extension par année ; nouvelles capacités renvoyées à M3",
    inputs=(("m1", "charge\ndes sites"),),
    show_result=show_result, page=page, hint=hint, url="module-m7")

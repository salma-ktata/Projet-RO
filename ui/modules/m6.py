"""Interface du module M6 (PLNE) : tournee de maintenance d'un technicien."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import theme as th
from core.m6_maintenance import CORE, DEFAULTS, solve_m6
from core.theme import num

from ..common import (View, card, data_key, kept, keep, kpi_row, model_status, note, page_result,
                      pick_source, plot, reference_chain, ss)
from .spec import ModuleSpec, from_upstream, module_header


def tour_chart(data, m6):
    """Carte schematique : tournee (ligne), sites visites, sites remis a plus tard, coeur."""
    sites = data.sites.set_index("site_id")
    core = data.params["core"]
    pos = {CORE: (core["lat"], core["lon"])}
    pos.update({j: (sites.lat[j], sites.lon[j]) for j in m6["priority"]})
    color = th.MODULE_COLORS["m6"]

    fig = go.Figure()
    # la tournee : coeur -> sites dans l'ordre -> coeur
    fig.add_scatter(x=[pos[s][1] for s in m6["tour"]], y=[pos[s][0] for s in m6["tour"]],
                    mode="lines", line=dict(color=color, width=2), name="Tournée",
                    hoverinfo="skip")
    for names, label, col in ((m6["visited"], "Visité", color),
                              (m6["skipped"], "Non visité", th.NEUTRAL_LIGHT)):
        fig.add_scatter(x=[pos[s][1] for s in names], y=[pos[s][0] for s in names],
                        mode="markers+text", name=label, marker=dict(color=col, size=11),
                        text=[f"{s} (p{m6['priority'][s]})" for s in names],
                        textposition="top center")
    fig.add_scatter(x=[pos[CORE][1]], y=[pos[CORE][0]], mode="markers+text", name="Coeur",
                    marker=dict(color=th.TEXT, size=13, symbol="square"),
                    text=["CORE"], textposition="bottom right")
    fig.update_layout(template=th.TEMPLATE, height=420,
                      title=f"M6 · Tournée de la journée ({num(m6['km'], 1)} km, "
                            f"{num(m6['hours'], 1)} h)",
                      xaxis_title="Longitude", yaxis_title="Latitude")
    return fig


def show_result(v):
    """Resultats de M6 : sites visites dans l'ordre, sites remis a plus tard."""
    m6 = v.res["m6"]
    st.markdown(f"**{len(m6['visited'])} sites visités sur {len(m6['priority'])}** en "
                f"{num(m6['hours'], 1, 'h')} (journée de {num(m6['params']['workday_h'], 1, 'h')}) · "
                f"remis à plus tard : {', '.join(m6['skipped']) or 'aucun'}")
    left, right = st.columns([2, 1], gap="large")
    with left:
        plot(tour_chart(v.data, m6))
    with right:
        st.markdown("**Ordre de visite** · priorité 3 = zone critique, 2 = saturé (M3)")
        st.dataframe(pd.DataFrame([{"Ordre": k, "Site": j, "Priorité": m6["priority"][j]}
                                   for k, j in enumerate(m6["visited"], 1)]),
                     hide_index=True, width="stretch")


def hint(res, sc, data):
    return res["m6"]["message"]


def page():
    """M6 seul : sites de M1 (et saturation de M3 si on part de la chaine de reference)."""
    data = ss.data
    module_header(SPEC)
    ref = reference_chain()
    if not ref["m1"]["ok"]:
        st.error("M1 n'a pas de solution sur les données actuelles. " + ref["m1"]["message"])
        return
    src, source, _ = pick_source("m6", [("ref", "Chaîne de référence", ref),
                                        ("m1", "Résultat de la page M1", page_result("m1"))])
    if src == "ref":
        m1, m3 = source["m1"], source.get("m3")
    else:
        m1, m3 = source["res"]["m1"], None   # page M1 seule : pas de sites satures (priorite 2)
    from_upstream(SPEC, f"Entrées venant de <b>M1</b> ({len(m1['opened'])} sites ouverts, zones "
                  "critiques) et de <b>M3</b> (sites saturés : priorité 2). Vitesse, durée de "
                  "visite et journée : section <code>maintenance</code> de <code>params.json</code>.")

    p = {**DEFAULTS, **data.params.get("maintenance", {})}
    with st.container(border=True):
        c = st.columns([1, 1, 1], gap="medium", vertical_alignment="bottom")
        day_key, visit_key = data_key("m6_day"), data_key("m6_visit")
        c[0].number_input("Durée de la journée (h)", 0.5, 24.0, step=0.5,
                          key=kept(day_key, float(p["workday_h"])))
        c[1].number_input("Durée d'une visite (h)", 0.0, 4.0, step=0.25,
                          key=kept(visit_key, float(p["visit_h"])))
        go_ = c[2].button("Résoudre M6", type="primary", width="stretch")
        keep(day_key, visit_key)

    if go_:
        m6 = solve_m6(data, m1, m3, workday_h=ss["w_" + day_key], visit_h=ss["w_" + visit_key])
        ss.alone["m6"] = {"data": data, "for": data, "res": {
            "name": "M6 seul", "error": None if m6["ok"] else m6["message"],
            "m1": m1, "m3": m3, "m6": m6}}

    out = ss.alone.get("m6")
    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M6 ».")
        return
    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")
    m6 = out["res"]["m6"]
    model_status("M6", m6)
    if not m6["ok"]:
        st.error(m6["message"])
        return
    kpi_row([card("m6", "Sites visités", f"{len(m6['visited'])}/{len(m6['priority'])}", "",
                  f"{num(m6['km'], 1)} km parcourus"),
             card("m6", "Temps utilisé", num(m6["hours"], 1), "h",
                  f"sur {num(m6['params']['workday_h'], 1)} h")])
    show_result(View(out["data"], out["res"], {}, key="m6"))


SPEC = ModuleSpec(
    key="m6", title="Maintenance", tab="M6 · Maintenance", model="PLNE",
    question="Quels sites un technicien doit-il visiter dans sa journée, et dans quel ordre, "
             "pour traiter d'abord les sites prioritaires ?",
    output="ordre de visite, sites remis à plus tard, durée de la tournée",
    inputs=(("m1", "sites et zones\ncritiques"), ("m3", "sites\nsaturés")),
    show_result=show_result, page=page, hint=hint, url="module-m6")
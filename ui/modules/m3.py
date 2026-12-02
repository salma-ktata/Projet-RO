"""Interface du module M3 (PL) : partage de la bande passante."""
import streamlit as st

from core import charts
from core.data import check
from core.m3_bandwidth import solve_m3
from core.pipeline import result_tables
from core.standalone import network_from_links, unreachable_sites, with_tables
from core.theme import num

from ..common import (View, card, column_config, factor, kept, keep, kpi_row, model_status, note,
                      page_result, pick_source, plot, reference_chain, show_map, show_problems,
                      ss)
from .spec import ModuleSpec, from_upstream, module_header


def show_result(v):
    """Resultats de M3 : trafic servi par periode, valeurs duales, detail."""
    m3, m4 = v.res["m3"], v.res.get("m4", {})
    if m4.get("added"):
        st.caption(f"M3 partage la bande passante sur le réseau sécurisé (liens de M2 + "
                   f"{len(m4['added'])} liens de secours de M4).")
    plot(charts.bandwidth_chart(m3))
    plot(charts.duals_chart(m3))
    st.caption("Une case colorée signale un site saturé à cette période : c'est le revenu "
               "supplémentaire (DT) qu'apporterait 1 Gbps de capacité radio en plus sur ce site.")
    with st.expander("Détail par période et par service"):
        st.dataframe(v.tables["M3_periodes"].rename(columns={
            "period": "Période", "service": "Service", "demand": "Demande (Gbps)",
            "served": "Servi (Gbps)"}), hide_index=True, width="stretch")


def hint(res, sc, data):
    return ("M3 n'a pas de solution : la part minimale de chaque service ne peut pas être servie "
            "avec les capacités disponibles. Pour corriger : réduisez la demande, baissez "
            "min_ratio des services (Données, onglet Demande) ou augmentez la capacité d'un lien.")


def page():
    """M3 seul : sites et zones de M1, reseau de M2 (ou M2 + M4) ; une coupure est possible."""
    data = ss.data
    module_header(SPEC)
    ref = reference_chain()
    if not (ref["m1"]["ok"] and ref.get("m2", {}).get("ok")):
        st.error("La chaîne de référence n'atteint pas M3 sur les données actuelles : "
                 + (ref["error"] or "") + " Corrigez d'abord les données ou testez M1 et M2.")
        return
    # un seul choix : le reseau fibre (et la chaine ou la page dont il vient)
    ref_secure = ref.get("m4", {}).get("ok")
    sources = ([("ref", "Chaîne de référence : M2 + M4", ref),
                ("ref_m2", "Chaîne de référence : M2 seul", ref)] if ref_secure else
               [("ref_m2", "Chaîne de référence : M2", ref)])
    sources += [("m2", "Résultat de la page M2", page_result("m2")),
                ("m4", "Résultat de la page M4 (M2 + M4)", page_result("m4")),
                ("custom", "Liens choisis", ref)]
    src, source, changed = pick_source("m3", sources, label="Réseau fibre")
    from_ref = src in ("ref", "ref_m2", "custom")
    inputs = source if from_ref else source["res"]
    m1, m2, m4 = inputs["m1"], inputs["m2"], inputs.get("m4") or {}
    demand = 1.0 if from_ref else source["demand"]
    secure = list(m2["built"]) + list(m4.get("added", [])) if m4.get("ok") else list(m2["built"])
    use_secure = src in ("ref", "m4", "custom") and m4.get("ok")
    default_links = secure if use_secure else list(m2["built"])
    origin = {"ref": f"le réseau sécurisé de la chaîne de référence (<b>M2 + M4</b>, {len(secure)} liens)",
              "ref_m2": f"le réseau de <b>M2</b> de la chaîne de référence ({len(m2['built'])} liens, "
                        "sans liens de secours)",
              "m2": f"le réseau de la page <b>M2</b> ({len(m2['built'])} liens, sans liens de secours)",
              "m4": f"le réseau sécurisé de la page <b>M4</b> (<b>M2 + M4</b>, {len(secure)} liens)",
              "custom": "les liens choisis ci-dessous (au départ : le réseau sécurisé de la chaîne "
                        "de référence)"}[src]
    if not from_ref:
        origin += f", partie de la {source['origin']} (demande {factor(demand)})"
    from_upstream(SPEC, f"Entrées venant de <b>M1</b> (sites ouverts et zones de chaque site) et "
                        f"du réseau fibre : ici {origin}. Coupez un lien pour voir ce que M3 peut "
                        "encore servir, ou modifiez les services et les périodes.")
    ends = data.links.set_index("link_id")[["u", "v"]].apply(tuple, axis=1).to_dict()

    # services et periodes modifiables : repartent des donnees quand elles changent
    if ss.get("m3_tables_for") is not data:
        ss.m3_tables = {"services": data.services, "periods": data.periods}
        ss.m3_tables_for, ss.m3_editor = data, ss.get("m3_editor", 0) + 1

    chosen_key = f"m3_links_{id(data)}"
    if changed:   # nouvelle source : liens choisis et demande repartent de cette source
        for name, value in ((chosen_key, default_links), ("m3_demand", demand)):
            ss.pop("w_" + name, None)
            ss["keep_" + name] = value

    with st.container(border=True):
        if src == "custom":
            st.multiselect("Liens du réseau", list(ends),
                           format_func=lambda e: f"{e} · {ends[e][0]}–{ends[e][1]}",
                           key=kept(chosen_key, default_links))
            keep(chosen_key)
            links = list(ss["w_" + chosen_key])
        else:
            links = default_links
        c = st.columns([1.6, 1], gap="medium")
        cut_options = ["Aucun"] + list(links)
        if ss.get("w_m3_cut") not in cut_options:
            ss.pop("w_m3_cut", None)
            ss["keep_m3_cut"] = "Aucun"
        c[0].selectbox("Couper un lien", cut_options,
                       format_func=lambda e: e if e == "Aucun" else f"{e} · {ends[e][0]}–{ends[e][1]}",
                       key=kept("m3_cut", "Aucun"))
        c[1].select_slider("Demande", [round(0.5 + 0.1 * i, 1) for i in range(12)],
                           format_func=factor, key=kept("m3_demand", 1.0))
        keep("m3_cut", "m3_demand")
        with st.expander("Services et périodes (modifiables pour ce test)"):
            e1, e2 = st.columns(2, gap="large")
            n = ss.m3_editor
            services = e1.data_editor(ss.m3_tables["services"], hide_index=True, width="stretch",
                                      key=f"m3_services_{n}", disabled=["service"],
                                      column_config=column_config(data.services))
            periods = e2.data_editor(ss.m3_tables["periods"], hide_index=True, width="stretch",
                                     key=f"m3_periods_{n}", disabled=["period"],
                                     column_config=column_config(data.periods))
        go = st.button("Résoudre M3", type="primary")

    if go:
        d = with_tables(data, services=services, periods=periods)
        try:
            check(d.tables, d.params)
        except ValueError as err:
            show_problems(err)
            return
        else:
            ss.m3_tables = {"services": services, "periods": periods}
            ss.m3_editor += 1
            cut = ss.w_m3_cut
            net = network_from_links(d, [e for e in links if e != cut])
            m3 = solve_m3(d, m1, net, ss.w_m3_demand)
            ss.alone["m3"] = {"data": d, "for": data, "cut": None if cut == "Aucun" else cut,
                              "isolated": unreachable_sites(net, m1["opened"]),
                              "res": {"name": "M3 seul", "error": None if m3["ok"] else m3["message"],
                                      "m1": m1, "m2": net, "m3": m3}}
            st.rerun()

    out = ss.alone.get("m3")
    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M3 ».")
        return
    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")
    d, res = out["data"], out["res"]
    m3 = res["m3"]
    model_status("M3", m3)
    if not m3["ok"]:
        why = (f" Après la coupure de {out['cut']}, {', '.join(out['isolated'])} n'"
               f"{'est' if len(out['isolated']) == 1 else 'sont'} plus relié"
               f"{'' if len(out['isolated']) == 1 else 's'} au coeur."
               if out["isolated"] else "")
        st.error(m3["message"] + why + " Pour corriger : choisissez le réseau sécurisé, réduisez la "
                 "demande ou baissez la part minimale des services.")
        return
    n_sat = len(m3["saturated"])
    kpi_row([
        card("m3", "Revenu par jour", num(m3["revenue"]), "DT",
             f"{len(d.services)} services · {len(d.periods)} périodes"),
        card("m3", "Trafic servi", num(m3["served_pct"], 1), "%",
             f"{n_sat} site{'s' if n_sat > 1 else ''} saturé{'s' if n_sat > 1 else ''}"
             if n_sat else "aucun site saturé", warn=n_sat > 0),
        card("m3", "Réseau", num(len(res["m2"]["built"])), "liens",
             f"lien coupé : {out['cut']}" if out["cut"] else "aucune coupure"),
    ])
    tab_res, tab_map = st.tabs(["Résultats", "Carte"])
    with tab_res:
        show_result(View(d, res, result_tables(d, res), key="m3"))
    with tab_map:
        show_map(charts.network_map(d, res), "map_m3", 520)


SPEC = ModuleSpec(
    key="m3", title="Bande passante", tab="M3 · Bande passante", model="PL",
    question="Quel débit servir par service et par période pour maximiser le revenu ?",
    output="débit servi, sites saturés (valeurs duales)",
    inputs=(("m4", "réseau\nsécurisé"), ("m1", "zones de\nchaque site")),
    show_result=show_result, page=page, hint=hint, url="module-m3")

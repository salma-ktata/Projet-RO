"""Page Optimisation : la chaine complete M1 -> M2 -> M4 -> M3 pour un scenario."""
import dataclasses
import time

import streamlit as st

from core import charts
from core import theme as th
from core import m5_energie, m6_maintenance, m7_extension
from core.data import to_excel
from core.pipeline import PRESETS, PROTECTION, Scenario, result_tables, run
from core.theme import num, pct

from ..common import (PAGES, View, card, data_key, factor, kept, keep, kpi_row, note,
                      page_header, show_map, ss, status_line)
from ..modules import MODULES
from ..modules.m5 import INPUTS as M5_INPUTS

# reglages des modules complementaires dans un scenario :
# module -> (titre, section de params.json, valeurs par defaut du modele,
#            [(cle, libelle, min, max, pas)])
OPTIONS = {
    "m5": ("M5 · Énergie", "energy", m5_energie.DEFAULTS,
           [(k, *v) for k, v in M5_INPUTS.items()]),
    "m6": ("M6 · Maintenance", "maintenance", m6_maintenance.DEFAULTS,
           [("workday_h", "Durée de la journée (h)", 0.5, 24.0, 0.5),
            ("visit_h", "Durée d'une visite (h)", 0.0, 4.0, 0.25)]),
    "m7": ("M7 · Extension", "expansion", m7_extension.DEFAULTS,
           [("growth_pct", "Croissance de la demande (% par an)", 0.0, 100.0, 1.0),
            ("budget_kdt_per_year", "Budget annuel (kDT)", 0.0, 1000.0, 10.0)]),
}


def option_inputs(data):
    """Champs des modules complementaires ; renvoie {module: {cle: valeur}} pour Scenario."""
    keys = {}
    with st.expander("Modules complémentaires (M5, M6, M7) : batteries, journée du technicien, "
                     "croissance de la demande"):
        st.caption("Valeurs par défaut : params.json. Elles s'appliquent à ce scénario "
                   "seulement.")
        cols = st.columns(len(OPTIONS), gap="large")
        for col, (mod, (title, section, defaults, fields)) in zip(cols, OPTIONS.items()):
            p = {**defaults, **data.params.get(section, {})}
            col.markdown(f"**{title}**")
            for name, label, lo, hi, step in fields:
                keys[mod, name] = data_key(f"opt_{mod}_{name}")
                col.number_input(label, lo, hi, step=step,
                                 key=kept(keys[mod, name], min(max(float(p[name]), lo), hi)))
    keep(*keys.values())
    options = {}
    for (mod, name), key in keys.items():
        options.setdefault(mod, {})[name] = ss["w_" + key]
    return options


def add_to_comparison(sc):
    """Garde le scenario pour la page Comparer (jusqu'au rechargement de la page)."""
    if sc.name in {s.name for s in PRESETS}:
        sc = dataclasses.replace(sc, name=sc.name + " (perso)")
    ss.custom_scenarios = [s for s in ss.custom_scenarios if s.name != sc.name] + [sc]
    chosen = ss.get("w_chosen", ss.get("keep_chosen"))
    if chosen is not None and sc.name not in chosen:   # coche dans la page Comparer
        ss.keep_chosen = list(chosen) + [sc.name]
        ss.pop("w_chosen", None)
    return sc.name


def failure_hint(res, sc, data):
    """Ce que l'utilisateur peut changer : message du premier module sans solution."""
    failed = next(s for s in MODULES if not res.get(s.key, {}).get("ok", True))
    return failed.hint(res, sc, data)


def kpi_cards(res, data):
    m1, m2, m4, m3 = (res.get(k, {}) for k in ("m1", "m2", "m4", "m3"))
    cards = []
    pop = data.zones.population_k.sum()
    if m1.get("ok"):
        cards.append(card("m1", "Couverture", num(m1["coverage_pct"], 1), "%",
                          f"{num(m1['covered_pop'])} k sur {num(pop)} k hab."))
        cards.append(card("m1", "Sites ouverts", num(len(m1["opened"])), "",
                          f"sur {len(data.sites)} candidats · {num(m1['cost'], unit='kDT')}"))
    else:
        cards += [card("m1", "Couverture", None), card("m1", "Sites ouverts", None)]
    if m1.get("ok") and m2.get("ok"):
        if m4.get("ok"):
            cards.append(card("total", "Investissement", num(m1["cost"] + m2["cost"] + m4["cost"]),
                              "kDT", f"sites {num(m1['cost'])} · fibre {num(m2['cost'])} · "
                              f"secours {num(m4['cost'])} kDT"))
        else:
            cards.append(card("total", "Investissement", num(m1["cost"] + m2["cost"]), "kDT",
                              f"sites {num(m1['cost'])} · fibre {num(m2['cost'])} kDT · "
                              "secours non calculé", warn=True))
    else:
        cards.append(card("total", "Investissement", None))
    cuts = res.get("m3_cuts", [])
    if m4.get("ok") and cuts:
        held = sum(c["ok"] for c in cuts)
        sub = ("M4 désactivé : chaque coupure isole des sites" if m4["skipped"] else
               f"pire coupure : {num(m4['worst_before'])} → {num(m4['worst_after'])} % du trafic")
        cards.append(card("m4", "Coupures supportées", f"{held}/{len(cuts)}", "", sub,
                          warn=held < len(cuts)))
    elif m4.get("ok"):
        cards.append(card("m4", "Pire coupure", num(m4["worst_after"]), "%",
                          f"sans M4 : {num(m4['worst_before'])} % du trafic"))
    else:
        cards.append(card("m4", "Coupures supportées", None))
    if m3.get("ok"):
        n_sat = len(m3["saturated"])
        cards.append(card("m3", "Revenu par jour", num(m3["revenue"]), "DT",
                          f"{len(data.services)} services · {len(data.periods)} périodes"))
        cards.append(card("m3", "Trafic servi", num(m3["served_pct"], 1), "%",
                          f"{n_sat} site{'s' if n_sat > 1 else ''} saturé{'s' if n_sat > 1 else ''}"
                          if n_sat else "aucun site saturé", warn=n_sat > 0))
    else:
        cards += [card("m3", "Revenu par jour", None), card("m3", "Trafic servi", None)]
    kpi_row(cards)


def solve_status(res):
    parts = [f'<b>{res["name"]}</b>']
    order = [s.key for s in MODULES]
    if res["error"]:
        failed = next(k for k in order if not res.get(k, {}).get("ok", True))
        parts.append(f'<span class="err">infaisable ({failed.upper()})</span>')
    elif not res.get("m4", {}).get("optimal", True):
        parts.append(f'<span class="err">M4 non prouvé optimal (écart '
                     f'{pct(100 * res["m4"]["gap"], 1)})</span>')
    else:
        parts.append('<span class="ok">solution optimale</span>')
    done = [k for k in order if res.get(k, {}).get("ok")]
    if done:
        parts.append("résolu en " + th.seconds(sum(res[k]["time"] for k in done)) + " ("
                     + ", ".join(f"{k.upper()} {th.seconds(res[k]['time'])}" for k in done) + ")")
    if res.get("wall"):
        parts.append(f"temps total {th.seconds(res['wall'])}")
    status_line(parts)


def page():
    data = ss.data
    page_header("Optimisation", "Choisissez un scénario puis lancez la chaîne complète "
                + " → ".join(s.code for s in MODULES) + ". Chaque module utilise les résultats "
                "du précédent.")

    steps = [round(0.5 + 0.1 * i, 1) for i in range(16)]
    with st.container(border=True):
        c = st.columns([1.6, 1, 1, 1], gap="medium")
        c[0].text_input("Nom du scénario", key=kept("name", "Mon scénario"))
        c[1].select_slider("Demande", [s for s in steps if s <= 1.6],
                           format_func=factor, key=kept("demand", 1.0))
        c[2].select_slider("Budget des sites", [s for s in steps if s <= 1.5],
                           format_func=factor, key=kept("budget", 1.0))
        c[3].select_slider("Coût de la fibre", [s for s in steps if s <= 2.0],
                           format_func=factor, key=kept("fibre", 1.0))
        site_ids = list(data.sites.site_id)
        if "w_closed" in ss:
            ss.w_closed = [s for s in ss.w_closed if s in site_ids]
        elif "keep_closed" in ss:
            ss.keep_closed = [s for s in ss.keep_closed if s in site_ids]
        c2 = st.columns([1.6, 1.4, 1], gap="medium", vertical_alignment="bottom")
        c2[0].multiselect("Sites en panne", site_ids, key=kept("closed", []),
                          placeholder="Aucun : tous les sites sont disponibles")
        c2[1].selectbox("Protection contre les coupures (M4)", list(PROTECTION),
                        format_func=lambda k: PROTECTION[k][0], key=kept("protection", "qos"),
                        help="Trafic garanti sur chaque site après la coupure de n'importe quel "
                             "lien fibre. Les zones critiques sont toujours garanties à 100 %. "
                             "QoS minimale de M3 : la part minimale de chaque service (M3 reste "
                             "faisable après toute coupure).")
        go = c2[2].button("Lancer l'optimisation", type="primary", width="stretch",
                          help="Résout " + " → ".join(s.code for s in MODULES))
        keep("name", "demand", "budget", "fibre", "closed", "protection")
        options = option_inputs(data)
        p = data.params
        st.caption(
            f"Budget des sites {num(p['budget_kdt'] * ss.w_budget, unit='kDT')} · "
            f"fibre {num(p['fibre_cost_kdt_per_km'] * ss.w_fibre, unit='kDT/km')} · "
            f"capacité d'un lien {num(p['link_capacity_gbps'], unit='Gbps')} · "
            f"surréservation {num(p['overbooking'], 2)}")

    if go:
        sc = Scenario(ss.w_name.strip() or "Mon scénario", ss.w_demand, ss.w_budget,
                      ss.w_fibre, list(ss.w_closed), protection=ss.w_protection,
                      options=options)
        with st.spinner("Résolution de " + ", ".join(s.code for s in MODULES) + "…"):
            t0 = time.perf_counter()
            res = run(data, sc)
            res["wall"] = time.perf_counter() - t0
        ss.result, ss.result_data, ss.result_scenario = res, data, sc

    res = ss.result
    if not res:
        st.caption("Aucun calcul pour l'instant.")
        return
    rd, sc = ss.result_data, ss.result_scenario
    if rd is not ss.data:
        note("Les données ou les paramètres ont changé depuis ce calcul. "
             "Relancez-le pour en tenir compte.")
    if res["error"]:
        st.error(failure_hint(res, sc, rd))
    kpi_cards(res, rd)
    solve_status(res)
    c = st.columns([2, 3], vertical_alignment="center")
    if c[0].button(f"Ajouter « {res['name']} » à la comparaison", width="stretch"):
        name = add_to_comparison(sc)
        ss.added_msg = f"« {name} » ajouté : il apparaît dans la page Comparer."
    if ss.get("added_msg"):
        c[1].success(ss.pop("added_msg"))

    tables = result_tables(rd, res)
    view = View(rd, res, tables, key="opt", protection_label=PROTECTION[sc.protection][0],
                fibre_mult=sc.fibre_cost_mult, demand_mult=sc.demand_mult)
    tabs = st.tabs(["Carte"] + [s.tab for s in MODULES])
    with tabs[0]:
        show_map(charts.network_map(rd, res, sc.closed_sites), "map_result", 560)
    for spec, tab in zip(MODULES, tabs[1:]):
        with tab:
            if res.get(spec.key, {}).get("ok"):
                spec.show_result(view)
            else:
                st.caption(f"{spec.code} n'a pas été résolu pour ce scénario.")
            st.page_link(PAGES[spec.key], label=f"Tester {spec.code} seul, avec d'autres entrées")

    st.download_button("Exporter les résultats (Excel)", to_excel(tables), "resultats.xlsx")

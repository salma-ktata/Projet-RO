"""Interface du module M4 (PLM + PL) : securisation du reseau fibre contre les coupures."""
import pandas as pd
import streamlit as st

from core import charts
from core.m4_resilience import protection_curve, solve_m4
from core.pipeline import PROTECTION, m3_under_cuts, network, result_tables
from core.standalone import network_from_links, unreachable_sites, with_params
from core.theme import num, pct

from ..common import (View, card, data_key, factor, kept, keep, kpi_row, model_status, note,
                      page_result, pick_source, plot, reference_chain, show_map, ss)
from .spec import ModuleSpec, from_upstream, module_header


def show_result(v):
    """Resultats de M4 : liens de secours, effet de chaque coupure, courbe cout / protection."""
    res, data, tables = v.res, v.data, v.tables
    m1, m2, m4 = res["m1"], res["m2"], res["m4"]
    cuts = res.get("m3_cuts", [])
    held = sum(c["ok"] for c in cuts)
    if m4["skipped"]:
        note("M4 est désactivé pour ce scénario (protection : aucune). Diagnostic du réseau de M2 "
             "seul : c'est un arbre, donc chaque coupure isole des sites et M3 n'est plus faisable.")
    else:
        extra = 100 * m4["cost"] / m2["cost"] if m2["cost"] else 0.0
        st.markdown(f"**{len(m4['added'])} liens de secours** · {num(m4['km'], 1, 'km')} de "
                    f"fibre · coût {num(m4['cost'], unit='kDT')} (+{pct(extra, 0)} du coût de "
                    f"la fibre de M2) · protection : {v.protection_label}")
        text = [f"Après la coupure de n'importe quel lien, chaque site reçoit au moins son trafic "
                f"garanti ({num(sum(m4['required'].values()), 1, 'Gbps')} au total, zones "
                f"critiques à 100 %)."]
        if cuts:
            text.append(f"M3 reste faisable après {held} coupures sur {len(cuts)}.")
        if m4["verified"]:
            text.append("Garantie vérifiée indépendamment par l'algorithme d'Edmonds-Karp "
                        "(sans Gurobi).")
        st.caption(" ".join(text))
    plot(charts.cut_chart(m4))

    if not m4["skipped"]:
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.markdown("**Liens de secours**")
            if m4["added"]:
                st.dataframe(tables["M4_secours"].rename(columns={
                    "lien": "Lien", "de": "De", "vers": "Vers", "longueur (km)": "Longueur (km)",
                    "cout (kDT)": "Coût (kDT)"}), hide_index=True, width="stretch",
                    column_config={"Longueur (km)": st.column_config.NumberColumn(
                        format="localized"), "Coût (kDT)": st.column_config.NumberColumn(
                        format="localized")})
            else:
                st.caption("Aucun lien de secours nécessaire : le réseau de M2 garantit déjà "
                           "le trafic après chaque coupure.")
        with right:
            st.markdown("**Trafic garanti par site** · après n'importe quelle coupure")
            zones = data.zones.set_index("zone_id")
            rows = [{"Site": j, "Pointe (Gbps)": round(m1["load"][j], 2),
                     "Garanti (Gbps)": round(m4["required"][j], 2),
                     "Part garantie": round(100 * m4["required"][j] / m1["load"][j])
                     if m1["load"][j] else 0,
                     "Zones critiques": ", ".join(i for i, jj in m1["assign"].items()
                                                  if jj == j and zones.critical[i] == 1)}
                    for j in m1["opened"]]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
                "Pointe (Gbps)": st.column_config.NumberColumn(format="localized"),
                "Garanti (Gbps)": st.column_config.NumberColumn(format="localized"),
                "Part garantie": st.column_config.ProgressColumn(format="%d %%", min_value=0,
                                                                 max_value=100)})

    st.markdown("**Effet de chaque coupure** · trafic acheminable en % de la demande de pointe")
    table = tables["M4_coupures"].rename(columns={
        "lien coupe": "Lien coupé", "de": "De", "vers": "Vers",
        "sites isoles sans M4": "Sites isolés sans M4",
        "zones critiques sans service (sans M4)": "Zones critiques sans service",
        "trafic acheminable sans M4 (%)": "Trafic sans M4 (%)",
        "trafic acheminable avec M4 (%)": "Trafic avec M4 (%)",
        "M3 faisable apres coupure": "M3 faisable", "revenu M3 apres coupure (DT)": "Revenu M3 (DT)"})
    if m4["skipped"]:
        table = table.drop(columns="Trafic avec M4 (%)").rename(
            columns={"Sites isolés sans M4": "Sites isolés", "Trafic sans M4 (%)": "Trafic (%)"})
    if not cuts:
        table = table.drop(columns=["M3 faisable", "Revenu M3 (DT)"])
    st.dataframe(table, hide_index=True, width="stretch", height="content",
                 column_config={
                     c: st.column_config.NumberColumn(format="localized")
                     for c in ("Trafic sans M4 (%)", "Trafic avec M4 (%)", "Trafic (%)",
                               "Revenu M3 (DT)") if c in table.columns})
    st.caption("La coupure d'un lien de secours laisse intact le réseau de M2, qui achemine déjà "
               "tout le trafic : seules les coupures des liens de M2 sont listées.")

    with st.expander("Courbe coût / niveau de protection"):
        st.caption("Coût minimal des liens de secours selon la part du trafic non critique "
                   "garantie après une coupure (zones critiques toujours à 100 %). Chaque point "
                   "est une résolution de M4 sur ce scénario.")
        # cle du bouton distincte de ss.m4_curve (sinon conflit sur la page M4, ou key = "m4")
        if st.button("Tracer la courbe", key=f"btn_curve_{v.key}"):
            with st.spinner("Résolution de M4 pour 22 niveaux de protection…"):
                ss.m4_curve = protection_curve(data, m1, m2, fibre_cost_mult=v.fibre_mult,
                                               demand_mult=v.demand_mult)
                ss.m4_curve_for = res
        if ss.m4_curve is not None and ss.m4_curve_for is res:
            plot(charts.curve_chart(ss.m4_curve))
            failed = [r for r in ss.m4_curve if not r["ok"]]
            if failed:
                st.caption("Sans solution pour : " + ", ".join(
                    pct(r["share"], 0) for r in failed) + f". {failed[0]['message']}")


def hint(res, sc, data):
    return (res["m4"]["message"] + " Pour corriger : choisissez une protection moins "
            "exigeante (QoS minimale de M3 ou zones critiques seules), augmentez la capacité "
            "d'un lien (Données, onglet Paramètres) ou réduisez la demande.")


# niveau de protection de la page M4 -> (libelle, rho de solve_m4) ; "custom" = rho choisi
LEVELS = {k: v for k, v in PROTECTION.items() if k != "none"}
LEVELS["custom"] = ("Personnalisée", None)


def page():
    """M4 seul : sites de M1 et reseau de M2 par defaut ; le reseau a securiser est modifiable."""
    data = ss.data
    module_header(SPEC)
    ref = reference_chain()
    if not (ref["m1"]["ok"] and ref.get("m2", {}).get("ok")):
        st.error("La chaîne de référence n'atteint pas M4 sur les données actuelles : "
                 + (ref["error"] or "") + " Corrigez d'abord les données ou testez M1 et M2.")
        return
    src, source, changed = pick_source("m4", [
        ("ref", "Chaîne de référence", ref),
        ("m2", "Résultat de la page M2", page_result("m2"))])
    inputs = source if src == "ref" else source["res"]
    m1, m2_in = inputs["m1"], inputs["m2"]
    demand = 1.0 if src == "ref" else source["demand"]
    origin = ("de la chaîne de référence" if src == "ref" else
              f"de la page M2, elle-même partie de la {source['origin']} "
              f"(demande {factor(demand)})")
    from_upstream(SPEC, f"Entrées venant de <b>M1</b> (sites ouverts, charge, zones critiques) "
                        f"et de <b>M2</b> (réseau à sécuriser : {len(m2_in['built'])} liens), "
                        f"ici ceux {origin}. Retirez ou ajoutez des liens au réseau de départ, "
                        "puis choisissez le niveau de protection.")
    ends = data.links.set_index("link_id")[["u", "v"]].apply(tuple, axis=1).to_dict()
    p = data.params
    with st.container(border=True):
        links_key = data_key("m4_links")
        if changed:   # nouvelle source : le reseau de depart repart de son M2
            ss.pop("w_" + links_key, None)
            ss["keep_" + links_key] = list(m2_in["built"])
        st.multiselect("Réseau à sécuriser (liens construits)", list(ends),
                       format_func=lambda e: f"{e} · {ends[e][0]}–{ends[e][1]}",
                       key=kept(links_key, list(m2_in["built"])))
        c = st.columns([1.4, 1.2, 1, 1], gap="medium", vertical_alignment="bottom")
        c[0].selectbox("Protection", list(LEVELS), format_func=lambda k: LEVELS[k][0],
                       key=kept("m4_level", "qos"),
                       help="Trafic garanti sur chaque site après la coupure de n'importe quel "
                            "lien. Les zones critiques sont toujours garanties à 100 %.")
        c[1].slider("Part non critique garantie (%)", 0, 100, step=5, key=kept("m4_rho", 50),
                    disabled=ss.w_m4_level != "custom",
                    help="Seulement pour la protection personnalisée.")
        fibre_key, cap_key = data_key("m4_fibre"), data_key("m4_cap")
        c[2].number_input("Coût fibre (kDT/km)", 1, 500, step=5,
                          key=kept(fibre_key, int(min(max(p["fibre_cost_kdt_per_km"], 1), 500))))
        c[3].number_input("Capacité lien (Gbps)", 1, 100, step=1,
                          key=kept(cap_key, int(min(max(p["link_capacity_gbps"], 1), 100))))
        c2 = st.columns([3, 1], vertical_alignment="center")
        c2[0].checkbox("Relancer M3 après chaque coupure (plus lent)", key=kept("m4_m3", True))
        go = c2[1].button("Résoudre M4", type="primary", width="stretch")
        keep(links_key, "m4_level", "m4_rho", fibre_key, cap_key, "m4_m3")

    if go:
        d = with_params(data, fibre_cost_kdt_per_km=ss["w_" + fibre_key],
                        link_capacity_gbps=ss["w_" + cap_key])
        net = network_from_links(d, ss["w_" + links_key])
        missing = unreachable_sites(net, m1["opened"])
        if missing:
            st.error(f"Le réseau choisi ne relie pas {', '.join(missing)} au coeur. Ajoutez des "
                     "liens : M4 part d'un réseau qui achemine déjà tout le trafic et le sécurise.")
            return
        else:
            level = ss.w_m4_level
            rho = ss.w_m4_rho / 100 if level == "custom" else LEVELS[level][1]
            label = (f"personnalisée ({ss.w_m4_rho} % du trafic non critique)"
                     if level == "custom" else LEVELS[level][0])
            with st.spinner("Résolution de M4…"):
                m4 = solve_m4(d, m1, net, rho, demand_mult=demand)
                res = {"name": "M4 seul", "error": None if m4["ok"] else m4["message"],
                       "m1": m1, "m2": net, "m4": m4}
                if m4["ok"] and ss.w_m4_m3:
                    res["m3_cuts"] = m3_under_cuts(d, m1, network(net, m4), net["built"], demand)
            ss.alone["m4"] = {"data": d, "for": data, "res": res, "label": label,
                              "demand": demand,
                              "origin": "page M2" if src == "m2" else "chaîne de référence"}
            st.rerun()

    out = ss.alone.get("m4")
    if not out:
        st.caption("Réglez les entrées puis cliquez sur « Résoudre M4 ».")
        return
    if out["for"] is not ss.data:
        note("Les données ont changé depuis ce calcul. Relancez-le pour en tenir compte.")
    d, res = out["data"], out["res"]
    m4 = res["m4"]
    model_status("M4", m4)
    if not m4["ok"]:
        st.error(m4["message"] + " Pour corriger : choisissez une protection moins exigeante, "
                 "augmentez la capacité d'un lien ou ajoutez des liens au réseau de départ.")
        return
    cuts = res.get("m3_cuts", [])
    held = sum(c["ok"] for c in cuts)
    kpi_row([
        card("m4", "Liens de secours", num(len(m4["added"])), "", f"{num(m4['km'], 1, 'km')} de fibre"),
        card("m4", "Coût des secours", num(m4["cost"]), "kDT",
             f"réseau de départ : {num(res['m2']['cost'], unit='kDT')}"),
        card("m4", "Pire coupure", num(m4["worst_after"], 1), "%",
             f"sans secours : {num(m4['worst_before'], 1)} % du trafic"),
        card("m4", "M3 après coupure", f"{held}/{len(cuts)}" if cuts else None, "",
             "coupures où M3 reste faisable", warn=bool(cuts) and held < len(cuts)),
    ])
    tab_res, tab_map = st.tabs(["Résultats", "Carte"])
    with tab_res:
        show_result(View(d, res, result_tables(d, res), key="m4", protection_label=out["label"],
                         demand_mult=out["demand"]))
    with tab_map:
        show_map(charts.network_map(d, res), "map_m4", 520)


SPEC = ModuleSpec(
    key="m4", title="Sécurisation", tab="M4 · Sécurisation", model="PLM + PL",
    question="Quels liens de secours ajouter, au moindre coût, pour que le réseau résiste à la "
             "coupure de n'importe quel lien ?",
    output="liens de secours, trafic après chaque coupure, M3 relancé après chaque coupure",
    inputs=(("m2", "liens\nconstruits"), ("m1", "zones critiques\net demande")),
    show_result=show_result, page=page, hint=hint, url="module-m4")

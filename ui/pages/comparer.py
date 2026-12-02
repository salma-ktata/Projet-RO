"""Page Comparer : indicateurs de plusieurs scenarios et ecarts par rapport a une reference."""
import dataclasses

import pandas as pd
import streamlit as st

from core import charts
from core import theme as th
from core.data import to_excel
from core.pipeline import PRESETS, kpis, run
from core.theme import num, pct

from ..common import kept, keep, note, page_header, plot, ss
from ..modules import MODULES

# indicateurs de kpis() -> (libelle, decimales, unite)
KPI_LABELS = {
    "Sites ouverts": ("Sites ouverts", 0, ""),
    "Couverture (%)": ("Couverture", 1, "%"),
    "Cout sites (kDT)": ("Coût des sites", 0, "kDT"),
    "Cout fibre (kDT)": ("Coût de la fibre", 0, "kDT"),
    "Cout secours (kDT)": ("Coût des secours", 0, "kDT"),
    "Investissement total (kDT)": ("Investissement total", 0, "kDT"),
    "Fibre (km)": ("Fibre construite", 1, "km"),
    "Distance max coeur-site (km)": ("Distance max coeur → site", 1, "km"),
    "Liens de secours": ("Liens de secours", 0, ""),
    "Pire coupure (%)": ("Trafic pire coupure", 1, "%"),
    "Revenu / jour (DT)": ("Revenu par jour", 0, "DT"),
    "Trafic servi (%)": ("Trafic servi", 1, "%"),
    "Coupures tenues par M3 (%)": ("Coupures tenues par M3", 0, "%"),
    "Revenu pire coupure (DT)": ("Revenu pire coupure", 0, "DT"),
    "Cout energie / jour (DT)": ("Coût de l'énergie par jour", 0, "DT"),
    "Sites visites (maintenance)": ("Sites visités (maintenance)", 0, ""),
    "Cout extension (kDT)": ("Coût de l'extension", 0, "kDT"),
}
SCENARIO_LABELS = {"Reference": "Référence", "Journee de 6 h": "Journée de 6 h"}


def kpi_label(key):
    label, _, unit = KPI_LABELS[key]
    return f"{label} ({unit})" if unit else label


def scenario_label(name):
    return SCENARIO_LABELS.get(name, name)


def page():
    data = ss.data
    page_header("Comparer des scénarios", "Chaque scénario relance "
                + " → ".join(s.code for s in MODULES) + " sur les données de la session.")
    # scenarios predefinis + scenarios ajoutes depuis la page Optimisation
    scenarios = PRESETS + ss.custom_scenarios
    names = [s.name for s in scenarios]
    for key in ("w_chosen", "keep_chosen"):          # scenario qui n'existe plus
        if key in ss:
            ss[key] = [n for n in ss[key] if n in names]
    with st.container(border=True):
        c = st.columns([3, 1.3, 1], gap="medium", vertical_alignment="bottom")
        chosen = c[0].multiselect("Scénarios", names, format_func=scenario_label,
                                  key=kept("chosen", names))
        go = c[2].button("Lancer la comparaison", type="primary", width="stretch",
                         disabled=not chosen)
        ref_options = chosen or names
        if ss.get("w_ref") not in ref_options:
            ss.pop("w_ref", None)
        if ss.get("keep_ref") not in ref_options:
            ss.keep_ref = "Reference" if "Reference" in ref_options else ref_options[0]
        c[1].selectbox("Référence", ref_options, format_func=scenario_label,
                       key=kept("ref", ref_options[0]))
        keep("chosen", "ref")
        mine = [s.name for s in ss.custom_scenarios]
        if mine:
            c3 = st.columns([3, 1], vertical_alignment="center")
            c3[0].caption("Vos scénarios (page Optimisation) : " + ", ".join(mine)
                          + ". Ils restent jusqu'au rechargement de la page.")
            if c3[1].button("Retirer vos scénarios", width="stretch"):
                ss.custom_scenarios = []
                st.rerun()
        else:
            st.caption("Pour comparer votre propre scénario : lancez-le sur la page Optimisation "
                       "puis cliquez sur « Ajouter à la comparaison ».")
    if go:
        with st.spinner(f"Calcul de {len(chosen)} scénarios…"):
            sites = set(data.sites.site_id)
            rows = [kpis(run(data, dataclasses.replace(       # sites en panne encore presents
                s, closed_sites=[j for j in s.closed_sites if j in sites])))
                for s in scenarios if s.name in chosen]
        ss.comparison, ss.comparison_data = pd.DataFrame(rows), data

    df = ss.comparison
    if df is None:
        st.caption("Aucune comparaison pour l'instant.")
        return
    if ss.comparison_data is not ss.data:
        note("Les données ont changé depuis cette comparaison. Relancez-la pour en tenir compte.")
    ref = ss.w_ref if ss.w_ref in list(df.Scenario) else df.Scenario.iloc[0]
    metrics = [k for k in KPI_LABELS if k in df.columns]
    cols = [scenario_label(s) for s in df.Scenario]
    ref_col = scenario_label(ref)
    ref_row = df[df.Scenario == ref].iloc[0]

    # tableau des valeurs et des ecarts
    values = pd.DataFrame(index=[kpi_label(k) for k in metrics] + ["Statut"], columns=cols)
    deltas = pd.DataFrame(index=[kpi_label(k) for k in metrics], columns=cols)
    for col, (_, row) in zip(cols, df.iterrows()):
        for k in metrics:
            _, dec, _ = KPI_LABELS[k]
            x, r = row[k], ref_row[k]
            values.loc[kpi_label(k), col] = num(x, dec)
            if col == ref_col:
                deltas.loc[kpi_label(k), col] = "référence"
            elif th.missing(x) or th.missing(r):
                deltas.loc[kpi_label(k), col] = "–"
            else:
                rel = f" ({pct(100 * (x - r) / r, 1, sign=True)})" if r else ""
                deltas.loc[kpi_label(k), col] = num(x - r, dec, sign=True) + rel
        values.loc["Statut", col] = "Infaisable" if row["Statut"] != "OK" else "Optimal"

    def style(table):
        def cell(v):
            return f"color: {th.ERROR}" if v == "Infaisable" else ""
        return (table.style
                .map(cell)
                .set_properties(subset=[ref_col], **{"background-color": th.PRIMARY_4,
                                                     "font-weight": "600"}))

    st.markdown(f"**Indicateurs par scénario** · colonne surlignée : {ref_col}")
    st.dataframe(style(values), width="stretch", height="content")
    st.markdown(f"**Écart par rapport à {ref_col}** · en valeur et en pourcentage")
    st.dataframe(style(deltas), width="stretch", height="content")

    st.write("")
    left, _ = st.columns([1, 2])
    metric = left.selectbox("Indicateur du graphique", metrics, format_func=kpi_label,
                            key=kept("metric", "Couverture (%)"))
    keep("metric")
    shown = df.assign(Scenario=cols)
    plot(charts.compare_chart(shown, metric, ref_col, title=kpi_label(metric)))
    st.download_button("Exporter la comparaison (Excel)", to_excel({"comparaison": df}),
                       "comparaison.xlsx")

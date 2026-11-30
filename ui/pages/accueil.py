"""Page Accueil : le probleme, l'enchainement des modules et le point de depart."""
import base64
import os

import streamlit as st

from core import theme as th
from core.theme import num

from ..common import ASSETS, PAGES, ss
from ..modules import MODULES


def diagram():
    """Schema de l'enchainement, construit a partir de la liste des modules."""
    f, t, t2 = th.FONT.replace("'", ""), th.TEXT, th.TEXT_2

    def node(name, title, model, color, fill):
        return (f'{name} [label=<<b>{title}</b><br/><font point-size="13">{model}</font>>, '
                f'color="{color}", fillcolor="{fill}"];')

    nodes = [node("D", "Données", "CSV, Excel<br/>JSON", th.NEUTRAL, th.BG_2)]
    nodes += [node(s.code, f"{s.code}<br/>{s.title}", s.model, s.color, s.tint) for s in MODULES]
    edges = []
    for s in MODULES:
        for source, label in s.inputs:
            src = "D" if source == "D" else source.upper()
            edges.append(f'{src} -> {s.code} [label="{label}"];' if label else f"{src} -> {s.code};")
    return (f"""digraph {{ rankdir=LR; bgcolor="transparent"; nodesep=0.2; ranksep=0.45;
    node [shape=box, style="rounded,filled", fontname="{f}", fontsize=15, fontcolor="{t}",
          penwidth=2, margin="0.14,0.08"];
    edge [color="{t2}", fontname="{f}", fontsize=12.5, fontcolor="{t2}", arrowsize=0.75,
          penwidth=1.4];
    """ + "\n    ".join(nodes + edges) + " }")


def page():
    data = ss.data
    with open(os.path.join(ASSETS, "logo-icon.svg"), "rb") as f:
        icon = base64.b64encode(f.read()).decode()
    st.html(f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:2px">'
            f'<img src="data:image/svg+xml;base64,{icon}" width="30" height="30" alt="">'
            f'<span style="font-size:1.6rem;font-weight:600">NetPlan 5G Tunis</span></div>')
    st.html('<div class="np-sub" style="margin-top:0">Planification du déploiement '
            "d'un réseau 5G dans le Grand Tunis</div>")

    p = data.params
    st.markdown(
        f"Le réseau doit desservir **{len(data.zones)} zones de demande** "
        f"({num(data.zones.population_k.sum())}{th.NBSP}k habitants, dont "
        f"{int((data.zones.critical == 1).sum())} zones critiques à couvrir obligatoirement). "
        f"Les antennes peuvent être installées sur **{len(data.sites)} sites candidats**, "
        f"avec un budget de {num(p['budget_kdt'], unit='kDT')}. Les sites ouverts sont reliés au "
        f"coeur de réseau ({p['core']['name']}) par fibre, parmi **{len(data.links)} liens "
        f"possibles**. Des liens de secours sont ajoutés pour que le réseau résiste à la "
        f"coupure de n'importe quel lien fibre. La capacité est ensuite partagée entre "
        f"{len(data.services)} services sur {len(data.periods)} périodes de la journée.")

    st.subheader("Enchaînement des modules")
    st.graphviz_chart(diagram(), width="stretch")

    st.html('<table class="np-table"><tr><th>Module</th><th>Question</th><th>Modèle</th>'
            "<th>Résultat</th></tr>" + "".join(
                f'<tr><td><span class="badge" style="background:{s.color}">{s.code}</span></td>'
                f"<td><b>{s.title}</b> · {s.question}</td><td><b>{s.model}</b></td>"
                f"<td>{s.output}</td></tr>" for s in MODULES) + "</table>")

    st.write("")
    c1, c2, c3, _ = st.columns([1.2, 1.2, 1.4, 2], vertical_alignment="center")
    if c1.button("Lancer une optimisation", type="primary", width="stretch"):
        st.switch_page(PAGES["optimisation"])
    c2.page_link(PAGES["donnees"], label="Vérifier les données")
    c3.page_link(PAGES[MODULES[0].key], label="Tester un module seul")

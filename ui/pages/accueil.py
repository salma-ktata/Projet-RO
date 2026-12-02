"""Page Accueil : presentation de l'application, ce qu'on peut y faire, puis les modules."""
import base64
import os

import streamlit as st

from core import theme as th

from ..common import ASSETS, PAGES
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


def network_art():
    """Illustration du bandeau : sites, coeur de reseau, fibre et liens de secours."""
    sites = [(60, 70), (150, 40), (250, 75), (330, 35), (95, 165), (215, 180), (320, 150),
             (40, 250), (150, 255), (270, 255), (350, 235)]
    core = (205, 125)
    fibre = [(0, 4), (4, 7), (1, None), (2, None), (5, None), (6, 2), (3, 6), (8, 5), (9, 5),
             (10, 6), (4, None)]
    backup = [(0, 1), (2, 3), (7, 8), (9, 10), (8, 4)]
    pt = lambda i: core if i is None else sites[i]
    out = []
    for i, j in backup:
        (x1, y1), (x2, y2) = pt(i), pt(j)
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#F3C6D3" '
                   'stroke-width="2" stroke-dasharray="5 5" opacity="0.8"/>')
    for i, j in fibre:
        (x1, y1), (x2, y2) = pt(i), pt(j)
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#FFFFFF" '
                   'stroke-width="2.2" opacity="0.75"/>')
    for k, (x, y) in enumerate(sites):
        r = 26 if k % 3 == 0 else 20
        out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#FFFFFF" opacity="0.08"/>'
                   f'<circle cx="{x}" cy="{y}" r="6.5" fill="#FFFFFF"/>')
    x, y = core
    out.append(f'<rect x="{x - 15}" y="{y - 15}" width="30" height="30" rx="4" fill="#1B232C" '
               'stroke="#FFFFFF" stroke-width="2.2"/>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 390 290">' + "".join(out)
           + "</svg>")
    return (f'<img src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}" '
            'alt="">')


FEATURES = [
    ("donnees", ":material/table_chart:", "Données",
     "Consultez et modifiez les zones, sites, liens fibre, services et périodes, ou importez "
     "vos propres fichiers (Excel, JSON, CSV). Chaque donnée est vérifiée avant le calcul."),
    ("optimisation", ":material/rocket_launch:", "Optimisation",
     "Lancez toute la chaîne en un clic : sites à ouvrir, réseau fibre, liens de secours, "
     "débit servi, puis énergie, maintenance et extension. Résultats sur carte et en tableaux."),
    ("comparer", ":material/compare_arrows:", "Comparer des scénarios",
     "Hausse de la demande, budget réduit, panne d'un site, batteries… Comparez des scénarios "
     "prêts à l'emploi ou les vôtres, côte à côte, avec les écarts à la référence."),
    ("m1", ":material/science:", "Modules seuls",
     "Testez chaque modèle séparément, avec ses propres réglages, pour comprendre son rôle "
     "et l'effet de chaque paramètre sur la solution trouvée par le solveur."),
]

STEPS = [
    ("Préparer les données", "Gardez les données de référence du Grand Tunis ou importez les "
     "vôtres depuis la page Données."),
    ("Optimiser", "Réglez budget, demande et niveau de protection, puis lancez la chaîne "
     "complète des modules."),
    ("Analyser et comparer", "Lisez les résultats module par module, testez des scénarios et "
     "exportez les tableaux en Excel."),
]


def page():
    with open(os.path.join(ASSETS, "logo-icon.svg"), "rb") as f:
        icon = base64.b64encode(f.read()).decode()
    methods = sorted({m.strip() for s in MODULES for m in s.model.split("+")})

    # ---------------------------------------------------- bandeau
    st.html(f"""
<div class="np-hero">
  <div class="np-hero-text">
    <div class="np-hero-brand">
      <span class="np-hero-logo"><img src="data:image/svg+xml;base64,{icon}" alt=""></span>
      NetPlan 5G Tunis
    </div>
    <h1>Planifier un réseau 5G, de l'antenne à la fibre</h1>
    <p>NetPlan est un outil d'aide à la décision pour déployer un réseau 5G dans le Grand Tunis.
    À partir de la demande des quartiers et des sites candidats, il choisit où installer les
    antennes, comment les relier au cœur de réseau par fibre, comment sécuriser ce réseau contre
    les coupures et comment partager la bande passante entre les services, puis prévoit
    l'énergie, la maintenance et l'extension du réseau.</p>
    <div class="np-hero-chips">
      <span>{len(MODULES)} modèles d'optimisation</span>
      {"".join(f"<span>{m}</span>" for m in methods)}
      <span>Solveur Gurobi</span>
    </div>
  </div>
  <div class="np-hero-art">{network_art()}</div>
</div>""")

    c1, c2, c3, _ = st.columns([1.3, 1.1, 1.4, 2.2], vertical_alignment="center")
    if c1.button("Lancer une optimisation", type="primary", width="stretch",
                 icon=":material/play_arrow:"):
        st.switch_page(PAGES["optimisation"])
    c2.page_link(PAGES["donnees"], label="Voir les données", icon=":material/table_chart:")
    c3.page_link(PAGES["comparer"], label="Comparer des scénarios",
                 icon=":material/compare_arrows:")

    # ---------------------------------------------------- ce que l'on peut faire
    st.html('<div class="np-section">Ce que vous pouvez faire</div>')
    cols = st.columns(len(FEATURES), gap="medium")
    for col, (key, ico, title, text) in zip(cols, FEATURES):
        with col.container(border=True, key=f"feature_{key}"):
            st.html(f'<div class="np-feature"><h3>{title}</h3><p>{text}</p></div>')
            st.page_link(PAGES[key], label="Ouvrir", icon=ico)

    # ---------------------------------------------------- etapes
    st.html('<div class="np-section">En trois étapes</div><div class="np-steps">' + "".join(
        f'<div class="np-step"><span class="n">{i}</span><div><b>{t}</b><p>{d}</p></div></div>'
        for i, (t, d) in enumerate(STEPS, 1)) + "</div>")

    # ---------------------------------------------------- modules
    st.html('<div class="np-section">Les modules</div>'
            '<div class="np-sub" style="margin:-0.2rem 0 0.6rem">La chaîne principale '
            "M1 → M2 → M4 → M3 dimensionne le réseau ; M5, M6 et M7 utilisent ses résultats "
            "pour l'énergie, la maintenance et l'extension.</div>")
    st.graphviz_chart(diagram(), width="stretch")
    st.html('<table class="np-table"><tr><th>Module</th><th>Question</th><th>Modèle</th>'
            "<th>Résultat</th></tr>" + "".join(
                f'<tr><td><span class="badge" style="background:{s.color}">{s.code}</span></td>'
                f"<td><b>{s.title}</b> · {s.question}</td><td><b>{s.model}</b></td>"
                f"<td>{s.output}</td></tr>" for s in MODULES) + "</table>")
    st.html('<div class="np-foot">Projet de recherche opérationnelle · Python, Streamlit, '
            "Gurobi, Plotly, Folium</div>")

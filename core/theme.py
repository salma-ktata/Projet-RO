"""Couleurs, gabarit Plotly et format des nombres, partages par toute l'interface.

Les memes couleurs sont reprises dans .streamlit/config.toml.
"""
import math

import plotly.graph_objects as go
import plotly.io as pio

# ------------------------------------------------------------------ palette
BG = "#FFFFFF"            # fond
BG_2 = "#EDF2F3"          # fond secondaire (teinte de la couleur principale)
BORDER = "#D3D9E0"        # bordures, separateurs
GRID = "#E4E8ED"          # quadrillage des graphiques
TEXT = "#1B232C"          # texte (15,9:1 sur blanc)
TEXT_2 = "#475261"        # texte secondaire, unites, axes (8,1:1)
NEUTRAL = "#8E99A6"       # elements non retenus (formes uniquement)
NEUTRAL_LIGHT = "#A9B4C0"  # liens candidats, scenarios hors reference
PRIMARY = "#0B6670"       # couleur principale, M1 et sites (6,7:1)
PRIMARY_2 = "#4D939B"     # teintes de la couleur principale
PRIMARY_3 = "#8FC0C5"
PRIMARY_4 = "#E0EEEF"
BLUE = "#2F62A8"          # M2 : reseau fibre (6,1:1)
BLUE_4 = "#E5ECF6"
VIOLET = "#6E4C9E"        # M3 : bande passante et revenu (6,6:1)
VIOLET_4 = "#EEE9F5"
WINE = "#9E3C5C"          # M4 : securisation, liens de secours (6,5:1), distinct du bleu M2
WINE_4 = "#F5E9ED"        # (daltonisme : dE 13 avec BLUE ; liens de secours en pointilles)
ACCENT = "#B7791F"        # ocre : avertissements, sites satures (formes)
ACCENT_TEXT = "#8A5A12"   # ocre pour du texte (5,9:1)
ERROR = "#B42318"         # erreurs uniquement

FONT = "Inter, 'Segoe UI', system-ui, -apple-system, Helvetica, Arial, sans-serif"

# une couleur par module (cartes KPI, schema, graphiques)
MODULE_COLORS = {"m1": PRIMARY, "m2": BLUE, "m3": VIOLET, "m4": WINE,
                 "m5": "#2F7A4A", "m6": "#80562E", "m7": "#5E6420"}   # M5-M7 : reserves (AA)
MODULE_TINTS = {"m1": PRIMARY_4, "m2": BLUE_4, "m3": VIOLET_4, "m4": WINE_4,
                "m5": "#E6F1EA", "m6": "#F2EAE2", "m7": "#EEEFE0"}

# services de M3 (les trois premiers : voix, video, internet)
SERVICE_COLORS = [PRIMARY, BLUE, VIOLET, ACCENT, WINE, NEUTRAL]   # services ajoutes : ocre...

# ------------------------------------------------------------------ Plotly
TEMPLATE = "netplan"

pio.templates[TEMPLATE] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=14, color=TEXT),
        title=dict(font=dict(size=17, color=TEXT, weight=700), x=0, xanchor="left",
                   y=0.98, yanchor="top", pad=dict(l=2)),
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        colorway=[PRIMARY, BLUE, VIOLET, NEUTRAL, ACCENT],
        separators=", ",                       # 4 470,5 (francais)
        margin=dict(l=8, r=8, t=60, b=8),
        xaxis=dict(showgrid=False, linecolor=BORDER, ticks="outside", tickcolor=BORDER,
                   title=dict(font=dict(size=13, color=TEXT_2, weight=600), standoff=8),
                   tickfont=dict(size=13, color=TEXT_2), automargin=True, zeroline=False),
        yaxis=dict(gridcolor=GRID, linecolor=BORDER, zeroline=False,
                   title=dict(font=dict(size=13, color=TEXT_2, weight=600), standoff=8),
                   tickfont=dict(size=13, color=TEXT_2), automargin=True),
        legend=dict(orientation="h", x=1, xanchor="right", y=1.02, yanchor="bottom",
                    title=dict(text=""), font=dict(size=13, color=TEXT)),
        hoverlabel=dict(bgcolor=BG, bordercolor=BORDER, font=dict(family=FONT, color=TEXT)),
        bargap=0.35,
        coloraxis=dict(colorbar=dict(outlinewidth=0, thickness=10,
                                     tickfont=dict(color=TEXT_2))),
    )
)
PLOTLY_CONFIG = {"displaylogo": False, "locale": "fr",
                 "modeBarButtonsToRemove": ["lasso2d", "select2d"]}

# ------------------------------------------------------------------ nombres
NNBSP = " "   # espace fine insecable (separateur des milliers)
NBSP = " "    # espace insecable (avant l'unite)


def missing(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def num(x, decimals=0, unit="", sign=False):
    """Nombre au format francais : num(4470, unit='kDT') -> '4 470 kDT'."""
    if missing(x):
        return "–"
    text = f"{abs(x):,.{decimals}f}".replace(",", NNBSP).replace(".", ",")
    if x < 0 and round(abs(x), decimals) != 0:
        text = "−" + text                      # vrai signe moins
    elif sign and round(x, decimals) != 0:
        text = "+" + text
    return f"{text}{NBSP}{unit}" if unit else text


def pct(x, decimals=1, sign=False):
    """Pourcentage : pct(77.6) -> '77,6 %'."""
    return num(x, decimals, "%", sign)


def seconds(x):
    return num(x, 2, "s")

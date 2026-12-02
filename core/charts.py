"""Carte (Folium) et graphiques (Plotly), aux couleurs de core/theme.py."""

import math

import folium
import pandas as pd
import plotly.graph_objects as go
from branca.element import MacroElement, Template

from . import theme as th
from .data import demand_columns
from .theme import num

# ====================================================================== carte

# Fond de carte clair, sans cle d'API (Esri World Light Gray)
ESRI_TILES = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/"
              "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}")
ESRI_ATTR = "Fond : Esri, HERE, Garmin, © contributeurs OpenStreetMap"

LEGEND_TEMPLATE = """
{% macro script(this, kwargs) %}
var legend = L.control({position: 'bottomright'});
legend.onAdd = function () {
    var div = L.DomUtil.create('div');
    div.innerHTML = {{ this.html|tojson }};
    return div;
};
legend.addTo({{ this._parent.get_name() }});
L.control.scale({imperial: false}).addTo({{ this._parent.get_name() }});
{% endmacro %}
"""


class Legend(MacroElement):
    """Petite legende (controle Leaflet) en bas a droite, et echelle en km."""

    def __init__(self, items):
        super().__init__()
        self._name = "Legend"
        rows = "".join(
            f'<div style="display:flex;align-items:center;gap:6px">'
            f'<svg width="18" height="12" viewBox="0 0 18 12">{shape}</svg>{label}</div>'
            for shape, label in items)
        self.html = (f'<style>.leaflet-control-attribution{{font:10px {th.FONT}}}</style>'
                     f'<div style="background:{th.BG};border:1px solid {th.BORDER};'
                     f'border-radius:4px;padding:7px 10px;font:13px/1.7 {th.FONT};'
                     f'color:{th.TEXT}">{rows}</div>')
        self._template = Template(LEGEND_TEMPLATE)


def _dot(fill, stroke, r=4.5, width=1.5, dash=""):
    return (f'<circle cx="9" cy="6" r="{r}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{width}" stroke-dasharray="{dash}"/>')


def _line(color, width=3, dash=""):
    return (f'<line x1="1" y1="6" x2="17" y2="6" stroke="{color}" stroke-width="{width}" '
            f'stroke-dasharray="{dash}" stroke-linecap="round"/>')


SQUARE = f'<rect x="4.5" y="1.5" width="9" height="9" rx="1" fill="{th.TEXT}"/>'


def _tip(title, *lines):
    body = "".join(f"<br>{line}" for line in lines if line)
    return folium.Tooltip(f"<b>{title}</b>{body}",
                          style=f"font-family:{th.FONT};font-size:13px;color:{th.TEXT}")


def network_map(data, res=None, closed_sites=()):
    """Zones, sites et fibre sur une carte interactive (fond clair, sans cle d'API)."""
    res = res or {}
    m1, m2, m3 = res.get("m1", {}), res.get("m2", {}), res.get("m3", {})
    m4 = res.get("m4", {}) if res.get("m4", {}).get("ok") else {}
    solved = bool(m1.get("ok"))
    core = data.params["core"]
    sites = data.sites.set_index("site_id")

    pos = {"CORE": (core["lat"], core["lon"])}
    pos.update({j: (sites.lat[j], sites.lon[j]) for j in sites.index})

    fmap = folium.Map(location=pos["CORE"], zoom_start=11, tiles=None, max_zoom=16)
    folium.TileLayer(ESRI_TILES, attr=ESRI_ATTR, name="Fond", max_zoom=16,
                     control=False).add_to(fmap)
    lats = list(data.zones.lat) + list(sites.lat) + [core["lat"]]
    lons = list(data.zones.lon) + list(sites.lon) + [core["lon"]]
    fmap.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(20, 20))

    # Zones de demande : taille = population ; anneau fonce = zone critique
    assign = m1.get("assign", {})
    for z in data.zones.itertuples():
        site = assign.get(z.zone_id)
        covered = site is not None or not solved
        demand = sum(getattr(z, c, 0) for c in demand_columns(data.services)) / 1000
        status = ("" if not solved else
                  f"Servie par {site}" if site else "Non couverte")
        folium.CircleMarker(
            (z.lat, z.lon),
            radius=4 + z.population_k / 15,
            color=th.TEXT if z.critical else (th.PRIMARY_2 if covered else th.NEUTRAL),
            weight=2 if z.critical else 1,
            fill=True,
            fill_color=th.PRIMARY_3 if covered else th.BG_2,
            fill_opacity=0.6 if covered else 0.85,
            tooltip=_tip(f"{z.zone_id} · {z.name}",
                         f"{num(z.population_k)}{th.NBSP}k habitants · "
                         f"demande {num(demand, 2, 'Gbps')}",
                         "Zone critique" if z.critical else "", status),
        ).add_to(fmap)

    # Liens fibre : candidats en pointilles, liens construits (M2) en couleur principale,
    # liens de secours (M4) en bordeaux et en tirets
    built = set(m2.get("built", []))
    added = list(m4.get("added", []))
    for link in data.links.itertuples():
        if (link.link_id in built or link.link_id in added
                or link.u not in pos or link.v not in pos):
            continue
        folium.PolyLine(
            [pos[link.u], pos[link.v]], color=th.NEUTRAL_LIGHT, weight=1.5,
            dash_array="4 4", opacity=0.9,
            tooltip=_tip(f"{link.link_id} · {link.u} – {link.v}",
                         f"{num(link.length_km, 1, 'km')}",
                         "Lien non construit" if solved else "Lien candidat"),
        ).add_to(fmap)
    length = data.links.set_index("link_id").length_km
    for e in m2.get("built", []):
        u, v = m2["ends"][e]
        folium.PolyLine(
            [pos[u], pos[v]], color=th.BLUE, weight=4, opacity=0.95,
            tooltip=_tip(f"{e} · {u} – {v}", f"{num(length[e], 1, 'km')}",
                         f"Trafic de pointe {num(m2['traffic'][e], 2, 'Gbps')}"),
        ).add_to(fmap)
    for e in added:
        u, v = m4["ends"][e]
        folium.PolyLine(
            [pos[u], pos[v]], color=th.WINE, weight=4, opacity=0.95, dash_array="9 6",
            tooltip=_tip(f"{e} · {u} – {v}", f"{num(length[e], 1, 'km')}",
                         "Lien de secours (M4) : sert seulement après une coupure",
                         f"coût {num(m4['link_cost'][e], unit='kDT')}"),
        ).add_to(fmap)

    # Sites : ouvert, sature (M3), non retenu, en panne
    opened = set(m1.get("opened", []))
    saturated = set(m3.get("saturated", []))
    closed = set(closed_sites)
    load = m1.get("load", {})
    for j in sites.index:
        cap = f"capacité {num(sites.capacity_gbps[j], 1, 'Gbps')}"
        cost = f"coût {num(sites.cost_kdt[j], unit='kDT')}"
        if j in opened:
            sat = j in saturated
            style = dict(radius=6.5, color=th.BG, weight=1.5,
                         fill_color=th.ACCENT if sat else th.PRIMARY, fill_opacity=1)
            lines = [f"Site ouvert · charge {num(load.get(j, 0), 2, 'Gbps')} · {cap}",
                     cost, "Saturé à au moins une période (M3)" if sat else ""]
        elif j in closed:
            style = dict(radius=5, color=th.TEXT, weight=1.5, dash_array="2 2",
                         fill_color=th.BG, fill_opacity=1)
            lines = ["Site en panne (scénario)", cap]
        else:
            style = dict(radius=4.5, color=th.NEUTRAL, weight=1.5,
                         fill_color=th.BG, fill_opacity=1)
            lines = ["Site non retenu" if solved else "Site candidat", cap, cost]
        folium.CircleMarker(pos[j], fill=True, tooltip=_tip(f"{j} · {sites.name[j]}", *lines),
                            **style).add_to(fmap)

    # Coeur de reseau : carre fonce (comme dans le logo)
    folium.Marker(
        pos["CORE"],
        icon=folium.DivIcon(
            html=(f'<div style="width:12px;height:12px;background:{th.TEXT};'
                  f'border:2px solid {th.BG};border-radius:2px"></div>'),
            icon_size=(16, 16), icon_anchor=(8, 8)),
        tooltip=_tip(core["name"], "Coeur de réseau"),
    ).add_to(fmap)

    # Legende : seulement ce qui est affiche
    if solved:
        items = [(_dot(th.PRIMARY_3, th.PRIMARY_2), "Zone couverte"),
                 (_dot(th.BG_2, th.NEUTRAL, width=1), "Zone non couverte")]
    else:
        items = [(_dot(th.PRIMARY_3, th.PRIMARY_2), "Zone de demande")]
    items.append((_dot(th.BG, th.TEXT, width=2), "Zone critique"))
    if solved:
        items.append((_dot(th.PRIMARY, th.PRIMARY, r=4), "Site ouvert"))
        if saturated:
            items.append((_dot(th.ACCENT, th.ACCENT, r=4), "Site saturé"))
        items.append((_dot(th.BG, th.NEUTRAL, r=3.5), "Site non retenu"))
    else:
        items.append((_dot(th.BG, th.NEUTRAL, r=3.5), "Site candidat"))
    if closed:
        items.append((_dot(th.BG, th.TEXT, r=3.5, dash="2 2"), "Site en panne"))
    if built:
        items.append((_line(th.BLUE), "Fibre construite"))
    if added:
        items.append((_line(th.WINE, 3, "5 3"), "Lien de secours (M4)"))
    items.append((_line(th.NEUTRAL_LIGHT, 1.5, "3 3"),
                  "Lien non construit" if built else "Lien fibre candidat"))
    items.append((SQUARE, "Coeur de réseau"))
    Legend(items).add_to(fmap)
    return fmap


# ================================================================= graphiques

def _layout(fig, title, x_title, y_title, height=380, **extra):
    fig.update_layout(template=th.TEMPLATE, title=title, height=height,
                      xaxis_title=x_title, yaxis_title=y_title, **extra)
    return fig


def site_load_chart(data, m1):
    """M1 : charge de pointe de chaque site ouvert, comparee a sa capacite."""
    sites = data.sites.set_index("site_id")
    over = data.params["overbooking"]
    J = list(m1["opened"])
    cap = [sites.capacity_gbps[j] for j in J]
    fig = go.Figure()
    fig.add_bar(x=J, y=[m1["load"][j] for j in J], name="Charge de pointe",
                marker_color=th.PRIMARY,
                hovertemplate="%{x} : %{y:.2f} Gbps<extra>Charge de pointe</extra>")
    fig.add_bar(x=J, y=cap, name="Capacité radio", marker_color=th.NEUTRAL_LIGHT,
                hovertemplate="%{x} : %{y:.1f} Gbps<extra>Capacité radio</extra>")
    fig.add_scatter(x=J, y=[c * over for c in cap], mode="markers",
                    name=f"Capacité × surréservation ({num(over, 2)})",
                    marker=dict(symbol="line-ew", size=26, line=dict(width=2, color=th.TEXT_2)),
                    hovertemplate="%{x} : %{y:.2f} Gbps<extra>Limite M1</extra>")
    return _layout(fig, "M1 · Charge affectée à chaque site ouvert", "Site", "Débit (Gbps)",
                   barmode="group")


def bandwidth_chart(m3):
    """M3 : trafic servi par periode et par service, et demande totale."""
    df = pd.DataFrame(m3["by_period"])
    periods = list(dict.fromkeys(df.period))
    fig = go.Figure()
    for color, (service, part) in zip(th.SERVICE_COLORS * 3,
                                      df.groupby("service", sort=False)):
        fig.add_bar(x=part.period, y=part.served, name=service, marker_color=color,
                    hovertemplate="%{x} : %{y:.2f} Gbps<extra>" + service + "</extra>")
    total = df.groupby("period", sort=False).demand.sum().reindex(periods)
    fig.add_scatter(x=periods, y=total.values, name="Demande totale", mode="lines+markers",
                    line=dict(color=th.TEXT, width=1.5, dash="dot"), marker=dict(size=5),
                    hovertemplate="%{x} : %{y:.2f} Gbps<extra>Demande totale</extra>")
    return _layout(fig, "M3 · Trafic servi par période", "Période", "Débit servi (Gbps)",
                   barmode="stack")


def duals_chart(m3):
    """M3 : valeur duale de la capacite radio (site x periode)."""
    df = pd.DataFrame([{"Site": j, "Periode": t, "Valeur": v}
                       for (j, t), v in m3["duals"].items()])
    table = df.pivot(index="Site", columns="Periode", values="Valeur")
    table = table[list(dict.fromkeys(df.Periode))]
    text = [[num(v) if v > 1e-6 else "" for v in row] for row in table.values]
    fig = go.Figure(go.Heatmap(
        z=table.values, x=list(table.columns), y=list(table.index), text=text,
        texttemplate="%{text}", textfont=dict(size=12),
        colorscale=[[0, th.BG], [0.0001, "#F4E7D1"], [1, th.ACCENT]], zmin=0,
        xgap=2, ygap=2, colorbar=dict(title=dict(text="DT/Gbps", side="top")),
        hovertemplate="%{y}, %{x} : %{z:.0f} DT par Gbps<extra></extra>"))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return _layout(fig, "M3 · Gain pour 1 Gbps de capacité radio en plus (valeurs duales)",
                   "Période", "Site", height=90 + 26 * len(table), plot_bgcolor=th.BG_2)


def distance_chart(m2):
    """M2 : distance fibre du coeur a chaque site ouvert (Dijkstra)."""
    dist = sorted(((j, d) for j, d in m2["dist_km"].items() if d is not None),
                  key=lambda x: x[1])
    fig = go.Figure(go.Bar(
        x=[d for _, d in dist], y=[j for j, _ in dist], orientation="h",
        marker_color=th.BLUE, text=[num(d, 1) for _, d in dist], textposition="outside",
        cliponaxis=False, hovertemplate="%{y} : %{x:.1f} km<extra></extra>"))
    fig.update_xaxes(showgrid=True, gridcolor=th.GRID)
    fig.update_yaxes(showgrid=False)
    return _layout(fig, "M2 · Distance fibre coeur → site (Dijkstra)", "Distance (km)", "",
                   height=90 + 26 * len(dist))


def cut_chart(m4):
    """M4 : trafic acheminable apres la coupure de chaque lien de M2, sans puis avec les liens
    de secours (graphique en haltere : une ligne par coupure, du pire cas au moins grave)."""
    cuts = sorted(m4["cuts"], key=lambda c: (c["before"], c["after"]))
    names = [f"{c['link']} · {c['u']}–{c['v']}" for c in cuts]
    skipped = m4.get("skipped")
    fig = go.Figure()
    ring = dict(width=2, color=th.BG)
    if not skipped:
        # segment avant -> apres (gris recessif)
        xs, ys = [], []
        for name, c in zip(names, cuts):
            xs += [c["before"], c["after"], None]
            ys += [name, name, None]
        fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=th.NEUTRAL_LIGHT, width=2),
                        hoverinfo="skip", showlegend=False)

    def tip(c, when):
        iso = c["isolated_" + when]
        crit = c["critical_lost_" + when]
        return (f"{num(c[when], 1, '%')} du trafic"
                + (f"<br>sites isolés : {', '.join(iso)}" if iso else "<br>aucun site isolé")
                + (f"<br>zone critique sans service : {', '.join(crit)}" if crit else ""))

    before_name = "Réseau M2 seul"
    fig.add_scatter(
        x=[c["before"] for c in cuts], y=names, mode="markers+text", name=before_name,
        marker=dict(size=11, color=th.BLUE, line=ring),
        text=[before_name if k == 0 and not skipped else "" for k in range(len(cuts))],
        textposition="middle left", textfont=dict(color=th.TEXT_2, size=12),
        customdata=[tip(c, "before") for c in cuts],
        hovertemplate="%{y} coupé · réseau M2 seul<br>%{customdata}<extra></extra>")
    if not skipped:
        fig.add_scatter(
            x=[c["after"] for c in cuts], y=names, mode="markers+text", name="Avec secours (M4)",
            marker=dict(size=11, color=th.WINE, line=ring),
            text=["avec secours" if k == 0 else "" for k in range(len(cuts))],
            textposition="middle right", textfont=dict(color=th.TEXT_2, size=12),
            customdata=[tip(c, "after") for c in cuts],
            hovertemplate="%{y} coupé · avec secours (M4)<br>%{customdata}<extra></extra>")
    low = min([c["before"] for c in cuts] + [100.0])
    fig.update_xaxes(range=[max(0, low - 9), 101.5], ticksuffix=" %", showgrid=True,
                     gridcolor=th.GRID)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    title = ("M4 · Trafic acheminable après la coupure de chaque lien"
             if not skipped else "M4 désactivé · Trafic acheminable après chaque coupure (réseau M2)")
    return _layout(fig, title, "Trafic acheminable (% de la demande de pointe)", "",
                   height=110 + 28 * len(cuts), showlegend=not skipped)


def curve_chart(rows):
    """M4 : cout de securisation selon la part du trafic non critique garantie apres une
    coupure (zones critiques toujours a 100 %). Escalier : entre deux points, le cout du
    point suivant suffit."""
    pts = [r for r in rows if r["rule"] == "uniform" and r["ok"]]
    qos = next((r for r in rows if r["rule"] == "qos" and r["ok"]), None)
    fig = go.Figure()
    fig.add_scatter(
        x=[r["share"] for r in pts], y=[r["cost"] for r in pts], mode="lines+markers",
        line=dict(color=th.WINE, width=2, shape="vh"),
        marker=dict(size=8, color=th.WINE, line=dict(width=2, color=th.BG)),
        customdata=[r["links"] for r in pts], showlegend=False,
        hovertemplate="%{x:.0f} % garanti : %{y:,.0f} kDT · %{customdata} liens<extra></extra>")
    if qos:
        fig.add_scatter(
            x=[qos["share"]], y=[qos["cost"]], mode="markers", showlegend=False,
            marker=dict(size=14, symbol="diamond", color=th.WINE, line=dict(width=2, color=th.BG)),
            customdata=[qos["links"]],
            hovertemplate=("Règle par défaut (QoS de M3) : %{x:.0f} % en moyenne<br>"
                           "%{y:,.0f} kDT · %{customdata} liens<extra></extra>"))
        fig.add_annotation(x=qos["share"], y=qos["cost"], ax=40, ay=-46,
                           text=f"Règle par défaut (QoS de M3) : {num(qos['cost'], unit='kDT')}",
                           showarrow=True, arrowcolor=th.TEXT_2, arrowwidth=1,
                           font=dict(color=th.TEXT, size=13), xanchor="left")
    fig.update_xaxes(range=[-3, 103], ticksuffix=" %", showgrid=True, gridcolor=th.GRID)
    fig.update_yaxes(rangemode="tozero")
    return _layout(fig, "M4 · Coût de sécurisation selon le niveau de protection",
                   "Part du trafic non critique garantie après une coupure",
                   "Coût des liens de secours (kDT)", height=400)


def compare_chart(kpi_df, column, reference=None, title=None):
    """Un indicateur pour chaque scenario ; la reference en couleur principale."""
    names = list(kpi_df["Scenario"])
    reference = reference if reference in names else names[0]
    values = list(pd.to_numeric(kpi_df[column], errors="coerce"))
    ref = values[names.index(reference)]
    decimals = 1 if ("%" in column or "km" in column) else 0
    labels = []
    for name, v in zip(names, values):
        if v is None or math.isnan(v):
            labels.append("infaisable")
        elif name == reference or ref is None or math.isnan(ref) or ref == 0:
            labels.append(num(v, decimals))
        else:
            labels.append(f"{num(v, decimals)}  ({th.pct(100 * (v - ref) / ref, 1, sign=True)})")
    fig = go.Figure(go.Bar(
        x=names, y=[0 if (v is None or math.isnan(v)) else v for v in values],
        marker_line=dict(width=0),
        marker_color=[th.PRIMARY if n == reference else th.NEUTRAL_LIGHT for n in names],
        text=labels, textposition="outside", cliponaxis=False,
        textfont=dict(color=[th.TEXT if n == reference else th.TEXT_2 for n in names],
                      weight=[700 if n == reference else 400 for n in names]),
        hovertemplate="%{x} : %{y}<extra></extra>"))
    fig.update_yaxes(rangemode="tozero")
    return _layout(fig, title or column, "Scénario", title or column, height=400)

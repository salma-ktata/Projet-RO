"""Carte (Folium) et graphiques (Plotly)."""

import folium
import pandas as pd
import plotly.express as px


def network_map(data, res=None):
    """Zones, sites et fibre sur une carte interactive."""

    res = res or {}
    m1, m2 = res.get("m1", {}), res.get("m2", {})
    core = data.params["core"]

    fmap = folium.Map(
        location=(core["lat"], core["lon"]),
        zoom_start=11
    )

    sites = data.sites.set_index("site_id")

    pos = {
        "CORE": (core["lat"], core["lon"])
    }

    pos.update({
        j: (sites.lat[j], sites.lon[j])
        for j in sites.index
    })

    # Zones : vert = couverte, gris = non couverte, rouge = critique
    for z in data.zones.itertuples():
        site = m1.get("assign", {}).get(z.zone_id)

        color = (
            "red" if z.critical
            else ("green" if site else "gray")
        )

        folium.CircleMarker(
            (z.lat, z.lon),
            radius=4 + z.population_k / 15,
            color=color,
            fill=True,
            tooltip=(
                f"{z.name} ({z.population_k}k hab.) "
                f"-> {site or 'non couverte'}"
            )
        ).add_to(fmap)

    # Fibre construite (M2)
    for e in m2.get("built", []):
        u, v = m2["ends"][e]

        folium.PolyLine(
            [pos[u], pos[v]],
            color="purple",
            weight=4,
            tooltip=f"{e} : {m2['traffic'][e]:.1f} Gbps"
        ).add_to(fmap)

    # Sites : bleu = ouvert (M1), gris clair = non retenu
    for j in sites.index:
        if j in m1.get("opened", []):
            folium.Marker(
                pos[j],
                icon=folium.Icon(
                    color="blue",
                    icon="signal",
                    prefix="fa"
                ),
                tooltip=f"{j} {sites.name[j]}"
            ).add_to(fmap)

        else:
            folium.CircleMarker(
                pos[j],
                radius=3,
                color="lightgray",
                tooltip=f"{j} non retenu"
            ).add_to(fmap)

    folium.Marker(
        pos["CORE"],
        icon=folium.Icon(
            color="black",
            icon="server",
            prefix="fa"
        ),
        tooltip=core["name"]
    ).add_to(fmap)

    return fmap


def site_load_chart(data, m1):
    cap = data.sites.set_index("site_id").capacity_gbps

    df = pd.DataFrame([
        {
            "Site": j,
            "Charge de pointe (Gbps)": m1["load"][j],
            "Capacite (Gbps)": cap[j]
        }
        for j in m1["opened"]
    ])

    return px.bar(
        df,
        x="Site",
        y=[
            "Charge de pointe (Gbps)",
            "Capacite (Gbps)"
        ],
        barmode="group",
        title="M1 - Charge affectee a chaque site"
    )


def bandwidth_chart(m3):
    df = pd.DataFrame(m3["by_period"])

    return px.bar(
        df,
        x="period",
        y="served",
        color="service",
        title="M3 - Trafic servi par periode (Gbps)",
        labels={
            "period": "Periode",
            "served": "Gbps",
            "service": "Service"
        }
    )


def duals_chart(m3):
    df = pd.DataFrame([
        {
            "Site": j,
            "Periode": t,
            "Valeur": v
        }
        for (j, t), v in m3["duals"].items()
    ])

    table = df.pivot(
        index="Site",
        columns="Periode",
        values="Valeur"
    )

    return px.imshow(
        table,
        text_auto=".0f",
        color_continuous_scale="Reds",
        aspect="auto",
        title=(
            "M3 - Gain (DT) pour 1 Gbps de capacite "
            "en plus (valeurs duales)"
        )
    )


def compare_chart(kpi_df, column):
    return px.bar(
        kpi_df,
        x="Scenario",
        y=column,
        color="Scenario",
        text_auto=True,
        title=column
    )


"""Module M5 : optimisation de la consommation energetique du reseau 5G."""

import time

import gurobipy as gp
from gurobipy import GRB


DEFAULTS = {
    "idle_kw": 3.0,
    "kw_per_gbps": 1.0,
    "battery_kwh": 40.0,
    "battery_kw": 10.0,
    "efficiency": 0.9,
}


def solve_m5(data, m1, demand_mult=1.0, **override):
    """
    Minimise le cout journalier d'energie des sites ouverts par M1.

    Les batteries permettent de stocker l'energie pendant les periodes
    moins cheres et de la restituer pendant les periodes plus couteuses.
    """

    if not m1 or not m1.get("ok"):
        return {
            "ok": False,
            "message": "Le resultat du module M1 est indisponible.",
        }

    params = {**DEFAULTS, **data.params.get("energy", {}), **override}

    idle_kw = float(params["idle_kw"])
    kw_per_gbps = float(params["kw_per_gbps"])
    battery_kwh = float(params["battery_kwh"])
    battery_kw = float(params["battery_kw"])
    efficiency = float(params["efficiency"])

    if (
        idle_kw < 0
        or kw_per_gbps < 0
        or battery_kwh < 0
        or battery_kw < 0
        or not 0 < efficiency <= 1
        or demand_mult < 0
    ):
        return {"ok": False, "message": "Parametres energetiques invalides."}

    zones = data.zones.set_index("zone_id")
    periods = data.periods.to_dict("records")

    if not periods:
        return {"ok": False, "message": "Aucune periode energetique disponible."}

    required_columns = {
        "load_factor",
        "energy_price_dt_kwh",
    }
    if not required_columns.issubset(data.periods.columns):
        return {
            "ok": False,
            "message": "Colonnes energetiques manquantes dans periods.csv.",
        }

    demand_columns = ["dem_" + str(s) for s in data.services.service]   # un par service
    if not set(demand_columns).issubset(zones.columns):
        return {
            "ok": False,
            "message": "Colonnes de demande manquantes dans zones.csv.",
        }

    opened = list(m1["opened"])
    assign = m1["assign"]

    if not opened:
        return {"ok": False, "message": "Aucun site ouvert par M1."}

    hours = 24.0 / len(periods)

    # Calcul du trafic affecte a chaque site et chaque periode.
    traffic = {}
    energy_need = {}

    for j in opened:
        assigned_zones = [
            z for z, site in assign.items()
            if site == j and z in zones.index
        ]

        base_demand = sum(
            sum(float(zones.loc[z, col]) for col in demand_columns)
            for z in assigned_zones
        ) / 1000.0

        for t, period in enumerate(periods):
            traffic[j, t] = (
                base_demand
                * float(demand_mult)
                * float(period["load_factor"])
            )

            energy_need[j, t] = (
                idle_kw + kw_per_gbps * traffic[j, t]
            ) * hours

    start = time.time()

    try:
        model = gp.Model("M5_Energie")
        model.Params.OutputFlag = 0

        # Variables de decision : achat, charge, decharge et niveau batterie.
        buy = model.addVars(opened, range(len(periods)), lb=0, name="buy")
        charge = model.addVars(opened, range(len(periods)), lb=0, name="charge")
        discharge = model.addVars(opened, range(len(periods)), lb=0, name="discharge")
        soc = model.addVars(
            opened,
            range(len(periods)),
            lb=0,
            ub=battery_kwh,
            name="soc",
        )

        # Fonction objectif : minimiser le cout total d'electricite.
        model.setObjective(
            gp.quicksum(
                float(periods[t]["energy_price_dt_kwh"]) * buy[j, t]
                for j in opened
                for t in range(len(periods))
            ),
            GRB.MINIMIZE,
        )

        for j in opened:
            for t in range(len(periods)):
                previous = (t - 1) % len(periods)

                # Equilibre energetique du site.
                model.addConstr(
                    buy[j, t] + discharge[j, t]
                    == energy_need[j, t] + charge[j, t],
                    name=f"balance_{j}_{t}",
                )

                # Evolution cyclique de la batterie.
                model.addConstr(
                    soc[j, t]
                    == soc[j, previous]
                    + efficiency * charge[j, t]
                    - discharge[j, t],
                    name=f"battery_{j}_{t}",
                )

                # Limites de puissance de charge et de decharge.
                model.addConstr(
                    charge[j, t] <= battery_kw * hours,
                    name=f"charge_limit_{j}_{t}",
                )
                model.addConstr(
                    discharge[j, t] <= battery_kw * hours,
                    name=f"discharge_limit_{j}_{t}",
                )

        model.optimize()
        elapsed = time.time() - start

        if model.Status != GRB.OPTIMAL:
            return {
                "ok": False,
                "message": f"Optimisation non terminee. Statut Gurobi : {model.Status}",
                "time": elapsed,
            }

        # Cout sans batterie : achat direct de toute l'energie necessaire.
        cost_without_battery = sum(
            float(periods[t]["energy_price_dt_kwh"])
            * energy_need[j, t]
            for j in opened
            for t in range(len(periods))
        )

        cost = float(model.ObjVal)

        saving_pct = (
            100.0 * (cost_without_battery - cost) / cost_without_battery
            if cost_without_battery > 0
            else 0.0
        )

        per_period = []

        for t, period in enumerate(periods):
            total_need = sum(energy_need[j, t] for j in opened)
            total_buy = sum(buy[j, t].X for j in opened)
            total_charge = sum(charge[j, t].X for j in opened)
            total_discharge = sum(discharge[j, t].X for j in opened)

            per_period.append({
                "period": period["period"],
                "label": period["label"],
                "price": float(period["energy_price_dt_kwh"]),
                "energy_kwh": total_need,
                "buy_kwh": total_buy,
                "charge_kwh": total_charge,
                "discharge_kwh": total_discharge,
                "cost_dt": total_buy * float(
                    period["energy_price_dt_kwh"]
                ),
            })

        return {
            "ok": True,
            "cost": cost,
            "cost_without_battery": cost_without_battery,
            "saving_pct": saving_pct,
            "per_period": per_period,
            "params": params,
            "size": (model.NumVars, model.NumConstrs),
            "time": elapsed,
            "traffic": traffic,
            "energy_need": energy_need,
        }

    except gp.GurobiError as exc:
        return {
            "ok": False,
            "message": f"Erreur Gurobi : {exc}",
        }

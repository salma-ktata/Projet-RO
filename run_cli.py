"""Lance tous les scenarios sans interface et ecrit dans results/ :
comparaison.csv, carte_reference.html, m4_coupures.csv (effet de chaque coupure)
et m4_courbe.csv (cout de securisation selon le niveau de protection).
Usage : python run_cli.py
"""

import os

import pandas as pd

from core.charts import network_map
from core.data import load_folder
from core.m4_resilience import protection_curve
from core.pipeline import PRESETS, kpis, result_tables, run

data = load_folder()
results = [run(data, sc) for sc in PRESETS]
table = pd.DataFrame([kpis(r) for r in results])

os.makedirs("results", exist_ok=True)
table.to_csv("results/comparaison.csv", index=False)

ref = results[0]
network_map(data, ref).save("results/carte_reference.html")
result_tables(data, ref)["M4_coupures"].to_csv("results/m4_coupures.csv", index=False)
pd.DataFrame(protection_curve(data, ref["m1"], ref["m2"])).to_csv("results/m4_courbe.csv",
                                                                   index=False)

print(table.set_index("Scenario").T.to_string())

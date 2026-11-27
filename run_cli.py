"""Lance tous les scenarios sans interface et ecrit results/comparaison.csv
Usage : python run_cli.py
"""

import os

import pandas as pd

from core.charts import network_map
from core.data import load_folder
from core.pipeline import PRESETS, kpis, run

data = load_folder()
results = [run(data, sc) for sc in PRESETS]
table = pd.DataFrame([kpis(r) for r in results])

os.makedirs("results", exist_ok=True)
table.to_csv("results/comparaison.csv", index=False)

network_map(data, results[0]).save("results/carte_reference.html")

print(table.set_index("Scenario").T.to_string())

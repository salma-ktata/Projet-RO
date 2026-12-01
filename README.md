# NetPlan 5G Tunis
 
Aide à la décision pour déployer un réseau 5G dans le Grand Tunis (projet RO, RT3).
Python + Gurobi + Streamlit.
 
Quatre modèles d'optimisation reliés : la sortie de chaque module est l'entrée du suivant.
Un module complémentaire (M6) lit les résultats de la chaîne sans la modifier.
 
| Module | Question | Type |
|---|---|---|
| M1 `core/m1_sites.py` | Quels sites d'antennes ouvrir avec le budget pour couvrir le plus d'habitants ? | PLNE |
| M2 `core/m2_fibre.py` | Quels liens fibre construire pour relier ces sites au coeur de réseau ? (+ Dijkstra) | PLM |
| M4 `core/m4_resilience.py` | Quels liens de secours ajouter, au moindre coût, pour que le réseau résiste à la coupure de n'importe quel lien ? (+ PL, Edmonds-Karp) | PLM |
| M3 `core/m3_bandwidth.py` | Quel débit servir par service et par période pour maximiser le revenu ? | PL |
| M6 `core/m6_maintenance.py` | Quels sites un technicien visite-t-il dans sa journée, et dans quel ordre, pour traiter d'abord les sites prioritaires ? | PLNE |
 
Enchaînement M1 → M2 → M4 → M3 : M1 → M2 (sites ouverts et leur charge), M2 → M4 (réseau
construit, un arbre), M1 → M4 (zones critiques et demande), M4 → M3 (réseau sécurisé),
M1 → M3 (zones de chaque site). M3 est ensuite relancé après la coupure de chaque lien de M2.
 
M6 est un module complémentaire : il lit M1 (sites ouverts, zones critiques) et M3 (sites
saturés, qui reçoivent une priorité 2). Il ne fait jamais échouer la chaîne : s'il n'a pas de
solution, son message reste dans son onglet.
 
Résultat du scénario de référence : 10 sites ouverts, 77,6 % de la population couverte,
13 liens fibre (74,5 km, 4 470 kDT), 36 420 DT de revenu par jour, 99,6 % du trafic servi.
Le réseau de M2 est un arbre : chaque coupure isole des sites (l'hôpital, l'aéroport ou
El Manar pour L01, L05, L03) et rend M3 infaisable. M4 ajoute 5 liens de secours
(42,3 km, 2 537 kDT) : M3 reste faisable après chacune des 13 coupures, avec au moins
33 883 DT de revenu par jour. Sécuriser seulement les zones critiques coûte 410 kDT.
 
Tournée de maintenance (M6, journée de 8 h, 45 min par visite) : 7 sites visités sur 10, dont
les 3 sites critiques, 57,6 km, 7,2 h ; S08, S09 et S14 sont remis à plus tard.
 
Modèle complet de M4 (ensembles, variables, contraintes, résultats) : `docs/M4_securisation.md`.
 
## Installation
 
Il faut Python 3 et une licence Gurobi (la licence limitée fournie avec `gurobipy` suffit).
 
```powershell
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux : source .venv/bin/activate
pip install -r requirements.txt
```
 
## Lancement
 
```powershell
python -m streamlit run app.py   # interface -> http://localhost:8501
python run_cli.py                # tous les scénarios -> results/
python -m pytest -q              # tests automatiques
python check_m1_m2.py            # contrôle de M1 et M2 -> TOUT EST BON
python check_m4.py               # contrôle de M4 -> TOUT EST BON
```
 
M4 est le plus gros modèle (828 variables et 1 515 contraintes en référence) : il reste sous
la limite de la licence gratuite (2 000) pour toute la plage de l'interface avec la protection
par défaut. Avec la protection totale et une demande et un budget très élevés, un message
indique que la licence limitée est dépassée ou que la capacité des liens est insuffisante.
 
## Interface
 
- **Accueil** : description du problème et enchaînement M1 → M2 → M4 → M3 (avec M6 en module
  complémentaire).
- **Données** : import d'un classeur Excel (une feuille par table) ou d'un fichier JSON, export Excel,
  tables modifiables (demande, réseau), paramètres modifiables (budget, surréservation, coût de la fibre,
  capacité d'un lien) et aperçu du réseau sur la carte.
  - Les modifications ne sont prises en compte qu'après « Enregistrer les modifications »,
    « Appliquer les paramètres » ou « Importer ». Elles restent alors valables sur toutes les pages,
    jusqu'à la fermeture ou au rechargement de la page du navigateur.
  - « Sauvegarder dans data/ » écrit les tables et les paramètres dans `data/` (après confirmation) :
    elles survivent alors au redémarrage. Les anciens fichiers sont d'abord copiés dans
    `data/backup/<date-heure>/`.
  - « Revenir aux données de référence » relit `data/`.
- **Optimisation** : choix d'un scénario (demande, budget, coût de la fibre, sites en panne,
  protection contre les coupures), indicateurs, carte, et résultats de M1, M2, M4, M3 et M6
  (graphiques, tableaux, valeurs duales). Export Excel.
  - Protection (M4) : *QoS minimale de M3* (par défaut : zones critiques à 100 %, autres zones à
    la part minimale de chaque service), *Trafic total*, *Zones critiques seules* ou *Aucune*.
  - Onglet M4 : liens de secours, trafic acheminable après chaque coupure (avant / après M4),
    M3 relancé après chaque coupure, courbe coût / niveau de protection.
  - Onglet M6 : tournée du technicien (carte), ordre de visite avec la priorité de chaque site,
    sites remis à plus tard.
- **Comparer des scénarios** : indicateurs de plusieurs scénarios et écarts par rapport à une référence
  (dont *Protection totale*, *Zones critiques seules* et *Sans protection*), et le nombre de sites
  visités par M6.
- **Modules** (une page par module, pour le tester seul) : chaque page part des entrées de la chaîne
  de référence, que l'on peut modifier, puis résout seulement ce module. Option « Entrées » : M2 peut
  partir du résultat de la page M1, M4 de celui de la page M2, M3 de celui de la page M2 ou M4, pour
  enchaîner les modules pas à pas (la demande choisie sur M1 suit jusqu'à M3).
  - **M1** : demande, budget, surréservation, sites en panne.
  - **M2** : sites ouverts et charge de chaque site (tableau modifiable), coût de la fibre,
    capacité d'un lien.
  - **M4** : réseau à sécuriser (liens), niveau de protection (dont une part personnalisée),
    coût de la fibre, capacité d'un lien, M3 relancé ou non après chaque coupure.
  - **M3** : réseau (M2, M2 + M4 ou liens choisis), coupure d'un lien, demande, services et
    périodes modifiables.
  - **M6** : durée de la journée et durée d'une visite. M6 peut partir de la chaîne de référence
    ou du résultat de la page M1 (dans ce cas, il n'y a pas de sites saturés, donc pas de
    priorité 2).
Les données sont vérifiées à chaque import et avant chaque calcul ou sauvegarde (`check()` dans
`core/data.py`) : colonnes, identifiants uniques, extrémités des liens existantes, valeurs positives,
bornes. Les erreurs sont listées en français avec la table et les identifiants concernés.
 
## Données (`data/`)
 
- `zones.csv` : zones de demande (population, zone critique, demande voix/vidéo/internet en Mbps)
- `sites.csv` : sites candidats (coût, capacité radio, rayon de couverture)
- `fibre_links.csv` : liens fibre possibles (extrémités, longueur)
- `services.csv` : revenu par Gbps et qualité de service minimale
- `periods.csv` : 6 périodes de 4 h et leur facteur de charge
- `params.json` : budget, surréservation, coût de la fibre, capacité d'un lien, position du coeur,
  et section `maintenance` pour M6 (vitesse, détour, durée d'une visite, durée de la journée)
Les données sont illustratives (coordonnées approximatives, demande estimée).
 
## Organisation du code
 
```
app.py                  interface Streamlit : configuration, navigation, barre latérale
ui/common.py            session, styles, composants communs (cartes d'indicateurs, carte...)
ui/pages/               Accueil, Données, Optimisation (chaîne complète), Comparer
ui/modules/             un fichier par module : description, affichage des résultats, page du
                        module seul ; la liste et l'ordre des modules sont dans __init__.py
core/standalone.py      entrées d'un module testé seul (à partir de la chaîne de référence)
core/data.py            chargement, vérification, sauvegarde, export Excel
core/m1_sites.py        M1 (PLNE)
core/m2_fibre.py        M2 (PLM) et Dijkstra
core/m3_bandwidth.py    M3 (PL) et valeurs duales
core/m4_resilience.py   M4 (PLM), trafic après coupure (PL), vérification (Edmonds-Karp)
core/m6_maintenance.py  M6 (PLNE) : tournée de maintenance, sous-tours exclus par MTZ
core/pipeline.py        enchaînement M1 -> M2 -> M4 -> M3 (puis M6), scénarios, indicateurs
core/charts.py          carte Folium et graphiques Plotly
core/theme.py           couleurs et format des nombres (repris dans .streamlit/config.toml)
assets/                 logo
docs/                   M4_securisation.md (modèle et résultats de M4),
                        NetPlan_5G_Tunis_dossier.pdf (dossier de présentation)
tests/                  tests pytest (modèles dont M4 et M6, données, modules testés seuls)
check_m1_m2.py          contrôle de M1 et M2 sans interface
check_m4.py             contrôle de M4 sans interface
run_cli.py              tous les scénarios sans interface (+ coupures et courbe de M4)
```
 
### Ajouter un module
 
1. `core/m5_xxx.py` : le modèle (fonction `solve_m5`).
2. `ui/modules/m5.py` : sa description (`SPEC`), l'affichage de ses résultats et sa page
   (partir de `ui/modules/m2.py`).
3. L'ajouter à `MODULES` dans `ui/modules/__init__.py`, à sa place dans la chaîne.
4. `core/pipeline.py` : l'appeler dans `run()` (et ses indicateurs dans `kpis()` si besoin).
5. `core/theme.py` : sa couleur dans `MODULE_COLORS` et `MODULE_TINTS`.
L'accueil, les onglets de la page Optimisation, la page du module et les messages d'erreur
suivent automatiquement.
 
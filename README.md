# NetPlan 5G Tunis

Aide à la décision pour déployer un réseau 5G dans le Grand Tunis (projet RO, RT3).
Python + Gurobi + Streamlit.

Quatre modèles d'optimisation reliés : la sortie de chaque module est l'entrée du suivant.
Trois modules complémentaires (M5, M6, M7) lisent les résultats de la chaîne sans la modifier.

| Module | Question | Type |
|---|---|---|
| M1 `core/m1_sites.py` | Quels sites d'antennes ouvrir avec le budget pour couvrir le plus d'habitants ? | PLNE |
| M2 `core/m2_fibre.py` | Quels liens fibre construire pour relier ces sites au coeur de réseau ? (+ Dijkstra) | PLM |
| M4 `core/m4_resilience.py` | Quels liens de secours ajouter, au moindre coût, pour que le réseau résiste à la coupure de n'importe quel lien ? (+ PL, Edmonds-Karp) | PLM |
| M3 `core/m3_bandwidth.py` | Quel débit servir par service et par période pour maximiser le revenu ? | PL |
| M5 `core/m5_energie.py` | Quand acheter l'électricité des sites, et quand charger ou décharger leurs batteries, pour payer l'énergie le moins cher possible ? | PL |
| M6 `core/m6_maintenance.py` | Quels sites un technicien visite-t-il dans sa journée, et dans quel ordre, pour traiter d'abord les sites prioritaires ? | PLNE |
| M7 `core/m7_extension.py` | Quels sites étendre, quelle année et de combien, pour suivre la croissance de la demande avec un budget annuel ? | PLM |

Enchaînement M1 → M2 → M4 → M3 : M1 → M2 (sites ouverts et leur charge), M2 → M4 (réseau
construit, un arbre), M1 → M4 (zones critiques et demande), M4 → M3 (réseau sécurisé),
M1 → M3 (zones de chaque site). M3 est ensuite relancé après la coupure de chaque lien de M2.

M5, M6 et M7 sont des modules complémentaires, résolus après M3. Ils ne font jamais échouer la
chaîne : s'ils n'ont pas de solution, leur message reste dans leur onglet.
- M5 lit M1 (sites ouverts et leur charge) : énergie consommée par période, achetée au prix
  de la période ou prise dans les batteries des sites.
- M6 lit M1 (sites ouverts, zones critiques) et M3 (sites saturés, qui reçoivent une priorité 2).
- M7 lit M1 (charge de pointe des sites) et renvoie à M3 les nouvelles capacités, pour
  recalculer le revenu de la dernière année.

Résultat du scénario de référence : 10 sites ouverts, 77,6 % de la population couverte,
13 liens fibre (74,5 km, 4 470 kDT), 36 420 DT de revenu par jour, 99,6 % du trafic servi.
Le réseau de M2 est un arbre : chaque coupure isole des sites (l'hôpital, l'aéroport ou
El Manar pour L01, L05, L03) et rend M3 infaisable. M4 ajoute 5 liens de secours
(42,3 km, 2 537 kDT) : M3 reste faisable après chacune des 13 coupures, avec au moins
33 883 DT de revenu par jour. Sécuriser seulement les zones critiques coûte 410 kDT.

Énergie (M5) : 301 DT par jour avec les batteries, contre 407 DT sans (26 % d'économie) : les
batteries se chargent la nuit (0,12 DT/kWh) et alimentent les sites pendant la pointe de
16 h à 20 h (0,42 DT/kWh).

Tournée de maintenance (M6, journée de 8 h, 45 min par visite) : 7 sites visités sur 10, dont
les 3 sites critiques, 57,6 km, 7,2 h ; S08, S09 et S14 sont remis à plus tard.

Extension (M7, 3 ans, +15 % de demande par an, budget de 150 kDT par an) : 294 kDT pour étendre
S01 (année 1), S03 et S12 (année 2), S16 (année 3), sans trafic perdu (6,4 Gbps perdus
l'année 3 sans extension). M3 relancé avec la demande de l'année 3 : revenu de 49 835 à
53 221 DT par jour, trafic servi de 87,5 % à 94,7 %.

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

- **Accueil** : présentation de l'application, ce que permet chaque page, les trois étapes
  d'utilisation, puis en bas les modules : enchaînement M1 → M2 → M4 → M3 (avec M5, M6 et M7
  en modules complémentaires) et tableau des modèles.
- **Données** : import d'un classeur Excel (une feuille par table), d'un fichier JSON ou de fichiers
  CSV, export Excel,
  tables modifiables (demande, réseau), paramètres modifiables (budget, surréservation, coût de la fibre,
  capacité d'un lien) et aperçu du réseau sur la carte.
  - Import : un classeur Excel ou un fichier JSON remplace toutes les tables (le JSON peut aussi
    contenir les paramètres, l'Excel garde ceux de `data/`). Des fichiers CSV nommés comme les
    tables (`zones.csv`, `sites.csv`...) ne remplacent que ces tables ; séparateur `,` ou `;`
    (avec virgule décimale, comme un CSV enregistré par Excel en français).
  - Les modifications ne sont prises en compte qu'après « Enregistrer les modifications »,
    « Appliquer les paramètres » ou « Importer ». Elles restent alors valables sur toutes les pages,
    jusqu'à la fermeture ou au rechargement de la page du navigateur.
  - « Sauvegarder dans data/ » écrit les tables et les paramètres dans `data/` (après confirmation) :
    elles survivent alors au redémarrage. Les anciens fichiers sont d'abord copiés dans
    `data/backup/<date-heure>/`.
  - « Revenir aux données de référence » relit `data/`.
- **Optimisation** : choix d'un scénario (demande, budget, coût de la fibre, sites en panne,
  protection contre les coupures), indicateurs, carte, et résultats de M1, M2, M4, M3, M5, M6 et M7
  (graphiques, tableaux, valeurs duales). Export Excel.
  - Section *Modules complémentaires* : batteries (M5), journée du technicien et durée d'une
    visite (M6), croissance de la demande et budget annuel (M7) pour ce scénario (par défaut :
    `params.json`).
  - « Ajouter à la comparaison » : le scénario lancé (avec ces réglages) apparaît dans la page
    Comparer, à côté des scénarios prédéfinis, jusqu'au rechargement de la page.
  - Protection (M4) : *QoS minimale de M3* (par défaut : zones critiques à 100 %, autres zones à
    la part minimale de chaque service), *Trafic total*, *Zones critiques seules* ou *Aucune*.
  - Onglet M4 : liens de secours, trafic acheminable après chaque coupure (avant / après M4),
    M3 relancé après chaque coupure, courbe coût / niveau de protection.
  - Onglet M5 : énergie achetée, chargée et déchargée par période, coût par période.
  - Onglet M6 : tournée du technicien (carte), ordre de visite avec la priorité de chaque site,
    sites remis à plus tard.
  - Onglet M7 : plan d'extension par année (sites, capacité ajoutée, coût, trafic perdu) et
    revenu de M3 la dernière année, sans puis avec les nouvelles capacités.
- **Comparer des scénarios** : indicateurs de plusieurs scénarios et écarts par rapport à une référence
  (dont *Protection totale*, *Zones critiques seules*, *Sans protection*, *Batteries 80 kWh*,
  *Journée de 6 h* et *Croissance 25 %/an*), dont le coût de l'énergie (M5), le nombre de sites
  visités (M6) et le coût de l'extension (M7). Les scénarios ajoutés depuis la page Optimisation
  s'y ajoutent (bouton « Retirer vos scénarios » pour les enlever).
- **Modules** (une page par module, pour le tester seul) : chaque page part des entrées de la chaîne
  de référence, que l'on peut modifier, puis résout seulement ce module. Option « Entrées » : M2 peut
  partir du résultat de la page M1, M4 de celui de la page M2, M3 de celui de la page M2 ou M4, pour
  enchaîner les modules pas à pas (la demande choisie sur M1 suit jusqu'à M3).
  - **M1** : demande, budget, surréservation, sites en panne.
  - **M2** : sites ouverts et charge de chaque site (tableau modifiable), coût de la fibre,
    capacité d'un lien.
  - **M4** : réseau à sécuriser (liens), niveau de protection (dont une part personnalisée),
    coût de la fibre, capacité d'un lien, M3 relancé ou non après chaque coupure.
  - **M3** : un seul choix « Réseau fibre » (chaîne de référence avec ou sans les liens de secours
    de M4, résultat de la page M2 ou de la page M4, ou liens choisis), coupure d'un lien, demande,
    services et périodes modifiables.
  - **M5** : consommation au repos et par Gbps, capacité, puissance et rendement des batteries
    (valeurs par défaut : section `energy` de `params.json`). M5 peut partir de la chaîne de
    référence ou du résultat de la page M1 (avec la demande choisie sur M1).
  - **M6** : durée de la journée et durée d'une visite. M6 peut partir de la chaîne de référence
    ou du résultat de la page M1 (dans ce cas, il n'y a pas de sites saturés, donc pas de
    priorité 2).
  - **M7** : croissance de la demande et budget par an. M7 peut partir de la chaîne de
    référence ou du résultat de la page M1 ; le retour vers M3 demande le réseau fibre de la
    chaîne de référence.
Les données sont vérifiées à chaque import et avant chaque calcul ou sauvegarde (`check()` dans
`core/data.py`) : colonnes, identifiants uniques, extrémités des liens existantes, valeurs positives,
bornes (dont latitude et longitude), au moins un lien fibre par site. Les erreurs sont listées en
français avec la table et les identifiants concernés.

- **Ajouter un site** : les liens fibre ne sont pas créés automatiquement. Il faut ajouter dans
  `fibre_links` au moins un lien depuis ce site (vers un autre site ou `CORE`), sinon les données
  sont refusées ; avec un seul lien, M4 ne peut pas le sécuriser contre la coupure de ce lien
  (choisir alors la protection *Aucune*), il en faut deux.
- **Ajouter un service** (ex. `iot`) : une ligne dans `services` et une colonne `dem_iot`
  (demande en Mbps) dans `zones`, sinon les données sont refusées. M1 (charge des sites),
  M3, M4 et M5 tiennent compte de tous les services de la table. Une nouvelle colonne ne peut
  pas être créée dans les tableaux de l'interface : passer par un import.

## Données (`data/`)

- `zones.csv` : zones de demande (population, zone critique, demande voix/vidéo/internet en Mbps,
  une colonne `dem_<service>` par service)
- `sites.csv` : sites candidats (coût, capacité radio, rayon de couverture)
- `fibre_links.csv` : liens fibre possibles (extrémités, longueur)
- `services.csv` : revenu par Gbps et qualité de service minimale
- `periods.csv` : 6 périodes de 4 h, leur facteur de charge et le prix de l'électricité (M5)
- `params.json` : budget, surréservation, coût de la fibre, capacité d'un lien, position du coeur,
  section `energy` pour M5 (consommation au repos et par Gbps, capacité, puissance et
  rendement des batteries), section `maintenance` pour M6 (vitesse, détour, durée d'une visite,
  durée de la journée) et section `expansion` pour M7 (années, croissance, coûts, budget
  annuel, pénalité du trafic perdu)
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
core/m5_energie.py      M5 (PL) : énergie et batteries par période
core/m6_maintenance.py  M6 (PLNE) : tournée de maintenance, sous-tours exclus par MTZ
core/m7_extension.py    M7 (PLM) : extension de capacité sur plusieurs années
core/pipeline.py        enchaînement M1 -> M2 -> M4 -> M3 (puis M5, M6, M7), scénarios, indicateurs
core/charts.py          carte Folium et graphiques Plotly
core/theme.py           couleurs et format des nombres (repris dans .streamlit/config.toml)
assets/                 logo
docs/                   M4_securisation.md (modèle et résultats de M4),
                        NetPlan_5G_Tunis_dossier.pdf (dossier de présentation)
tests/                  tests pytest (modèles, données, modules testés seuls)
check_m1_m2.py          contrôle de M1 et M2 sans interface
check_m4.py             contrôle de M4 sans interface
run_cli.py              tous les scénarios sans interface (+ coupures et courbe de M4)
```

### Ajouter un module

1. `core/m8_xxx.py` : le modèle (fonction `solve_m8`).
2. `ui/modules/m8.py` : sa description (`SPEC`), l'affichage de ses résultats et sa page
   (partir de `ui/modules/m2.py`).
3. L'ajouter à `MODULES` dans `ui/modules/__init__.py`, à sa place dans la chaîne.
4. `core/pipeline.py` : l'appeler dans `run()` (et ses indicateurs dans `kpis()` si besoin).
   Un module complémentaire est appelé à la fin de `run()` et ne remplit jamais `res["error"]`.
5. `core/theme.py` : sa couleur dans `MODULE_COLORS` et `MODULE_TINTS`.

L'accueil, les onglets de la page Optimisation, la page du module et les messages d'erreur
suivent automatiquement.

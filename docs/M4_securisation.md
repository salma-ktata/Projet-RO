# M4 — Sécurisation du réseau fibre contre les coupures (PLM)

Code : `core/m4_resilience.py` · contrôle : `python check_m4.py` · tests : `tests/test_m4.py`

## 1. Problème

M2 construit le réseau fibre **au moindre coût**. Sur les données de référence, le résultat
est un **arbre** : 13 liens pour 14 nœuds (10 sites ouverts, 3 sites de transit S10, S17,
S19 et le cœur). Dans un arbre, chaque lien est un point unique de défaillance : **les 13
coupures possibles isolent toutes au moins un site**, et M3 devient infaisable après chacune
d'elles (un site isolé ne peut plus recevoir la part minimale de chaque service).

| Lien coupé | Sites isolés | Zone critique sans service | Trafic encore acheminable |
|---|---|---|---|
| L07 (CORE–S19) | S12, S14 | – | 79,8 % |
| L04 (CORE–S07) | S07, S08, S09 | – | 82,1 % |
| L01 (CORE–S01) | S01 | **Z27, hôpital Charles Nicolle** | 83,7 % |
| L03 (CORE–S03) | S03 | **Z05, El Manar** | 84,8 % |
| L05 (CORE–S16) | S16 | **Z26, Charguia / aéroport** | 86,8 % |

**Question de M4 :** quels liens fibre de secours ajouter, au moindre coût, pour qu'après la
coupure de **n'importe quel** lien le réseau achemine encore le trafic garanti de chaque site ?

## 2. Modèle mathématique

### Ensembles

- $N$ : nœuds = cœur de réseau (CORE) et sites candidats (un site non ouvert peut servir de
  point de passage, comme dans M2).
- $E$ : liens fibre candidats ; chaque lien $e$ a une orientation arbitraire $u_e \to v_e$.
- $E^0 \subseteq E$ : liens construits par M2 (entrée) ; $E^+ = E \setminus E^0$ : liens de
  secours possibles.
- $J \subseteq N$ : sites ouverts par M1.
- $\Omega \subseteq E^0$ : scénarios de coupure (un lien de M2 coupé à la fois) après lesquels
  le réseau de M2 ne garantit plus le trafic (voir § 3a).
- $\delta^+(n)$, $\delta^-(n)$ : liens qui arrivent en $n$ ($v_e = n$), qui partent de $n$
  ($u_e = n$) ; $\delta(n) = \delta^+(n) \cup \delta^-(n)$.

### Paramètres

- $c_e = \ell_e \times$ coût de la fibre (kDT/km) $\times$ multiplicateur du scénario : coût du
  lien (kDT), comme dans M2.
- $U$ : capacité d'un lien (10 Gbps).
- $d_{is}$ : demande de pointe de la zone $i$ pour le service $s$ (Gbps, $\times$ multiplicateur
  de demande) ; $a(i)$ : site qui dessert la zone $i$ (sortie de M1).
- $\kappa_i \in \lbrace 0, 1 \rbrace$ : zone critique (M1).
- $\rho_s \in [0, 1]$ : part garantie du service $s$. Par défaut $\rho_s$ = `min_ratio` de M3
  (voix 0,95, vidéo 0,5, internet 0,5) ; pour l'étude de sensibilité, $\rho_s = \rho$ pour tous.
- Trafic garanti du site $j$ après une coupure :

```math
R_j = \sum_{i \,:\, a(i) = j} \; \sum_{s} r_{is}\, d_{is}, \qquad
r_{is} = \begin{cases} 1 & \text{si } \kappa_i = 1 \text{ (zone critique)} \\
\rho_s & \text{sinon} \end{cases}
```

En référence : $\sum_j R_j = 23{,}7$ Gbps pour une demande de pointe de 39,5 Gbps (60 %).

### Variables

- $z_e \in \lbrace 0, 1 \rbrace$, $e \in E^+$ : 1 si le lien de secours $e$ est construit.
- $f^{\omega}_e \in [-U, U]$, $\omega \in \Omega$, $e \in E \setminus \lbrace \omega \rbrace$ :
  trafic (Gbps) sur le lien $e$ quand le lien $\omega$ est coupé ; positif dans le sens
  $u_e \to v_e$.

### Fonction objectif

```math
\min \; \sum_{e \in E^+} c_e \, z_e
```

### Contraintes

(1) Conservation du flot dans chaque scénario : le cœur fournit le trafic garanti de chaque site
($R_n = 0$ pour un nœud de transit).

```math
\sum_{e \in \delta^+(n) \setminus \lbrace\omega\rbrace} f^{\omega}_e \; - \sum_{e \in \delta^-(n) \setminus \lbrace\omega\rbrace} f^{\omega}_e = R_n
\qquad \forall\, \omega \in \Omega,\; n \in N \setminus \lbrace \text{CORE} \rbrace
```

(2) Capacité des liens de M2 encore en service (bornes des variables) :
$\;-U \le f^{\omega}_e \le U \quad \forall\, \omega \in \Omega,\; e \in E^0 \setminus \lbrace\omega\rbrace$

(3) Un lien de secours ne transporte du trafic que s'il est construit :
$\;-U z_e \le f^{\omega}_e \le U z_e \quad \forall\, \omega \in \Omega,\; e \in E^+$

(4) Le lien coupé ne transporte rien : la variable $f^{\omega}_{\omega}$ n'existe pas.

(5) Inégalité valide : un site à protéger a au moins deux liens, sinon la coupure de son seul
lien l'isole.

```math
|\delta(j) \cap E^0| + \sum_{e \in \delta(j) \cap E^+} z_e \;\ge\; 2 \qquad \forall\, j \in J,\; R_j > 0
```

Type : **PLM** (variables $z$ binaires, flots $f$ continus). Taille en référence : 828
variables (48 binaires) et 1 515 contraintes ; résolu en 0,03 s.

## 3. Justifications

**a. Pourquoi ne modéliser que les coupures des liens de M2.** Si un lien de secours est coupé,
le réseau de M2 reste intact et achemine déjà 100 % de la demande ($D_j \ge R_j$, M2 l'a
prouvé). Garantir les coupures de $E^0$ suffit donc pour **toutes** les coupures du réseau
final. Les coupures de $E^0$ que le réseau de M2 supporte déjà (réseau M2 non arborescent,
par exemple dans le scénario Budget −20 %) sont retirées par un PL préalable.

**b. Flot signé.** Un flot qui part d'une seule source peut toujours être réécrit sans emprunter
un lien dans les deux sens (on retire la partie commune). $|f_e| \le U$ équivaut donc à
$f_{uv} + f_{vu} \le U$ utilisé dans M2 et M3, avec deux fois moins de variables. C'est ce qui
fait tenir M4 dans la licence limitée de Gurobi (2 000 variables et contraintes).

**c. Inégalité valide (5).** Elle est nécessaire à toute solution, donc elle ne change pas
l'optimum, mais elle renforce la relaxation linéaire : la borne passe de 653 à 2 161 kDT pour
un optimum de 2 537 kDT (écart de 74 % à 15 %).

**d. Une garantie plutôt qu'une pénalité probabiliste.** On garantit le trafic pour **chaque**
coupure (optimisation robuste : au plus un lien coupé). Une fonction objectif du type
« coût + $\lambda \sum_\omega P_\omega \times$ trafic perdu » demanderait des probabilités de panne
$P_\omega$ et un prix du trafic perdu $\lambda$ que les données ne fournissent pas, et mélangerait
des kDT et des Gbps. Ici l'objectif reste en kDT et le niveau de protection a un sens
opérationnel (zones critiques, qualité de service de M3).

**e. Pourquoi M3 reste faisable après toute coupure (règle par défaut).** À la période $t$, M3
doit livrer au site $j$ au moins $\sum_s \rho_s \,\phi_t\, d_{js} \le R_j$ (facteur de charge
$\phi_t \le 1$). Le flot de M4 livre $R_j$ à tous les sites en même temps, donc ces quantités
plus petites aussi. La contrainte radio de M3 ne dépend pas de la fibre : elle est satisfaite
comme dans le cas nominal.

## 4. Calculs complémentaires

- **Trafic acheminable après chaque coupure (PL).** Pour chaque coupure $\omega$ et chaque réseau
  (M2 seul, puis M2 + secours) : $\max \sum_j s_j$ sous la conservation du flot, $|f_e| \le U$ sur
  les liens en service et $0 \le s_j \le D_j$. Résultat en % de la demande de pointe.
- **Vérification indépendante (Edmonds-Karp, chapitre graphes).** Pour chaque coupure, un puits
  fictif est relié à chaque site $j$ par un arc de capacité $R_j$ ; la garantie est respectée si
  le flot maximal du cœur vers ce puits vaut $\sum_j R_j$. Calcul sans Gurobi.
- **M3 relancé après chaque coupure** sur le réseau final privé du lien coupé.

## 5. Place dans la chaîne

M1 → M2 → **M4** → M3. M4 reçoit de M1 les sites ouverts, leur charge et les zones critiques, de
M2 les liens construits, et de la table des services les parts minimales de M3. M3 partage
ensuite la bande passante sur le réseau sécurisé, puis il est relancé après chaque coupure.
Le revenu nominal ne change pas (36 420 DT/jour) : la fibre ne limite pas le débit en référence.

## 6. Résultats (scénario de référence)

| Protection | Liens de secours | Coût (kDT) | Pire coupure (trafic) | Coupures où M3 reste faisable |
|---|---|---|---|---|
| Aucune (M2 seul) | – | 0 | 79,8 % | 0 / 13 |
| Zones critiques seules | L11, L22 | 410 | 79,8 % | 4 / 13 |
| **QoS minimale de M3 (défaut)** | L09, L22, L38, L42, L47 | **2 537** | 87,2 % | **13 / 13** |
| Trafic total | 6 liens | 2 900 | 100 % | 13 / 13 |

- Avec la règle par défaut : 42,3 km de fibre en plus (+57 % du coût de la fibre de M2, +30 %
  de l'investissement total, qui passe de 8 465 à 11 002 kDT). Revenu de M3 après la pire coupure :
  33 883 DT/jour (−7 %).
- Les trois zones critiques se protègent avec deux liens courts (6,8 km, 410 kDT, +9 % du coût de
  la fibre) : L22 (S03–S16) relie les deux sites critiques l'un à l'autre, L11 (S01–S17) donne
  un second chemin à l'hôpital.
- **Courbe coût / niveau de protection** (part du trafic non critique garantie, zones critiques
  à 100 %) : 0 % → 410 kDT ; 5 à 65 % → 2 537 kDT ; 70 à 95 % → 2 645 kDT ; 100 % → 2 900 kDT.
  Dès qu'on garantit un peu de trafic ordinaire, chaque site doit avoir deux chemins vers le
  cœur : la protection est d'abord une question de **topologie** (+2 127 kDT), la capacité ne
  coûte ensuite que +363 kDT pour passer de 5 % à 100 %.
- Le scénario Fibre +50 % multiplie tous les coûts par 1,5 : la topologie optimale de M2 et celle
  de M4 ne changent pas, seul le coût change (3 805 kDT de secours).

Sur les 132 combinaisons demande × budget de l'interface, la règle par défaut est toujours
résolue (au plus 1 945 variables ou contraintes, 0,34 s). La protection totale l'est dans 124 cas :
2 dépassent la licence limitée et 6 sont infaisables (capacité des liens insuffisante autour du
cœur quand la demande et le nombre de sites sont très élevés) ; un message l'explique.

## 7. Limites et perspectives

- Une seule coupure à la fois : ni double coupure, ni panne d'un nœud de transit (S10, S17,
  S19). On peut ajouter ces scénarios, au prix d'un modèle plus gros.
- Décisions séquentielles : M2 puis M4. Concevoir directement un réseau qui résiste aux
  coupures (M2 et M4 ensemble) pourrait coûter moins que 4 470 + 2 537 kDT.
- Capacité fixe de 10 Gbps par lien : pas de choix entre plusieurs capacités.
- Taille : un flot par scénario, soit $|\Omega| \times |E|$ variables. Pour de plus grands réseaux,
  une décomposition de Benders (coupes de capacité générées à partir des coupes minimales)
  garderait un problème maître de quelques dizaines de variables.

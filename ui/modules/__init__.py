"""Modules de la chaine, dans l'ordre d'execution (M1 -> M2 -> M4 -> M3).

Ajouter un module M5 :
  1. core/m5_xxx.py : le modele (fonction solve_m5) ;
  2. ui/modules/m5.py : SPEC (description), show_result, page, hint (copier m2.py comme modele) ;
  3. l'ajouter dans MODULES ci-dessous, a sa place dans la chaine ;
  4. core/pipeline.py : l'appeler dans run() (et ses indicateurs dans kpis() si besoin) ;
  5. core/theme.py : sa couleur dans MODULE_COLORS et MODULE_TINTS.
L'accueil (schema, tableau), les onglets de la page Optimisation, la page du module dans la
barre laterale et les messages d'erreur se mettent a jour tout seuls.
"""
from . import m1, m2, m3, m4
from . import m5
from . import m6
from . import m7

MODULES = [m1.SPEC, m2.SPEC, m4.SPEC, m3.SPEC,
           m5.SPEC,
           m6.SPEC,
           m7.SPEC,
           ]
BY_KEY = {spec.key: spec for spec in MODULES}

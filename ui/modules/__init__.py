
"""Modules de la chaine, dans l'ordre d'execution (M1 -> M2 -> M4 -> M3 -> M5 -> M6).

Ajouter un module :
  1. Creer son modele dans core ;
  2. Creer son interface dans ui/modules ;
  3. L'ajouter dans MODULES ci-dessous.

L'accueil, les onglets et la barre laterale se mettent a jour automatiquement.
"""

from . import m1, m2, m3, m4, m5, m6

MODULES = [
    m1.SPEC,
    m2.SPEC,
    m4.SPEC,
    m3.SPEC,
    m5.SPEC,
    m6.SPEC,
]

BY_KEY = {spec.key: spec for spec in MODULES}


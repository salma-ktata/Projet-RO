"""Description d'un module de la chaine, utilisee par toute l'interface.

Accueil (schema et tableau), onglets de la page Optimisation, pages « Modules » de la
barre laterale et messages d'erreur sont construits a partir de ces descriptions.
"""
from dataclasses import dataclass
from typing import Callable

import streamlit as st

from core import theme as th


@dataclass(frozen=True)
class ModuleSpec:
    key: str                  # cle des resultats dans run() : "m1", "m2", ...
    title: str                # titre court : "Sites 5G"
    tab: str                  # nom de l'onglet de la page Optimisation : "M1 · Sites"
    model: str                # type de modele : "PLNE"
    question: str             # question a laquelle le module repond
    output: str               # ce qu'il produit (tableau de l'accueil)
    inputs: tuple             # ((module ou "D" pour les donnees, libelle de la fleche), ...)
    show_result: Callable     # show_result(view) : affiche les resultats
    page: Callable            # page du module teste seul
    hint: Callable            # hint(res, scenario, data) : quoi changer si pas de solution
    url: str                  # adresse de la page du module

    @property
    def code(self):
        return self.key.upper()

    @property
    def color(self):
        return th.MODULE_COLORS[self.key]

    @property
    def tint(self):
        return th.MODULE_TINTS[self.key]


def module_header(spec):
    """En-tete d'une page « Modules » : titre, question, type de modele."""
    st.title(f"{spec.code} · {spec.title}")
    st.html(f'<div class="np-sub"><span class="np-badge" style="background:{spec.color}">'
            f'{spec.model}</span>&nbsp; {spec.question}</div>')


def from_upstream(spec, text):
    """Encadre : ce que le module recoit des modules precedents (valeurs par defaut)."""
    st.html(f'<div class="np-from">{text}</div>')

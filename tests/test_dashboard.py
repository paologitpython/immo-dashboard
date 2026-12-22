"""Tests du dashboard : chaque page doit s'afficher sans erreur.

Streamlit fournit un simulateur (AppTest) qui exécute l'application sans
navigateur : on vérifie qu'aucune page ne lève d'exception, pour plusieurs
combinaisons de filtres.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RACINE = Path(__file__).resolve().parents[1]
APPLICATION = str(RACINE / "app" / "main.py")

PAGES = [
    "vues/vue_ensemble.py",
    "vues/carte.py",
    "vues/classements.py",
    "vues/evolution.py",
    "vues/statistiques.py",
    "vues/methode.py",
]

# (territoire, type de bien, période)
SELECTIONS = [
    ("IDF", "Tous", "Toute la période"),
    ("75", "Appartement", "2024"),
    ("77", "Maison", "2021"),
]


def lancer(page: str, selection: tuple[str, str, str] | None = None) -> AppTest:
    application = AppTest.from_file(APPLICATION, default_timeout=60)
    if selection is not None:
        territoire, type_bien, periode = selection
        application.session_state["filtre_territoire"] = territoire
        application.session_state["filtre_type"] = type_bien
        application.session_state["filtre_periode"] = periode
    application.run()
    application.switch_page(page)
    application.run()
    return application


@pytest.mark.parametrize("page", PAGES)
def test_page_sans_erreur(page: str) -> None:
    application = lancer(page)
    assert not application.exception, [str(e.value) for e in application.exception]
    assert len(application.title) == 1


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("selection", SELECTIONS[1:])
def test_page_avec_filtres(page: str, selection: tuple[str, str, str]) -> None:
    application = lancer(page, selection)
    assert not application.exception, [str(e.value) for e in application.exception]


def test_vue_ensemble_affiche_les_chiffres_cles() -> None:
    application = lancer("vues/vue_ensemble.py")
    libelles = [indicateur.label for indicateur in application.metric]
    assert "Prix médian au m²" in libelles
    assert "Ventes analysées" in libelles


def figures(application: AppTest) -> list[dict]:
    return [json.loads(graphique.proto.spec) for graphique in application.get("plotly_chart")]


def test_une_baisse_n_est_jamais_classee_parmi_les_hausses() -> None:
    # Tous les arrondissements parisiens reculent entre 2021 et 2025.
    application = lancer("vues/classements.py", ("75", "Appartement", "Toute la période"))
    assert "Aucune zone en hausse entre 2021 et 2025." in [i.value for i in application.info]
    # Deux graphiques de niveau de prix, et un seul de variation.
    *_, baisses = figures(application)
    assert len(figures(application)) == 3
    assert all(texte.startswith("-") for texte in baisses["data"][0]["text"])


def test_filtres_communs_presents() -> None:
    application = lancer("vues/carte.py")
    libelles = [filtre.label for filtre in application.sidebar.selectbox]
    assert libelles == ["Territoire", "Période"]
    assert application.sidebar.radio[0].label == "Type de bien"

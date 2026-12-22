"""Tests des calculs faits par le dashboard à partir des tables du pipeline."""

from __future__ import annotations

import sys

import pandas as pd
import pytest

from pipeline import config
from tests.test_scripts import RACINE

sys.path.insert(0, str(RACINE / "app"))

import donnees  # noqa: E402

TOTAL = config.LIBELLE_TOUTE_PERIODE


@pytest.fixture
def prix_territoire(monkeypatch: pytest.MonkeyPatch) -> None:
    """Paris et la Seine-et-Marne perdent 10 %, mais Paris pèse plus en 2025."""
    lignes = [
        ("75", "Appartement", "2021", 100, 10_000.0),
        ("75", "Appartement", "2025", 300, 9_000.0),
        ("75", "Appartement", TOTAL, 400, 9_250.0),
        ("77", "Appartement", "2021", 300, 3_000.0),
        ("77", "Appartement", "2025", 100, 2_700.0),
        ("77", "Appartement", TOTAL, 400, 2_950.0),
        ("IDF", "Appartement", "2021", 400, 3_000.0),
        ("IDF", "Appartement", "2025", 400, 9_000.0),
        ("IDF", "Appartement", TOTAL, 800, 5_000.0),
    ]
    colonnes = ["code_territoire", "type_bien", "periode", "nb_ventes", "prix_m2_median"]
    table = pd.DataFrame(lignes, columns=colonnes)
    monkeypatch.setattr(donnees, "table", lambda nom: table)


@pytest.mark.parametrize("territoire", ["IDF", "75"])
@pytest.mark.parametrize("type_bien", ["Tous", "Appartement"])
def test_la_repartition_des_ventes_ne_change_pas_la_variation(
    prix_territoire, territoire: str, type_bien: str
) -> None:
    variation = donnees.variation_a_composition_constante(territoire, type_bien, "2021", "2025")
    assert variation == pytest.approx(-0.10)


def test_un_trimestre_absent_laisse_un_trou_dans_la_courbe() -> None:
    evolution = pd.DataFrame(
        {
            "code_zone": ["77001", "77001"],
            "trimestre": ["2024-T1", "2024-T3"],
            "prix_m2_median": [3_000.0, 3_200.0],
        }
    )
    trimestres = ["2024-T1", "2024-T2", "2024-T3"]
    completee = donnees.completer_trimestres(evolution, trimestres)
    assert completee["trimestre"].tolist() == trimestres
    assert completee["prix_m2_median"].isna().tolist() == [False, True, False]


def test_pas_de_variation_sans_annee_de_reference(prix_territoire) -> None:
    assert donnees.variation_a_composition_constante("IDF", "Tous", "2020", "2021") is None
    assert donnees.variation_a_composition_constante("IDF", "Maison", "2021", "2025") is None

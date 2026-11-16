"""Tests de l'instantané de secours versionné dans data/secours.

C'est lui qui s'affiche quand le pipeline n'a pas tourné (premier lancement
sans réseau, démonstration en ligne) : il doit toujours être livrable.
"""

from __future__ import annotations

import json

import pandas as pd

from pipeline import config, contrat


def test_l_instantane_respecte_le_contrat() -> None:
    assert contrat.verifier_dossier(config.DOSSIER_SECOURS) == []


def test_l_instantane_couvre_toute_l_ile_de_france() -> None:
    territoires = pd.read_parquet(config.DOSSIER_SECOURS / "territoires.parquet")
    attendus = {config.CODE_REGION, *config.NOMS_DEPARTEMENTS}
    assert set(territoires["code_territoire"]) == attendus


def test_chaque_contour_correspond_a_une_zone_connue() -> None:
    zones = pd.read_parquet(config.DOSSIER_SECOURS / "zones.parquet")
    contours = json.loads(
        (config.DOSSIER_SECOURS / contrat.FICHIER_CONTOURS).read_text(encoding="utf-8")
    )
    codes_contours = {entite["id"] for entite in contours["features"]}
    assert codes_contours == set(zones.loc[zones["a_un_contour"], "code_zone"])


def test_les_prix_sont_plausibles() -> None:
    prix = pd.read_parquet(config.DOSSIER_SECOURS / "prix_territoire.parquet")
    assert prix["prix_m2_median"].between(config.PRIX_M2_MIN, config.PRIX_M2_MAX).all()
    assert (prix["prix_m2_q1"] <= prix["prix_m2_median"]).all()
    assert (prix["prix_m2_median"] <= prix["prix_m2_q3"]).all()
    assert (prix["nb_ventes"] > 0).all()


def test_l_instantane_reste_leger() -> None:
    # Il voyage avec le code et dans l'image Docker : 5 Mo au plus.
    poids = sum(fichier.stat().st_size for fichier in config.DOSSIER_SECOURS.iterdir())
    assert poids < 5_000_000

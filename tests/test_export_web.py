"""L'export de l'interface 3D reprend les chiffres du pipeline sans les changer."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from pipeline import config, contrat, export_web


@pytest.fixture(scope="module")
def export() -> dict:
    # L'aller-retour JSON garantit que le navigateur lira exactement ces valeurs.
    return json.loads(json.dumps(export_web.construire(config.DOSSIER_SECOURS), allow_nan=False))


def test_les_prix_des_zones_sont_ceux_du_pipeline(export: dict) -> None:
    prix = pd.read_parquet(config.DOSSIER_SECOURS / "prix_zone.parquet")
    rang = {code: i for i, code in enumerate(export["zones"]["code"])}
    for ligne in prix.sample(300, random_state=1).itertuples():
        exporte = export["prixZone"][ligne.type_bien][ligne.periode]
        assert exporte["m2"][rang[ligne.code_zone]] == ligne.prix_m2_median
        assert exporte["n"][rang[ligne.code_zone]] == ligne.nb_ventes


def test_toutes_les_listes_sont_alignees_sur_les_zones(export: dict) -> None:
    nombre = len(export["zones"]["code"])
    assert all(len(colonne) == nombre for colonne in export["zones"].values())
    for periodes in export["prixZone"].values():
        assert set(periodes) == set(export["prixTerritoire"]["Tous"])
        assert all(len(v) == nombre for indic in periodes.values() for v in indic.values())


def test_un_trimestre_fragile_n_est_pas_exporte(export: dict) -> None:
    ventes = [n for serie in export["evolutionZone"]["Tous"]["n"] for n in serie if n is not None]
    assert min(ventes) >= export_web.VENTES_MIN_PAR_TRIMESTRE


def test_chaque_zone_a_contour_est_dessinee(export: dict) -> None:
    zones = pd.read_parquet(config.DOSSIER_SECOURS / "zones.parquet")
    dessinees = sum(contour is not None for contour in export["zones"]["contour"])
    assert dessinees == int(zones["a_un_contour"].sum())


def test_l_echantillon_designe_des_zones_existantes(export: dict) -> None:
    ventes = export["ventes"]
    assert len({len(colonne) for colonne in ventes.values()}) == 1
    assert 0 <= min(ventes["zone"]) <= max(ventes["zone"]) < len(export["zones"]["code"])
    assert contrat.verifier_dossier(config.DOSSIER_SECOURS) == []

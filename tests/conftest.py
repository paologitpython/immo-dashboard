"""Éléments partagés par les tests : un mini jeu de données DVF fabriqué."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pandas as pd
import pytest

from pipeline import config

RACINE = Path(__file__).resolve().parents[1]


def ligne_dvf(**valeurs) -> dict:
    """Une ligne DVF valide (un appartement vendu à Vincennes), modifiable."""
    ligne = {
        "id_mutation": "2025-1",
        "date_mutation": "2025-03-14",
        "nature_mutation": "Vente",
        "valeur_fonciere": 400_000.0,
        "adresse_numero": "12",
        "adresse_nom_voie": "RUE DE PARIS",
        "code_postal": "94300",
        "code_commune": "94080",
        "nom_commune": "Vincennes",
        "code_departement": "94",
        "lot1_numero": "7",
        "code_type_local": 2,
        "surface_reelle_bati": 50.0,
        "nombre_pieces_principales": 2,
        "longitude": 2.4392,
        "latitude": 48.8474,
    }
    ligne.update(valeurs)
    return ligne


@pytest.fixture
def table_dvf() -> pd.DataFrame:
    """Sept mutations couvrant chaque règle de nettoyage."""
    lignes = [
        # 1. Appartement simple : gardé.
        ligne_dvf(id_mutation="2025-1"),
        # 2. Maison sur deux parcelles : deux lignes identiques, une seule vente.
        ligne_dvf(
            id_mutation="2025-2",
            code_type_local=1,
            lot1_numero=None,
            surface_reelle_bati=100.0,
            valeur_fonciere=500_000.0,
            nombre_pieces_principales=5,
        ),
        ligne_dvf(
            id_mutation="2025-2",
            code_type_local=1,
            lot1_numero=None,
            surface_reelle_bati=100.0,
            valeur_fonciere=500_000.0,
            nombre_pieces_principales=5,
        ),
        # 3. Deux appartements dans la même vente : écartée (prix global).
        ligne_dvf(id_mutation="2025-3", lot1_numero="1"),
        ligne_dvf(id_mutation="2025-3", lot1_numero="2", surface_reelle_bati=30.0),
        # 4. Appartement vendu avec un local commercial : écartée.
        ligne_dvf(id_mutation="2025-4"),
        ligne_dvf(id_mutation="2025-4", code_type_local=4, lot1_numero="9"),
        # 5. Échange, et non vente : écarté.
        ligne_dvf(id_mutation="2025-5", nature_mutation="Echange"),
        # 6. Prix au m² aberrant (40 000 €/m²) : écarté.
        ligne_dvf(id_mutation="2025-6", valeur_fonciere=2_000_000.0),
        # 7. Prix manquant : écarté.
        ligne_dvf(id_mutation="2025-7", valeur_fonciere=None),
        # 8. Appartement vendu avec une dépendance (cave) : gardé.
        ligne_dvf(
            id_mutation="2025-8",
            date_mutation="2024-11-02",
            code_commune="75111",
            nom_commune="Paris 11e Arrondissement",
            code_departement="75",
            code_postal="75011",
            valeur_fonciere=600_000.0,
        ),
        ligne_dvf(
            id_mutation="2025-8",
            date_mutation="2024-11-02",
            code_type_local=3,
            surface_reelle_bati=None,
            lot1_numero="30",
            code_commune="75111",
            nom_commune="Paris 11e Arrondissement",
            code_departement="75",
            code_postal="75011",
            valeur_fonciere=600_000.0,
        ),
    ]
    return pd.DataFrame(lignes)


def carre(longitude: float, latitude: float, cote: float = 0.02) -> dict:
    """Un contour carré au format GeoJSON."""
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [longitude, latitude],
                [longitude + cote, latitude],
                [longitude + cote, latitude + cote],
                [longitude, latitude + cote],
                [longitude, latitude],
            ]
        ],
    }


def contours(zones: list[tuple[str, str, float, float]]) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"code": code, "nom": nom, "population": 50_000},
                "geometry": carre(longitude, latitude),
            }
            for code, nom, longitude, latitude in zones
        ],
    }


@pytest.fixture
def dossier_donnees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table_dvf) -> Path:
    """Un dossier de données temporaire, déjà rempli comme après l'extraction."""
    brut = tmp_path / "raw"
    (brut / "dvf").mkdir(parents=True)
    (brut / "contours").mkdir(parents=True)

    with gzip.open(brut / "dvf" / "dvf_2025_94.csv.gz", "wt", encoding="utf-8") as fichier:
        table_dvf.to_csv(fichier, index=False)
    (brut / "contours" / "contours_94.geojson").write_text(
        json.dumps(contours([("94080", "Vincennes", 2.43, 48.84)])), encoding="utf-8"
    )
    (brut / "contours" / "contours_75.geojson").write_text(
        json.dumps(contours([("75111", "Paris 11e Arrondissement", 2.37, 48.85)])),
        encoding="utf-8",
    )

    # Le pipeline lit ses chemins dans config : on les redirige vers tmp_path.
    monkeypatch.setattr(config, "DOSSIER_DONNEES", tmp_path)
    monkeypatch.setattr(config, "DOSSIER_BRUT", brut)
    monkeypatch.setattr(config, "DOSSIER_NETTOYE", tmp_path / "clean")
    monkeypatch.setattr(config, "DOSSIER_FINAL", tmp_path / "final")
    monkeypatch.setattr(config, "FICHIER_VENTES", tmp_path / "clean" / "ventes.parquet")
    monkeypatch.setattr(config, "FICHIER_QUALITE", tmp_path / "clean" / "qualite_nettoyage.json")
    return tmp_path

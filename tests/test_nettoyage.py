"""Tests de l'étape de nettoyage : chaque règle garde et écarte ce qu'il faut."""

from __future__ import annotations

import json

import pandas as pd

from pipeline import config, nettoyage


def test_seules_les_ventes_d_un_seul_logement_sont_gardees(table_dvf) -> None:
    ventes, _ = nettoyage.nettoyer_table(table_dvf)
    assert sorted(ventes["id_mutation"]) == ["2025-1", "2025-2", "2025-8"]


def test_une_maison_sur_plusieurs_parcelles_compte_une_fois(table_dvf) -> None:
    ventes, _ = nettoyage.nettoyer_table(table_dvf)
    maison = ventes[ventes["id_mutation"] == "2025-2"]
    assert len(maison) == 1
    assert maison["type_bien"].iloc[0] == "Maison"


def test_prix_au_m2_et_colonnes_de_temps(table_dvf) -> None:
    ventes, _ = nettoyage.nettoyer_table(table_dvf)
    vente = ventes[ventes["id_mutation"] == "2025-1"].iloc[0]
    assert vente["prix_m2"] == 8_000.0  # 400 000 € / 50 m²
    assert vente["annee"] == 2025
    assert vente["trimestre"] == "2025-T1"
    assert vente["mois"] == "2025-03"
    assert vente["code_zone"] == "94080"


def test_le_bilan_decroit_a_chaque_regle(table_dvf) -> None:
    _, bilan = nettoyage.nettoyer_table(table_dvf)
    etapes = [
        "lignes_brutes",
        "apres_nature_vente",
        "locaux_distincts",
        "apres_vente_un_seul_logement",
        "apres_valeurs_renseignees",
        "apres_bornes_surface_prix",
        "apres_bornes_prix_m2",
    ]
    valeurs = [bilan[etape] for etape in etapes]
    assert valeurs == sorted(valeurs, reverse=True)
    assert bilan["lignes_brutes"] == len(table_dvf)
    assert bilan["apres_bornes_prix_m2"] == 3


def test_les_bornes_viennent_de_la_configuration(table_dvf, monkeypatch) -> None:
    # En relevant le plafond, la vente à 40 000 €/m² redevient acceptable.
    monkeypatch.setattr(config, "PRIX_M2_MAX", 50_000.0)
    ventes, _ = nettoyage.nettoyer_table(table_dvf)
    assert "2025-6" in set(ventes["id_mutation"])


def test_execution_complete_ecrit_parquet_et_bilan(dossier_donnees) -> None:
    assert nettoyage.main() == 0
    ventes = pd.read_parquet(config.FICHIER_VENTES)
    assert list(ventes.columns) == nettoyage.COLONNES_SORTIE
    assert len(ventes) == 3
    qualite = json.loads(config.FICHIER_QUALITE.read_text(encoding="utf-8"))
    assert qualite["bilan_global"]["ventes_finales"] == 3
    # Aucun fichier temporaire ne doit rester après une écriture réussie.
    assert not list(config.DOSSIER_NETTOYE.glob("*.partiel"))


def test_seuls_les_fichiers_du_manifeste_sont_lus(dossier_donnees) -> None:
    # Un fichier d'un périmètre précédent est resté dans le dossier.
    dvf = config.DOSSIER_BRUT / "dvf"
    (dvf / "dvf_2021_94.csv.gz").write_bytes((dvf / "dvf_2025_94.csv.gz").read_bytes())
    assert len(nettoyage.fichiers_a_nettoyer()) == 2
    (config.DOSSIER_BRUT / "manifeste.csv").write_text(
        "fichier,type\ndvf/dvf_2025_94.csv.gz,dvf\n", encoding="utf-8"
    )
    assert [f.name for f in nettoyage.fichiers_a_nettoyer()] == ["dvf_2025_94.csv.gz"]


def test_sans_fichier_brut_le_code_retour_est_1(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "DOSSIER_BRUT", tmp_path / "vide")
    assert nettoyage.main() == 1

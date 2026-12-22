"""Tests de l'étape de transformation et du contrat de données."""

from __future__ import annotations

import json

import pandas as pd

from pipeline import config, contrat, nettoyage, transformation


def ventes_exemple() -> pd.DataFrame:
    """Quatre ventes dont les médianes se calculent de tête."""
    return pd.DataFrame(
        {
            "code_zone": ["94080", "94080", "94080", "75111"],
            "code_departement": ["94", "94", "94", "75"],
            "type_bien": ["Appartement", "Appartement", "Maison", "Appartement"],
            "annee": pd.array([2024, 2025, 2025, 2025], dtype="Int16"),
            "prix_m2": [6_000.0, 8_000.0, 10_000.0, 12_000.0],
            "valeur_fonciere": [300_000.0, 400_000.0, 1_000_000.0, 600_000.0],
            "surface": [50.0, 50.0, 100.0, 50.0],
        }
    )


def test_resumer_calcule_mediane_et_effectif() -> None:
    resume = transformation.resumer(ventes_exemple(), ["code_zone"]).set_index("code_zone")
    assert resume.loc["94080", "nb_ventes"] == 3
    assert resume.loc["94080", "prix_m2_median"] == 8_000
    assert resume.loc["75111", "prix_m2_median"] == 12_000


def test_decliner_ajoute_les_totaux_par_type_et_par_periode() -> None:
    table = transformation.decliner(ventes_exemple(), ["code_zone"])
    vincennes = table[table["code_zone"] == "94080"].set_index(["type_bien", "periode"])
    assert vincennes.loc[("Tous", config.LIBELLE_TOUTE_PERIODE), "nb_ventes"] == 3
    assert vincennes.loc[("Appartement", config.LIBELLE_TOUTE_PERIODE), "prix_m2_median"] == 7_000
    assert vincennes.loc[("Tous", "2025"), "prix_m2_median"] == 9_000
    assert vincennes.loc[("Maison", "2025"), "nb_ventes"] == 1


def test_la_region_additionne_les_departements() -> None:
    table = transformation.construire_prix_territoire(
        transformation.avec_territoires(ventes_exemple())
    )
    total = table[
        (table["type_bien"] == "Tous") & (table["periode"] == config.LIBELLE_TOUTE_PERIODE)
    ]
    total = total.set_index("code_territoire")["nb_ventes"]
    assert total[config.CODE_REGION] == total["94"] + total["75"] == 4


def test_classes_de_pieces_et_de_surface() -> None:
    pieces = transformation.classe_pieces(pd.Series([1, 4, 5, 9, 0], dtype="Int16"))
    assert pieces.tolist()[:4] == ["1 pièce", "4 pièces", "5 pièces et plus", "5 pièces et plus"]
    assert pd.isna(pieces.iloc[4])  # zéro pièce déclarée : non classé
    surfaces = transformation.classe_surface(pd.Series([29.9, 30.0, 149.0, 400.0]))
    assert surfaces.tolist() == ["Moins de 30 m²", "30 à 50 m²", "100 à 150 m²", "150 m² et plus"]


def test_pipeline_python_complet_respecte_le_contrat(dossier_donnees) -> None:
    assert nettoyage.main() == 0
    assert transformation.main() == 0
    assert contrat.verifier_dossier(config.DOSSIER_FINAL) == []

    zones = pd.read_parquet(config.DOSSIER_FINAL / "zones.parquet")
    assert set(zones["code_zone"]) == {"94080", "75111"}
    assert zones["a_un_contour"].all()

    contours = json.loads(
        (config.DOSSIER_FINAL / contrat.FICHIER_CONTOURS).read_text(encoding="utf-8")
    )
    assert {entite["id"] for entite in contours["features"]} == {"94080", "75111"}

    meta = json.loads(
        (config.DOSSIER_FINAL / contrat.FICHIER_METADONNEES).read_text(encoding="utf-8")
    )
    assert meta["volumes"]["ventes"] == 3
    assert meta["perimetre"]["annees"] == [2024, 2025]
    # Le dossier provisoire a été renommé : il ne doit plus exister.
    assert not config.DOSSIER_FINAL.with_name("final.partiel").exists()


def test_contours_manquants_repris_de_l_instantane(dossier_donnees) -> None:
    # L'API Géo n'a pas répondu pour Paris : pas de fichier de contours brut.
    (config.DOSSIER_BRUT / "contours" / "contours_75.geojson").unlink()
    assert nettoyage.main() == 0
    assert transformation.main() == 0

    zones = pd.read_parquet(config.DOSSIER_FINAL / "zones.parquet").set_index("code_zone")
    assert zones.loc["75111", "a_un_contour"]  # repris de data/secours
    assert zones.loc["94080", "a_un_contour"]  # téléchargé normalement

    contours = json.loads(
        (config.DOSSIER_FINAL / contrat.FICHIER_CONTOURS).read_text(encoding="utf-8")
    )
    identifiants = [entite["id"] for entite in contours["features"]]
    assert "75111" in identifiants and "94080" in identifiants
    assert len(identifiants) == len(set(identifiants))

    meta = json.loads(
        (config.DOSSIER_FINAL / contrat.FICHIER_METADONNEES).read_text(encoding="utf-8")
    )
    assert meta["volumes"]["departements_aux_contours_repris"] == ["75"]


def test_contours_d_un_ancien_perimetre_ignores(dossier_donnees) -> None:
    # Seules les ventes du Val-de-Marne sont lues, mais les contours de Paris
    # d'une extraction précédente sont encore sur le disque.
    assert nettoyage.main() == 0
    ventes = pd.read_parquet(config.FICHIER_VENTES)
    zones, contours, _ = transformation.construire_zones(ventes[ventes["code_departement"] == "94"])
    assert set(zones["code_zone"]) == {"94080"}
    assert [entite["id"] for entite in contours["features"]] == ["94080"]


def test_sans_aucun_contour_les_zones_restent_dans_les_classements(
    dossier_donnees, tmp_path, monkeypatch
) -> None:
    # Ni contours téléchargés, ni instantané : la carte sera vide, mais le
    # pipeline aboutit et les zones gardent leurs indicateurs.
    for fichier in (config.DOSSIER_BRUT / "contours").glob("*.geojson"):
        fichier.unlink()
    monkeypatch.setattr(config, "DOSSIER_SECOURS", tmp_path / "pas-d-instantane")
    assert nettoyage.main() == 0
    assert transformation.main() == 0

    zones = pd.read_parquet(config.DOSSIER_FINAL / "zones.parquet")
    assert set(zones["code_zone"]) == {"94080", "75111"}
    assert not zones["a_un_contour"].any()
    assert zones["nom_zone"].notna().all()
    assert contrat.verifier_dossier(config.DOSSIER_FINAL) == []


def test_sans_donnees_nettoyees_le_code_retour_est_1(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "FICHIER_VENTES", tmp_path / "absent.parquet")
    assert transformation.main() == 1


def test_le_contrat_detecte_un_fichier_manquant(dossier_donnees) -> None:
    nettoyage.main()
    transformation.main()
    (config.DOSSIER_FINAL / "prix_zone.parquet").unlink()
    erreurs = contrat.verifier_dossier(config.DOSSIER_FINAL)
    assert erreurs == ["Fichier manquant : prix_zone.parquet"]


def test_le_contrat_detecte_une_colonne_manquante(dossier_donnees) -> None:
    nettoyage.main()
    transformation.main()
    chemin = config.DOSSIER_FINAL / "territoires.parquet"
    pd.read_parquet(chemin).drop(columns="nom_territoire").to_parquet(chemin)
    erreurs = contrat.verifier_dossier(config.DOSSIER_FINAL)
    assert len(erreurs) == 1 and "nom_territoire" in erreurs[0]

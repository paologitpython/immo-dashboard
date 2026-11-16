"""Contrat de données entre le pipeline et le dashboard.

Ce module décrit les fichiers que la transformation doit produire et les
colonnes que le dashboard s'attend à y trouver. Il sert trois fois :
  - à la fin du pipeline, pour refuser de publier des données incomplètes ;
  - au démarrage du dashboard, pour choisir entre les données fraîches et
    l'instantané de secours ;
  - dans les tests automatiques, pour vérifier l'instantané versionné.

Lancement : python -m pipeline.contrat <dossier>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

FICHIER_CONTOURS = "contours_zones.geojson"
FICHIER_METADONNEES = "metadonnees.json"

_INDICATEURS = [
    "nb_ventes",
    "prix_m2_median",
    "prix_m2_q1",
    "prix_m2_q3",
    "prix_median",
    "surface_mediane",
]

# Nom de la table -> colonnes obligatoires.
TABLES: dict[str, list[str]] = {
    "zones": [
        "code_zone",
        "nom_zone",
        "code_departement",
        "nom_departement",
        "population",
        "longitude",
        "latitude",
        "a_un_contour",
    ],
    "territoires": ["code_territoire", "nom_territoire"],
    "prix_zone": ["code_zone", "type_bien", "periode", *_INDICATEURS],
    "prix_territoire": ["code_territoire", "type_bien", "periode", *_INDICATEURS],
    "evolution_territoire": [
        "code_territoire",
        "type_bien",
        "mois",
        "nb_ventes",
        "prix_m2_median",
    ],
    "evolution_zone": ["code_zone", "type_bien", "trimestre", "nb_ventes", "prix_m2_median"],
    "distribution": ["code_territoire", "type_bien", "periode", "tranche_prix_m2", "nb_ventes"],
    "typologie": [
        "code_territoire",
        "type_bien",
        "periode",
        "dimension",
        "modalite",
        *_INDICATEURS,
    ],
    "echantillon_ventes": [
        "code_departement",
        "nom_zone",
        "annee",
        "type_bien",
        "surface",
        "nb_pieces",
        "valeur_fonciere",
        "prix_m2",
    ],
}

CLES_METADONNEES = ["genere_le", "source", "perimetre", "volumes"]


def verifier_dossier(dossier: Path) -> list[str]:
    """Retourne la liste des écarts au contrat (liste vide = dossier valide).

    Seules les en-têtes des fichiers Parquet sont lues : la vérification
    reste instantanée, même au démarrage du dashboard.
    """
    dossier = Path(dossier)
    if not dossier.is_dir():
        return [f"Dossier introuvable : {dossier}"]

    erreurs: list[str] = []
    for nom, colonnes in TABLES.items():
        chemin = dossier / f"{nom}.parquet"
        if not chemin.is_file():
            erreurs.append(f"Fichier manquant : {chemin.name}")
            continue
        try:
            fichier = pq.ParquetFile(chemin)
        except Exception as erreur:  # fichier tronqué ou illisible
            erreurs.append(f"Fichier illisible : {chemin.name} ({erreur})")
            continue
        manquantes = sorted(set(colonnes) - set(fichier.schema_arrow.names))
        if manquantes:
            erreurs.append(f"{chemin.name} : colonnes manquantes {manquantes}")
        if fichier.metadata.num_rows == 0:
            erreurs.append(f"{chemin.name} : aucune ligne")

    contours = dossier / FICHIER_CONTOURS
    if not contours.is_file() or contours.stat().st_size == 0:
        erreurs.append(f"Fichier manquant ou vide : {FICHIER_CONTOURS}")

    metadonnees = dossier / FICHIER_METADONNEES
    if not metadonnees.is_file():
        erreurs.append(f"Fichier manquant : {FICHIER_METADONNEES}")
    else:
        try:
            contenu = json.loads(metadonnees.read_text(encoding="utf-8"))
        except json.JSONDecodeError as erreur:
            erreurs.append(f"{FICHIER_METADONNEES} illisible ({erreur})")
        else:
            for cle in CLES_METADONNEES:
                if cle not in contenu:
                    erreurs.append(f"{FICHIER_METADONNEES} : clé manquante « {cle} »")
    return erreurs


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("Usage : python -m pipeline.contrat <dossier>", file=sys.stderr)
        return 2
    erreurs = verifier_dossier(Path(arguments[0]))
    if erreurs:
        for erreur in erreurs:
            print(f"[ERREUR] {erreur}", file=sys.stderr)
        return 1
    print(f"[OK] {arguments[0]} respecte le contrat de données.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

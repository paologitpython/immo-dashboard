"""Configuration commune aux étapes Python du pipeline.

Tous les chemins et tous les seuils sont réunis ici : une règle de nettoyage
se modifie à un seul endroit, et la page « Données et méthode » du dashboard
affiche exactement les valeurs réellement appliquées.
"""

from __future__ import annotations

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]

# Dossier des données : par défaut « data/ » à la racine du projet. Dans
# Docker, la variable IMMO_DATA_DIR pointe vers un volume.
DOSSIER_DONNEES = Path(os.environ.get("IMMO_DATA_DIR", RACINE / "data"))

DOSSIER_BRUT = DOSSIER_DONNEES / "raw"  # sortie de l'extraction (Bash)
DOSSIER_NETTOYE = DOSSIER_DONNEES / "clean"  # sortie du nettoyage
DOSSIER_FINAL = DOSSIER_DONNEES / "final"  # sortie de la transformation

# Instantané versionné dans Git : il permet au dashboard de démarrer même
# sans réseau. Il reste toujours dans le dépôt, jamais dans le volume.
DOSSIER_SECOURS = RACINE / "data" / "secours"

FICHIER_VENTES = DOSSIER_NETTOYE / "ventes.parquet"
FICHIER_QUALITE = DOSSIER_NETTOYE / "qualite_nettoyage.json"

# --- Périmètre ----------------------------------------------------------------

NOMS_DEPARTEMENTS = {
    "75": "Paris",
    "77": "Seine-et-Marne",
    "78": "Yvelines",
    "91": "Essonne",
    "92": "Hauts-de-Seine",
    "93": "Seine-Saint-Denis",
    "94": "Val-de-Marne",
    "95": "Val-d'Oise",
}

CODE_REGION = "IDF"
NOM_REGION = "Île-de-France"

# Codes DVF des types de locaux.
CODE_MAISON = 1
CODE_APPARTEMENT = 2
CODE_LOCAL_PROFESSIONNEL = 4
TYPES_LOGEMENT = {CODE_MAISON: "Maison", CODE_APPARTEMENT: "Appartement"}

# Paris est une seule commune (75056) pour l'API Géo, mais DVF range ses
# ventes par arrondissement (75101 à 75120) : on garde les arrondissements.
CODE_COMMUNE_PARIS = "75056"

# --- Règles de nettoyage ------------------------------------------------------
# Les bornes écartent les erreurs de saisie et les ventes atypiques (parts
# de bien, ventes symboliques, immeubles entiers) qui fausseraient les prix.

SURFACE_MIN = 9.0  # m², surface minimale d'un logement décent
SURFACE_MAX = 500.0  # m²
PRIX_MIN = 10_000.0  # euros
PRIX_MAX = 20_000_000.0  # euros
PRIX_M2_MIN = 500.0  # euros par m²
PRIX_M2_MAX = 30_000.0  # euros par m²

# --- Règles de transformation -------------------------------------------------

LIBELLE_TOUS_TYPES = "Tous"
LIBELLE_TOUTE_PERIODE = "Toute la période"
LARGEUR_TRANCHE_PRIX_M2 = 500  # euros par m², pour l'histogramme

# Classes utilisées par la page « Statistiques », dans leur ordre d'affichage.
CLASSES_PIECES = ["1 pièce", "2 pièces", "3 pièces", "4 pièces", "5 pièces et plus"]
BORNES_SURFACE = [0, 30, 50, 70, 100, 150, float("inf")]  # m²
CLASSES_SURFACE = [
    "Moins de 30 m²",
    "30 à 50 m²",
    "50 à 70 m²",
    "70 à 100 m²",
    "100 à 150 m²",
    "150 m² et plus",
]
TAILLE_ECHANTILLON = 12_000  # ventes tirées au hasard pour le nuage de points
GRAINE_ALEATOIRE = 42  # tirage reproductible
TOLERANCE_CONTOURS = 0.0004  # degrés (environ 40 m), simplification des contours

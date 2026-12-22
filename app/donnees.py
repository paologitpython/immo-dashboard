"""Accès aux données du dashboard.

Le dashboard ne lit que les fichiers produits par l'étape de transformation.
Deux emplacements sont possibles :
  1. data/final/   : les données fraîches, écrites par le pipeline ;
  2. data/secours/ : un instantané versionné dans Git.

Le premier est utilisé s'il respecte le contrat de données, sinon le second
prend le relais : l'application démarre toujours, même sans réseau et même
si le pipeline a échoué.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from pipeline import config, contrat

ORIGINE_PIPELINE = "pipeline"
ORIGINE_SECOURS = "secours"

SEUIL_VENTES_DEFAUT = 30  # nombre minimal de ventes pour classer une zone


@st.cache_data(ttl=60, show_spinner=False)
def source_active() -> tuple[str, str]:
    """Retourne (dossier, origine) du jeu de données à afficher.

    Le résultat est gardé 60 secondes : un pipeline relancé pendant que le
    dashboard tourne est pris en compte sans redémarrage.
    """
    if not contrat.verifier_dossier(config.DOSSIER_FINAL):
        return str(config.DOSSIER_FINAL), ORIGINE_PIPELINE
    erreurs = contrat.verifier_dossier(config.DOSSIER_SECOURS)
    if erreurs:
        raise FileNotFoundError(
            "Aucun jeu de données utilisable : ni data/final ni data/secours "
            f"ne respectent le contrat ({'; '.join(erreurs)})."
        )
    return str(config.DOSSIER_SECOURS), ORIGINE_SECOURS


def _version(dossier: str) -> float:
    """Date de modification des métadonnées : change à chaque exécution du
    pipeline, ce qui invalide le cache des tables."""
    return (Path(dossier) / contrat.FICHIER_METADONNEES).stat().st_mtime


@st.cache_data(show_spinner=False)
def _lire_table(dossier: str, nom: str, version: float) -> pd.DataFrame:
    return pd.read_parquet(Path(dossier) / f"{nom}.parquet")


@st.cache_data(show_spinner=False)
def _lire_json(dossier: str, fichier: str, version: float) -> dict:
    return json.loads((Path(dossier) / fichier).read_text(encoding="utf-8"))


@st.cache_resource(show_spinner=False)
def _lire_contours(dossier: str, version: float) -> dict:
    # cache_resource : l'objet (1 Mo) est partagé sans être recopié à chaque
    # affichage. Il ne doit donc jamais être modifié.
    return json.loads((Path(dossier) / contrat.FICHIER_CONTOURS).read_text(encoding="utf-8"))


def table(nom: str) -> pd.DataFrame:
    dossier, _ = source_active()
    return _lire_table(dossier, nom, _version(dossier))


def metadonnees() -> dict:
    dossier, _ = source_active()
    return _lire_json(dossier, contrat.FICHIER_METADONNEES, _version(dossier))


def contours(code_territoire: str) -> dict:
    """Contours des zones d'un territoire (toute la région ou un département)."""
    dossier, _ = source_active()
    tous = _lire_contours(dossier, _version(dossier))
    if code_territoire == config.CODE_REGION:
        return tous
    return {
        "type": "FeatureCollection",
        "features": [
            entite for entite in tous["features"] if entite["id"].startswith(code_territoire)
        ],
    }


# --- Sélections courantes -------------------------------------------------------


def territoires() -> pd.DataFrame:
    return table("territoires")


def nom_territoire(code: str) -> str:
    noms = territoires().set_index("code_territoire")["nom_territoire"]
    return noms.get(code, code)


def periodes() -> list[str]:
    """« Toute la période », puis les années de la plus récente à la plus ancienne."""
    annees = sorted((str(annee) for annee in metadonnees()["perimetre"]["annees"]), reverse=True)
    return [config.LIBELLE_TOUTE_PERIODE, *annees]


def indicateurs_territoire(code: str, type_bien: str, periode: str) -> pd.Series | None:
    """Ligne d'indicateurs d'un territoire, ou None s'il n'y a aucune vente."""
    prix = table("prix_territoire")
    ligne = prix[
        (prix["code_territoire"] == code)
        & (prix["type_bien"] == type_bien)
        & (prix["periode"] == periode)
    ]
    return None if ligne.empty else ligne.iloc[0]


def variation_a_composition_constante(
    code_territoire: str, type_bien: str, debut: str, fin: str
) -> float | None:
    """Variation du prix au m² entre deux années, à répartition des ventes fixe.

    La médiane d'un ensemble change aussi quand la répartition des ventes
    change : si Paris pèse davantage une année, la médiane régionale monte
    même si les prix baissent partout. On compare donc, entre les deux années,
    la moyenne des médianes par département et par type de bien, avec des poids
    fixes : le nombre de ventes de chaque groupe sur toute la période.
    """
    prix = table("prix_territoire")
    if code_territoire == config.CODE_REGION:
        prix = prix[prix["code_territoire"] != config.CODE_REGION]
    else:
        prix = prix[prix["code_territoire"] == code_territoire]
    if type_bien == config.LIBELLE_TOUS_TYPES:
        prix = prix[prix["type_bien"] != config.LIBELLE_TOUS_TYPES]
    else:
        prix = prix[prix["type_bien"] == type_bien]

    groupes = prix.set_index(["code_territoire", "type_bien", "periode"])
    medianes = groupes["prix_m2_median"].unstack("periode")
    if debut not in medianes or fin not in medianes:
        return None
    poids = groupes["nb_ventes"].unstack("periode")[config.LIBELLE_TOUTE_PERIODE]
    # Un groupe sans vente l'une des deux années ne peut pas être comparé.
    medianes = medianes[[debut, fin]].dropna()
    poids = poids[medianes.index]
    if medianes.empty:
        return None
    return float((medianes[fin] * poids).sum() / (medianes[debut] * poids).sum() - 1)


def prix_zones(code_territoire: str, type_bien: str, periode: str) -> pd.DataFrame:
    """Indicateurs de toutes les zones d'un territoire, avec leur nom."""
    prix = table("prix_zone")
    prix = prix[(prix["type_bien"] == type_bien) & (prix["periode"] == periode)]
    zones = table("zones")
    if code_territoire != config.CODE_REGION:
        zones = zones[zones["code_departement"] == code_territoire]
    colonnes = ["code_zone", "nom_zone", "code_departement", "nom_departement", "a_un_contour"]
    return zones[colonnes].merge(prix, on="code_zone", how="inner")


def lisser(evolution: pd.DataFrame, cles: list[str], colonne: str, mois: int = 3) -> pd.Series:
    """Moyenne glissante d'une série mensuelle, calculée séparément par groupe.

    Les médianes mensuelles sont en dents de scie : d'un mois à l'autre, la
    part des secteurs chers dans les ventes enregistrées varie beaucoup.
    La moyenne sur trois mois fait ressortir la tendance.
    """
    ordonnee = evolution.sort_values([*cles, "mois"])
    return ordonnee.groupby(cles, observed=True)[colonne].transform(
        lambda serie: serie.rolling(mois, min_periods=1).mean()
    )


def completer_trimestres(evolution: pd.DataFrame, trimestres: list[str]) -> pd.DataFrame:
    """Ajoute une ligne vide pour chaque trimestre absent d'une commune.

    Sans elle, Plotly relie les deux trimestres voisins par un trait, comme
    si le prix entre les deux était connu.
    """
    grille = pd.MultiIndex.from_product(
        [evolution["code_zone"].unique(), trimestres], names=["code_zone", "trimestre"]
    )
    return evolution.set_index(["code_zone", "trimestre"]).reindex(grille).reset_index()


def variation_zones(code_territoire: str, type_bien: str) -> pd.DataFrame:
    """Variation du prix médian au m² entre la première et la dernière année."""
    annees = sorted(str(annee) for annee in metadonnees()["perimetre"]["annees"])
    if len(annees) < 2:
        return pd.DataFrame()
    debut = prix_zones(code_territoire, type_bien, annees[0])
    fin = prix_zones(code_territoire, type_bien, annees[-1])
    fusion = debut.merge(
        fin[["code_zone", "nb_ventes", "prix_m2_median"]],
        on="code_zone",
        suffixes=("_debut", "_fin"),
    )
    fusion["variation"] = fusion["prix_m2_median_fin"] / fusion["prix_m2_median_debut"] - 1
    fusion.attrs["annee_debut"] = annees[0]
    fusion.attrs["annee_fin"] = annees[-1]
    return fusion

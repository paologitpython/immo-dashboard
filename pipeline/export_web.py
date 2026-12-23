"""Exporte les tables du pipeline en un seul fichier JSON pour l'interface 3D.

Aucun indicateur n'est recalculé ici : les médianes viennent telles quelles de
la transformation. Les tables deviennent des listes alignées sur les zones,
bien plus légères que des lignes répétant leurs clés.

Lancement : python -m pipeline.export_web <fichier.json>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd

from pipeline import config, contrat

# Origine et échelle de la carte 3D : une unité vaut un kilomètre.
LONGITUDE_ORIGINE, LATITUDE_ORIGINE = 2.45, 48.68
KM_PAR_DEGRE = 111.32
VENTES_MIN_PAR_TRIMESTRE = 5  # en dessous, la médiane d'un trimestre n'est pas montrée

TYPES_BIEN = [config.LIBELLE_TOUS_TYPES, *config.TYPES_LOGEMENT.values()]

INDICATEURS = {
    "n": "nb_ventes",
    "m2": "prix_m2_median",
    "q1": "prix_m2_q1",
    "q3": "prix_m2_q3",
    "prix": "prix_median",
    "surface": "surface_mediane",
}


def dossier_source() -> Path:
    """data/final s'il respecte le contrat, sinon l'instantané de secours."""
    for dossier in (config.DOSSIER_FINAL, config.DOSSIER_SECOURS):
        if not contrat.verifier_dossier(dossier):
            return dossier
    raise FileNotFoundError("Ni data/final ni data/secours ne respectent le contrat de données.")


def projeter(longitude: float, latitude: float) -> list[float]:
    """Degrés -> kilomètres autour de l'origine, au centième (10 m)."""
    est = (longitude - LONGITUDE_ORIGINE) * KM_PAR_DEGRE * math.cos(math.radians(LATITUDE_ORIGINE))
    nord = (latitude - LATITUDE_ORIGINE) * KM_PAR_DEGRE
    return [round(est, 2), round(-nord, 2)]


def liste(serie: pd.Series) -> list:
    """Liste JSON : les nombres entiers sans « .0 », les valeurs absentes en null."""
    return [
        None if pd.isna(valeur) else int(valeur) if float(valeur).is_integer() else float(valeur)
        for valeur in serie
    ]


def contours(dossier: Path) -> dict[str, list]:
    entites = json.loads((dossier / contrat.FICHIER_CONTOURS).read_text(encoding="utf-8"))
    resultat = {}
    for entite in entites["features"]:
        geometrie = entite["geometry"]
        polygones = geometrie["coordinates"]
        if geometrie["type"] == "Polygon":
            polygones = [polygones]
        resultat[entite["properties"]["code_zone"]] = [
            [[projeter(*point[:2]) for point in anneau] for anneau in polygone]
            for polygone in polygones
        ]
    return resultat


def par_selection(table: pd.DataFrame, cle: str, codes: list[str], periodes: list[str]) -> dict:
    """{type: {période: {indicateur: [une valeur par code]}}}.

    Toutes les combinaisons existent, même sans aucune vente (périmètre réduit).
    """
    resultat: dict = {}
    for type_bien in TYPES_BIEN:
        resultat[type_bien] = {}
        for periode in periodes:
            groupe = table[(table["type_bien"] == type_bien) & (table["periode"] == periode)]
            aligne = groupe.set_index(cle).reindex(codes)
            resultat[type_bien][periode] = {
                court: liste(aligne[colonne]) for court, colonne in INDICATEURS.items()
            }
    return resultat


def series(table: pd.DataFrame, cle: str, temps: str, codes: list[str], axe: list[str]) -> dict:
    """{type: {"n" | "m2": [une série par code]}}."""
    resultat = {}
    for type_bien in TYPES_BIEN:
        groupe = table[table["type_bien"] == type_bien]
        resultat[type_bien] = {}
        for court in ("n", "m2"):
            grille = groupe.pivot(index=cle, columns=temps, values=INDICATEURS[court])
            grille = grille.reindex(index=codes, columns=axe)
            resultat[type_bien][court] = [liste(ligne) for _, ligne in grille.iterrows()]
    return resultat


def construire(dossier: Path) -> dict:
    tables = {nom: pd.read_parquet(dossier / f"{nom}.parquet") for nom in contrat.TABLES}
    zones, territoires = tables["zones"], tables["territoires"]
    codes, codes_territoires = list(zones["code_zone"]), list(territoires["code_territoire"])
    formes = contours(dossier)
    meta = json.loads((dossier / contrat.FICHIER_METADONNEES).read_text(encoding="utf-8"))
    annees = [str(annee) for annee in meta["perimetre"]["annees"]]
    periodes = [config.LIBELLE_TOUTE_PERIODE, *annees]

    trimestriel = tables["evolution_zone"]
    trimestriel = trimestriel[trimestriel["nb_ventes"] >= VENTES_MIN_PAR_TRIMESTRE]
    trimestres = sorted(trimestriel["trimestre"].unique())
    mois = sorted(tables["evolution_territoire"]["mois"].unique())

    selection = ["code_territoire", "type_bien", "periode"]
    distribution = {
        "|".join(cles): [liste(groupe["tranche_prix_m2"]), liste(groupe["nb_ventes"])]
        for cles, groupe in tables["distribution"].groupby(selection, observed=True)
    }
    typologie: dict = {}
    for cles, groupe in tables["typologie"].groupby([*selection, "dimension"], observed=True):
        ordre = config.CLASSES_SURFACE if cles[3] == "Surface" else config.CLASSES_PIECES
        aligne = groupe.set_index("modalite").reindex(ordre).dropna(subset=["nb_ventes"])
        typologie.setdefault("|".join(cles[:3]), {})[cles[3]] = [
            list(aligne.index),
            liste(aligne["prix_m2_median"]),
            liste(aligne["nb_ventes"]),
        ]

    rang = {
        cle: i
        for i, cle in enumerate(zip(zones["nom_zone"], zones["code_departement"], strict=True))
    }
    ventes = tables["echantillon_ventes"]
    ventes = ventes.assign(
        zone=[
            rang.get(cle)
            for cle in zip(ventes["nom_zone"], ventes["code_departement"], strict=True)
        ]
    ).dropna(subset=["zone", "nb_pieces"])

    return {
        "meta": meta,
        "origine": "secours" if dossier == config.DOSSIER_SECOURS else "pipeline",
        "zones": {
            "code": codes,
            "nom": list(zones["nom_zone"]),
            "dep": list(zones["code_departement"]),
            "population": liste(zones["population"]),
            "contour": [formes.get(code) for code in codes],
        },
        "territoires": {"code": codes_territoires, "nom": list(territoires["nom_territoire"])},
        "prixZone": par_selection(tables["prix_zone"], "code_zone", codes, periodes),
        "prixTerritoire": par_selection(
            tables["prix_territoire"], "code_territoire", codes_territoires, periodes
        ),
        "trimestres": trimestres,
        "evolutionZone": series(trimestriel, "code_zone", "trimestre", codes, trimestres),
        "mois": mois,
        "evolutionTerritoire": series(
            tables["evolution_territoire"], "code_territoire", "mois", codes_territoires, mois
        ),
        "distribution": distribution,
        "typologie": typologie,
        "ventes": {
            "zone": liste(ventes["zone"]),
            "annee": liste(ventes["annee"]),
            "maison": [int(type_bien == "Maison") for type_bien in ventes["type_bien"]],
            "surface": liste(ventes["surface"].round()),
            "pieces": liste(ventes["nb_pieces"]),
            "m2": liste(ventes["prix_m2"].round()),
        },
    }


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("Usage : python -m pipeline.export_web <fichier.json>", file=sys.stderr)
        return 2
    destination = Path(arguments[0])
    destination.parent.mkdir(parents=True, exist_ok=True)
    source = dossier_source()
    partiel = destination.with_name(destination.name + ".partiel")
    contenu = json.dumps(construire(source), ensure_ascii=False, separators=(",", ":"))
    partiel.write_text(contenu, encoding="utf-8")
    partiel.replace(destination)
    print(f"[OK] {destination} : {destination.stat().st_size / 1e6:.1f} Mo, depuis {source.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

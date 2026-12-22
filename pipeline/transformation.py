"""Étape 3 du pipeline : TRANSFORMATION (données nettoyées -> données finales).

Calcule tous les indicateurs que le dashboard affiche : prix médians par
zone, par territoire et par période, évolutions, distributions, typologies,
ainsi que des contours géographiques allégés pour la carte.

Le dashboard ne lit QUE ces fichiers. Ils pèsent quelques mégaoctets au
lieu de plusieurs centaines pour les données brutes : l'application démarre
vite et tient dans un petit serveur (512 Mo de mémoire sur Render).

Une médiane ne s'additionne pas (la médiane de deux communes n'est pas la
moyenne de leurs médianes) : chaque combinaison de filtres proposée par le
dashboard est donc calculée ici, à partir des ventes elles-mêmes.

Contrat :
  - entrée  : <données>/clean/ventes.parquet et <données>/raw/contours/*.geojson
  - sortie  : <données>/final/ (voir pipeline/contrat.py pour le détail)
  - code retour 0 si tous les fichiers sont écrits, 1 sinon.

Lancement : python -m pipeline.transformation
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from shapely.geometry import mapping, shape

from pipeline import config, contrat

INDICATEURS = [
    "nb_ventes",
    "prix_m2_median",
    "prix_m2_q1",
    "prix_m2_q3",
    "prix_median",
    "surface_mediane",
]


def resumer(ventes: pd.DataFrame, cles: list[str]) -> pd.DataFrame:
    """Calcule les indicateurs de prix pour chaque groupe défini par « cles »."""
    groupes = ventes.groupby(cles, observed=True)
    quartiles = groupes["prix_m2"].quantile([0.25, 0.5, 0.75]).unstack()
    resume = pd.DataFrame(
        {
            "nb_ventes": groupes.size(),
            "prix_m2_median": quartiles[0.5].round(0),
            "prix_m2_q1": quartiles[0.25].round(0),
            "prix_m2_q3": quartiles[0.75].round(0),
            "prix_median": groupes["valeur_fonciere"].median().round(0),
            "surface_mediane": groupes["surface"].median().round(1),
        }
    )
    return resume.reset_index()


def decliner(ventes: pd.DataFrame, cles: list[str]) -> pd.DataFrame:
    """Répète « resumer » pour chaque type de bien et chaque période.

    Produit une ligne par combinaison (clés, type de bien, période), en
    ajoutant les totaux « Tous » et « Toute la période ».
    """
    morceaux = []
    for type_bien in [None, *config.TYPES_LOGEMENT.values()]:
        selection = ventes if type_bien is None else ventes[ventes["type_bien"] == type_bien]
        for par_annee in (False, True):
            if selection.empty:
                continue
            resume = resumer(selection, [*cles, "annee"] if par_annee else cles)
            resume["type_bien"] = type_bien or config.LIBELLE_TOUS_TYPES
            if par_annee:
                resume["periode"] = resume.pop("annee").astype(str)
            else:
                resume["periode"] = config.LIBELLE_TOUTE_PERIODE
            morceaux.append(resume)
    return pd.concat(morceaux, ignore_index=True)


def avec_territoires(ventes: pd.DataFrame) -> pd.DataFrame:
    """Duplique les ventes pour les compter une fois dans leur département
    et une fois dans la région : un seul regroupement donne les deux niveaux.
    """
    par_departement = ventes.assign(code_territoire=ventes["code_departement"])
    regionale = ventes.assign(code_territoire=config.CODE_REGION)
    return pd.concat([par_departement, regionale], ignore_index=True)


def construire_prix_zone(ventes: pd.DataFrame) -> pd.DataFrame:
    table = decliner(ventes, ["code_zone"])
    return table[["code_zone", "type_bien", "periode", *INDICATEURS]]


def construire_prix_territoire(ventes_territoires: pd.DataFrame) -> pd.DataFrame:
    table = decliner(ventes_territoires, ["code_territoire"])
    return table[["code_territoire", "type_bien", "periode", *INDICATEURS]]


def construire_evolution(ventes: pd.DataFrame, cle: str, pas: str) -> pd.DataFrame:
    """Prix médian au m² et nombre de ventes par pas de temps (mois, trimestre)."""
    morceaux = []
    for type_bien in [None, *config.TYPES_LOGEMENT.values()]:
        selection = ventes if type_bien is None else ventes[ventes["type_bien"] == type_bien]
        if selection.empty:
            continue
        groupes = selection.groupby([cle, pas], observed=True)["prix_m2"]
        resume = pd.DataFrame(
            {"nb_ventes": groupes.size(), "prix_m2_median": groupes.median().round(0)}
        ).reset_index()
        resume["type_bien"] = type_bien or config.LIBELLE_TOUS_TYPES
        morceaux.append(resume)
    table = pd.concat(morceaux, ignore_index=True)
    return table[[cle, "type_bien", pas, "nb_ventes", "prix_m2_median"]]


def construire_distribution(ventes_territoires: pd.DataFrame) -> pd.DataFrame:
    """Nombre de ventes par tranche de prix au m² (pour l'histogramme)."""
    largeur = config.LARGEUR_TRANCHE_PRIX_M2
    table = ventes_territoires.assign(
        tranche_prix_m2=(ventes_territoires["prix_m2"] // largeur * largeur).astype("int64")
    )
    morceaux = []
    for type_bien in [None, *config.TYPES_LOGEMENT.values()]:
        selection = table if type_bien is None else table[table["type_bien"] == type_bien]
        for par_annee in (False, True):
            if selection.empty:
                continue
            cles = ["code_territoire", "tranche_prix_m2"]
            compte = (
                selection.groupby([*cles, "annee"] if par_annee else cles, observed=True)
                .size()
                .rename("nb_ventes")
                .reset_index()
            )
            compte["type_bien"] = type_bien or config.LIBELLE_TOUS_TYPES
            if par_annee:
                compte["periode"] = compte.pop("annee").astype(str)
            else:
                compte["periode"] = config.LIBELLE_TOUTE_PERIODE
            morceaux.append(compte)
    table = pd.concat(morceaux, ignore_index=True)
    return table[["code_territoire", "type_bien", "periode", "tranche_prix_m2", "nb_ventes"]]


def classe_pieces(nb_pieces: pd.Series) -> pd.Series:
    """Regroupe le nombre de pièces en cinq classes (la dernière : 5 et plus)."""
    dernier = len(config.CLASSES_PIECES)
    libelles = dict(enumerate(config.CLASSES_PIECES, start=1))
    classes = nb_pieces.clip(upper=dernier).map(libelles)
    return classes.where(nb_pieces.notna() & (nb_pieces > 0)).astype("string")


def classe_surface(surface: pd.Series) -> pd.Series:
    """Range chaque surface dans sa classe (borne basse incluse)."""
    classes = pd.cut(
        surface, bins=config.BORNES_SURFACE, labels=config.CLASSES_SURFACE, right=False
    )
    return classes.astype("string")


def construire_typologie(ventes_territoires: pd.DataFrame) -> pd.DataFrame:
    """Indicateurs par nombre de pièces et par classe de surface."""
    morceaux = []
    decoupages = {
        "Nombre de pièces": classe_pieces(ventes_territoires["nb_pieces"]),
        "Surface": classe_surface(ventes_territoires["surface"]),
    }
    for dimension, classes in decoupages.items():
        table = ventes_territoires.assign(modalite=classes).dropna(subset=["modalite"])
        resume = decliner(table, ["code_territoire", "modalite"])
        resume["dimension"] = dimension
        morceaux.append(resume)
    table = pd.concat(morceaux, ignore_index=True)
    return table[["code_territoire", "type_bien", "periode", "dimension", "modalite", *INDICATEURS]]


def construire_echantillon(ventes: pd.DataFrame) -> pd.DataFrame:
    """Tire au hasard des ventes pour le nuage de points prix / surface.

    Le tirage est proportionnel à chaque département et reproductible
    (graine fixe) : deux exécutions donnent le même échantillon.
    """
    fraction = min(1.0, config.TAILLE_ECHANTILLON / len(ventes))
    echantillon = ventes.groupby("code_departement", observed=True).sample(
        frac=fraction, random_state=config.GRAINE_ALEATOIRE
    )
    colonnes = [
        "code_departement",
        "nom_zone",
        "annee",
        "type_bien",
        "surface",
        "nb_pieces",
        "valeur_fonciere",
        "prix_m2",
    ]
    return echantillon[colonnes].reset_index(drop=True)


def arrondir_coordonnees(coordonnees, decimales: int = 4):
    """Arrondit récursivement les coordonnées d'une géométrie GeoJSON."""
    if isinstance(coordonnees, (list, tuple)):
        if coordonnees and isinstance(coordonnees[0], (int, float)):
            return [round(valeur, decimales) for valeur in coordonnees]
        return [arrondir_coordonnees(element, decimales) for element in coordonnees]
    return coordonnees


COLONNES_ZONES = [
    "code_zone",
    "nom_zone",
    "code_departement",
    "population",
    "longitude",
    "latitude",
    "a_un_contour",
]


def zones_depuis_contours_bruts() -> tuple[list[dict], list[dict]]:
    """Lit les contours téléchargés par l'extraction et les simplifie.

    Les contours officiels sont très détaillés : on les simplifie (tolérance
    d'environ 40 m) pour que la carte s'affiche vite dans le navigateur.
    Un fichier absent ou illisible est ignoré : le repli s'en charge.
    """
    lignes, entites = [], []
    for chemin in sorted((config.DOSSIER_BRUT / "contours").glob("contours_*.geojson")):
        try:
            contenu = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for entite in contenu.get("features", []):
            proprietes = entite["properties"]
            code = str(proprietes["code"])
            if code == config.CODE_COMMUNE_PARIS or entite.get("geometry") is None:
                continue
            geometrie = shape(entite["geometry"]).simplify(
                config.TOLERANCE_CONTOURS, preserve_topology=True
            )
            centre = geometrie.representative_point()
            lignes.append(
                {
                    "code_zone": code,
                    "nom_zone": proprietes["nom"],
                    "code_departement": code[:2],
                    "population": proprietes.get("population"),
                    "longitude": round(centre.x, 5),
                    "latitude": round(centre.y, 5),
                    "a_un_contour": True,
                }
            )
            geojson = mapping(geometrie)
            entites.append(
                {
                    "type": "Feature",
                    "id": code,
                    "properties": {"code_zone": code, "nom_zone": proprietes["nom"]},
                    "geometry": {
                        "type": geojson["type"],
                        "coordinates": arrondir_coordonnees(geojson["coordinates"]),
                    },
                }
            )
    return lignes, entites


def zones_depuis_instantane(departements: set[str]) -> tuple[list[dict], list[dict]]:
    """Reprend, pour ces départements, les contours de l'instantané de secours.

    Les limites des communes changent très rarement : si l'API Géo ne répond
    pas, mieux vaut des ventes fraîches sur les derniers contours connus que
    pas de mise à jour du tout.
    """
    fichier_zones = config.DOSSIER_SECOURS / "zones.parquet"
    fichier_contours = config.DOSSIER_SECOURS / contrat.FICHIER_CONTOURS
    if not departements or not fichier_zones.exists() or not fichier_contours.exists():
        return [], []
    zones = pd.read_parquet(fichier_zones)
    zones = zones[zones["code_departement"].isin(list(departements)) & zones["a_un_contour"]]
    lignes = zones[COLONNES_ZONES].astype({"population": "object"}).to_dict("records")
    contours = json.loads(fichier_contours.read_text(encoding="utf-8"))
    entites = [entite for entite in contours["features"] if entite["id"][:2] in departements]
    return lignes, entites


def construire_zones(ventes: pd.DataFrame) -> tuple[pd.DataFrame, dict, list[str]]:
    """Construit le référentiel des zones et leurs contours.

    Retourne aussi la liste des départements dont les contours viennent de
    l'instantané, faute d'avoir pu être téléchargés.
    """
    lignes, entites = zones_depuis_contours_bruts()

    # Des contours d'un ancien périmètre peuvent rester sur le disque.
    attendus = set(ventes["code_departement"].unique())
    lignes = [ligne for ligne in lignes if ligne["code_departement"] in attendus]
    entites = [entite for entite in entites if entite["id"][:2] in attendus]
    manquants = attendus - {ligne["code_departement"] for ligne in lignes}
    lignes_secours, entites_secours = zones_depuis_instantane(manquants)
    repris = sorted({ligne["code_departement"] for ligne in lignes_secours})
    if repris:
        print(
            "[ALERTE] Contours non téléchargés pour : "
            + ", ".join(repris)
            + ". Reprise des derniers contours connus (instantané)."
        )

    zones = pd.DataFrame(lignes + lignes_secours, columns=COLONNES_ZONES)
    zones = zones.drop_duplicates(subset="code_zone")

    # Certaines ventes portent le code d'une commune qui a fusionné depuis,
    # ou d'un département sans contours disponibles : la zone reste dans les
    # classements (avec le nom donné par DVF), mais pas sur la carte.
    connues = set(zones["code_zone"])
    orphelines = (
        ventes.loc[~ventes["code_zone"].isin(connues)]
        .groupby("code_zone", observed=True)
        .agg(nom_zone=("nom_zone", "first"), code_departement=("code_departement", "first"))
        .reset_index()
    )
    orphelines["a_un_contour"] = False
    zones = pd.concat([zones, orphelines], ignore_index=True)
    zones["nom_departement"] = zones["code_departement"].map(config.NOMS_DEPARTEMENTS)
    zones["population"] = pd.to_numeric(zones["population"], errors="coerce").astype("Int64")
    zones["a_un_contour"] = zones["a_un_contour"].astype(bool)
    zones = zones.sort_values("code_zone").reset_index(drop=True)

    contours = {"type": "FeatureCollection", "features": entites + entites_secours}
    return zones, contours, repris


def construire_territoires() -> pd.DataFrame:
    lignes = [{"code_territoire": config.CODE_REGION, "nom_territoire": config.NOM_REGION}]
    lignes += [
        {"code_territoire": code, "nom_territoire": nom}
        for code, nom in config.NOMS_DEPARTEMENTS.items()
    ]
    return pd.DataFrame(lignes)


def lire_json(chemin: Path) -> dict:
    if chemin.exists():
        return json.loads(chemin.read_text(encoding="utf-8"))
    return {}


def main() -> int:
    if not config.FICHIER_VENTES.exists():
        print(
            f"[ERREUR] {config.FICHIER_VENTES} est introuvable. "
            "Lancez d'abord : python -m pipeline.nettoyage",
            file=sys.stderr,
        )
        return 1

    ventes = pd.read_parquet(config.FICHIER_VENTES)
    # Seuls les départements du périmètre sont gardés (un fichier brut d'un
    # autre département resterait sinon dans les totaux régionaux).
    ventes = ventes[ventes["code_departement"].isin(list(config.NOMS_DEPARTEMENTS))]
    if ventes.empty:
        print("[ERREUR] Aucune vente dans le périmètre.", file=sys.stderr)
        return 1
    print(f"[INFO] {len(ventes)} ventes lues")

    ventes_territoires = avec_territoires(ventes)
    zones, contours, contours_repris = construire_zones(ventes)

    tables = {
        "zones": zones,
        "territoires": construire_territoires(),
        "prix_zone": construire_prix_zone(ventes),
        "prix_territoire": construire_prix_territoire(ventes_territoires),
        "evolution_territoire": construire_evolution(ventes_territoires, "code_territoire", "mois"),
        "evolution_zone": construire_evolution(ventes, "code_zone", "trimestre"),
        "distribution": construire_distribution(ventes_territoires),
        "typologie": construire_typologie(ventes_territoires),
        "echantillon_ventes": construire_echantillon(ventes),
    }

    qualite = lire_json(config.FICHIER_QUALITE)
    metadonnees = {
        "genere_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": "Demandes de valeurs foncières géolocalisées (data.gouv.fr) et API Géo",
        "licence": "Licence Ouverte / Open Licence 2.0 (Etalab)",
        "perimetre": {
            "region": config.NOM_REGION,
            "departements": sorted(ventes["code_departement"].unique().tolist()),
            "annees": sorted(int(annee) for annee in ventes["annee"].unique()),
            "premiere_vente": ventes["date_mutation"].min().strftime("%Y-%m-%d"),
            "derniere_vente": ventes["date_mutation"].max().strftime("%Y-%m-%d"),
        },
        "volumes": {
            "ventes": int(len(ventes)),
            "zones": int(len(zones)),
            "zones_sans_contour": int((~zones["a_un_contour"]).sum()),
            "departements_aux_contours_repris": contours_repris,
            "ventes_par_type": {
                str(type_bien): int(nombre)
                for type_bien, nombre in ventes["type_bien"].value_counts().items()
            },
        },
        "seuils": qualite.get("seuils", {}),
        "bilan_nettoyage": qualite.get("bilan_global", {}),
        "largeur_tranche_prix_m2": config.LARGEUR_TRANCHE_PRIX_M2,
    }

    # Tout est écrit dans un dossier provisoire, vérifié, puis mis à la place
    # du dossier final : le dashboard ne voit jamais un jeu de fichiers
    # incomplet ou incohérent.
    provisoire = config.DOSSIER_FINAL.with_name(config.DOSSIER_FINAL.name + ".partiel")
    if provisoire.exists():
        shutil.rmtree(provisoire)
    provisoire.mkdir(parents=True)

    for nom, table in tables.items():
        table.to_parquet(provisoire / f"{nom}.parquet", index=False, compression="zstd")
        print(f"[INFO] {nom:<22} {len(table):>7} lignes")
    (provisoire / contrat.FICHIER_CONTOURS).write_text(
        json.dumps(contours, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (provisoire / contrat.FICHIER_METADONNEES).write_text(
        json.dumps(metadonnees, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    erreurs = contrat.verifier_dossier(provisoire)
    if erreurs:
        for erreur in erreurs:
            print(f"[ERREUR] {erreur}", file=sys.stderr)
        return 1

    if config.DOSSIER_FINAL.exists():
        shutil.rmtree(config.DOSSIER_FINAL)
    os.replace(provisoire, config.DOSSIER_FINAL)

    poids = sum(f.stat().st_size for f in config.DOSSIER_FINAL.iterdir()) / 1e6
    print(f"[OK] Données finales écrites dans {config.DOSSIER_FINAL} ({poids:.1f} Mo)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

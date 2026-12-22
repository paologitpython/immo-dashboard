"""Étape 2 du pipeline : NETTOYAGE (données brutes -> données nettoyées).

Lit les fichiers DVF compressés produits par l'extraction, garde les ventes
d'un seul logement (appartement ou maison), écarte les valeurs aberrantes et
écrit une table typée au format Parquet.

Pourquoi en Python ? Typer des colonnes, regrouper les lignes d'une même
vente et filtrer sur des seuils sont des opérations sur des tableaux :
pandas les exprime en quelques lignes, là où Bash et awk deviendraient
illisibles.

Contrat :
  - entrée  : <données>/raw/dvf/dvf_<année>_<département>.csv.gz, limités à
              ceux qu'inventorie <données>/raw/manifeste.csv
  - sortie  : <données>/clean/ventes.parquet
              <données>/clean/qualite_nettoyage.json (lignes écartées par règle)
  - code retour 0 si au moins une vente valide est écrite, 1 sinon.

Lancement : python -m pipeline.nettoyage
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from pipeline import config

COLONNES_LUES = [
    "id_mutation",
    "date_mutation",
    "nature_mutation",
    "valeur_fonciere",
    "adresse_numero",
    "adresse_nom_voie",
    "code_postal",
    "code_commune",
    "nom_commune",
    "code_departement",
    "lot1_numero",
    "code_type_local",
    "surface_reelle_bati",
    "nombre_pieces_principales",
    "longitude",
    "latitude",
]

# Les codes sont lus comme du texte : « 01 » ne doit pas devenir 1, et le
# code commune « 2A004 » de Corse n'est pas un nombre.
TYPES_LECTURE = {
    "id_mutation": "string",
    "nature_mutation": "string",
    "adresse_numero": "string",
    "adresse_nom_voie": "string",
    "code_postal": "string",
    "code_commune": "string",
    "nom_commune": "string",
    "code_departement": "string",
    "lot1_numero": "string",
}

# Deux lignes identiques sur ces colonnes décrivent le même local : DVF
# répète une maison autant de fois qu'elle compte de parcelles de terrain.
CLE_LOCAL = [
    "id_mutation",
    "code_type_local",
    "surface_reelle_bati",
    "nombre_pieces_principales",
    "adresse_numero",
    "adresse_nom_voie",
    "lot1_numero",
]

COLONNES_SORTIE = [
    "id_mutation",
    "date_mutation",
    "annee",
    "trimestre",
    "mois",
    "type_bien",
    "valeur_fonciere",
    "surface",
    "nb_pieces",
    "prix_m2",
    "code_zone",
    "nom_zone",
    "code_departement",
    "code_postal",
    "longitude",
    "latitude",
]


def nettoyer_fichier(chemin: Path) -> tuple[pd.DataFrame, dict[str, int]]:
    """Nettoie un fichier DVF et retourne les ventes gardées et le bilan."""
    brut = pd.read_csv(chemin, usecols=COLONNES_LUES, dtype=TYPES_LECTURE)
    return nettoyer_table(brut)


def nettoyer_table(brut: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Applique les règles de nettoyage à une table DVF brute.

    Le bilan compte les lignes restantes après chaque règle : il rend le
    nettoyage vérifiable au lieu d'être une boîte noire.
    """
    bilan: dict[str, int] = {"lignes_brutes": len(brut)}

    # Règle 1 : les ventes classiques seulement (ni échange, ni adjudication,
    # ni vente sur plan, dont le prix ne reflète pas le marché de l'ancien).
    ventes = brut[brut["nature_mutation"] == "Vente"]
    bilan["apres_nature_vente"] = len(ventes)

    # Règle 2 : les locaux principaux seulement (maison, appartement, local
    # professionnel) ; les dépendances et les terrains nus sont ignorés.
    codes_utiles = [
        config.CODE_MAISON,
        config.CODE_APPARTEMENT,
        config.CODE_LOCAL_PROFESSIONNEL,
    ]
    locaux = ventes[ventes["code_type_local"].isin(codes_utiles)]
    locaux = locaux.drop_duplicates(subset=CLE_LOCAL)
    bilan["locaux_distincts"] = len(locaux)

    # Règle 3 : une vente = un seul logement. Le prix DVF porte sur toute la
    # mutation : si elle regroupe deux appartements ou un logement et un
    # commerce, le prix de chaque bien est inconnu.
    est_logement = locaux["code_type_local"].isin(list(config.TYPES_LOGEMENT))
    par_mutation = (
        pd.DataFrame(
            {
                "id_mutation": locaux["id_mutation"],
                "nb_logements": est_logement.astype("int64"),
                "nb_locaux_pro": (~est_logement).astype("int64"),
            }
        )
        .groupby("id_mutation", as_index=False)
        .sum()
    )
    mutations_simples = par_mutation.loc[
        (par_mutation["nb_logements"] == 1) & (par_mutation["nb_locaux_pro"] == 0),
        "id_mutation",
    ]
    logements = locaux[est_logement & locaux["id_mutation"].isin(mutations_simples)]
    bilan["apres_vente_un_seul_logement"] = len(logements)

    # Règle 4 : les informations indispensables doivent être renseignées.
    logements = logements.dropna(
        subset=["valeur_fonciere", "surface_reelle_bati", "code_commune", "date_mutation"]
    )
    bilan["apres_valeurs_renseignees"] = len(logements)

    # Règle 5 : bornes sur la surface et sur le prix.
    logements = logements[
        logements["surface_reelle_bati"].between(config.SURFACE_MIN, config.SURFACE_MAX)
        & logements["valeur_fonciere"].between(config.PRIX_MIN, config.PRIX_MAX)
    ]
    bilan["apres_bornes_surface_prix"] = len(logements)

    # Règle 6 : bornes sur le prix au m², calculé ici une fois pour toutes.
    prix_m2 = logements["valeur_fonciere"] / logements["surface_reelle_bati"]
    garde = prix_m2.between(config.PRIX_M2_MIN, config.PRIX_M2_MAX)
    logements = logements[garde].assign(prix_m2=prix_m2[garde].round(1))
    bilan["apres_bornes_prix_m2"] = len(logements)

    return mettre_en_forme(logements), bilan


def mettre_en_forme(logements: pd.DataFrame) -> pd.DataFrame:
    """Renomme, type et ordonne les colonnes de la table nettoyée."""
    dates = pd.to_datetime(logements["date_mutation"], errors="coerce")
    table = pd.DataFrame(
        {
            "id_mutation": logements["id_mutation"],
            "date_mutation": dates,
            "annee": dates.dt.year.astype("Int16"),
            "trimestre": dates.dt.year.astype("string") + "-T" + dates.dt.quarter.astype("string"),
            "mois": dates.dt.strftime("%Y-%m"),
            "type_bien": logements["code_type_local"].map(config.TYPES_LOGEMENT),
            "valeur_fonciere": logements["valeur_fonciere"].astype("float64"),
            "surface": logements["surface_reelle_bati"].astype("float64"),
            "nb_pieces": logements["nombre_pieces_principales"].astype("Int16"),
            "prix_m2": logements["prix_m2"].astype("float64"),
            "code_zone": logements["code_commune"],
            "nom_zone": logements["nom_commune"],
            "code_departement": logements["code_departement"],
            "code_postal": logements["code_postal"],
            "longitude": logements["longitude"].astype("float64"),
            "latitude": logements["latitude"].astype("float64"),
        }
    )
    table = table.dropna(subset=["date_mutation"])
    return table[COLONNES_SORTIE].reset_index(drop=True)


def fichiers_a_nettoyer() -> list[Path]:
    """Fichiers DVF de la dernière extraction, d'après son manifeste.

    Le dossier peut contenir d'autres fichiers, téléchargés auparavant pour un
    périmètre plus large : les lire fausserait les totaux. Sans manifeste
    (fichiers déposés à la main), tout le dossier est lu.
    """
    presents = sorted((config.DOSSIER_BRUT / "dvf").glob("dvf_*.csv.gz"))
    manifeste = config.DOSSIER_BRUT / "manifeste.csv"
    if not manifeste.is_file():
        return presents
    inventaire = set(pd.read_csv(manifeste, usecols=["fichier"])["fichier"])
    return [chemin for chemin in presents if f"dvf/{chemin.name}" in inventaire]


def ecrire_atomique(table: pd.DataFrame, destination: Path) -> None:
    """Écrit le Parquet dans un fichier temporaire, puis le renomme.

    Si le script est interrompu en cours d'écriture, l'étape suivante ne
    trouvera jamais un fichier à moitié écrit.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporaire = destination.with_suffix(destination.suffix + ".partiel")
    table.to_parquet(temporaire, index=False, compression="zstd")
    os.replace(temporaire, destination)


def main() -> int:
    fichiers = fichiers_a_nettoyer()
    if not fichiers:
        print(
            f"[ERREUR] Aucun fichier DVF dans {config.DOSSIER_BRUT / 'dvf'}. "
            "Lancez d'abord pipeline/extraction.sh.",
            file=sys.stderr,
        )
        return 1

    tables: list[pd.DataFrame] = []
    bilan_par_fichier: dict[str, dict[str, int]] = {}
    for chemin in fichiers:
        table, bilan = nettoyer_fichier(chemin)
        tables.append(table)
        bilan_par_fichier[chemin.name] = bilan
        print(
            f"[INFO] {chemin.name} : {bilan['lignes_brutes']:>7} lignes brutes "
            f"-> {len(table):>6} ventes gardées"
        )

    ventes = pd.concat(tables, ignore_index=True)
    # Une même mutation ne doit apparaître qu'une fois, même si un fichier
    # a été fourni en double.
    ventes = ventes.drop_duplicates(subset="id_mutation").reset_index(drop=True)
    if ventes.empty:
        print("[ERREUR] Aucune vente valide après nettoyage.", file=sys.stderr)
        return 1

    ecrire_atomique(ventes, config.FICHIER_VENTES)

    total: dict[str, int] = {}
    for bilan in bilan_par_fichier.values():
        for regle, nombre in bilan.items():
            total[regle] = total.get(regle, 0) + nombre
    total["ventes_finales"] = len(ventes)

    qualite = {
        "genere_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "fichiers_lus": len(fichiers),
        "seuils": {
            "surface_min_m2": config.SURFACE_MIN,
            "surface_max_m2": config.SURFACE_MAX,
            "prix_min_euros": config.PRIX_MIN,
            "prix_max_euros": config.PRIX_MAX,
            "prix_m2_min_euros": config.PRIX_M2_MIN,
            "prix_m2_max_euros": config.PRIX_M2_MAX,
        },
        "bilan_global": total,
        "bilan_par_fichier": bilan_par_fichier,
    }
    config.FICHIER_QUALITE.write_text(
        json.dumps(qualite, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(
        f"[OK] {len(ventes)} ventes écrites dans {config.FICHIER_VENTES} "
        f"({config.FICHIER_VENTES.stat().st_size / 1e6:.1f} Mo)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Page 6 : d'où viennent les données, comment elles sont traitées, où les télécharger."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

import composants
import donnees
import formats
from pipeline import contrat

# Schéma du pipeline (langage DOT, dessiné par Streamlit dans le navigateur).
SCHEMA_PIPELINE = """
digraph pipeline {
    rankdir=LR;
    bgcolor="transparent";
    node [shape=box, style="rounded,filled", fillcolor="#f1f0ec", color="#c3c2b7",
          fontname="Helvetica", fontsize=11, margin="0.18,0.10"];
    edge [fontname="Helvetica", fontsize=10, color="#898781", fontcolor="#52514e"];

    source   [label="Sources\\nDVF (data.gouv.fr)\\nAPI Géo"];
    brutes   [label="Données brutes\\ndata/raw\\nCSV compressés, GeoJSON"];
    nettoyees [label="Données nettoyées\\ndata/clean\\nParquet"];
    finales  [label="Données transformées\\ndata/final\\nParquet, GeoJSON"];
    front    [label="Dashboard\\nStreamlit", fillcolor="#cde2fb", color="#2a78d6"];

    source -> brutes     [label="Extraction\\n(Bash, curl)"];
    brutes -> nettoyees  [label="Nettoyage\\n(Python, pandas)"];
    nettoyees -> finales [label="Transformation\\n(Python, pandas)"];
    finales -> front     [label="Exposition"];
}
"""

LIBELLES_BILAN = {
    "lignes_brutes": "Lignes brutes téléchargées",
    "apres_nature_vente": "Ventes classiques (hors échanges, adjudications, ventes sur plan)",
    "locaux_distincts": "Locaux distincts (maisons, appartements, locaux professionnels)",
    "apres_vente_un_seul_logement": "Ventes portant sur un seul logement",
    "apres_valeurs_renseignees": "Prix, surface, commune et date renseignés",
    "apres_bornes_surface_prix": "Surface et prix dans les bornes",
    "apres_bornes_prix_m2": "Prix au m² dans les bornes",
    "ventes_finales": "Ventes analysées dans le dashboard",
}

LIBELLES_TABLES = {
    "prix_zone": "Indicateurs par commune et arrondissement",
    "prix_territoire": "Indicateurs par département et pour la région",
    "evolution_territoire": "Évolution mensuelle par territoire",
    "evolution_zone": "Évolution trimestrielle par commune",
    "distribution": "Répartition des ventes par tranche de prix au m²",
    "typologie": "Indicateurs par nombre de pièces et par surface",
    "zones": "Référentiel des communes et arrondissements",
    "echantillon_ventes": "Échantillon de ventes",
}

st.title("Données et méthode")
st.caption("D'où viennent les chiffres, quelles ventes sont gardées, et comment les réutiliser.")

dossier, origine = donnees.source_active()
meta = donnees.metadonnees()
date_calcul = datetime.fromisoformat(meta["genere_le"]).strftime("%d/%m/%Y à %H:%M UTC")

if origine == donnees.ORIGINE_PIPELINE:
    st.success(
        f"Le dashboard affiche les données calculées par le pipeline le {date_calcul}.",
        icon=":material/check_circle:",
    )
else:
    st.warning(
        f"Le dashboard affiche l'instantané de secours du {date_calcul}, fourni avec le code. "
        "Pour recalculer des données fraîches, lancez `./pipeline/run_pipeline.sh` "
        "(ou `./deploy.sh`, qui le fait pour vous).",
        icon=":material/info:",
    )

perimetre, volumes = meta["perimetre"], meta["volumes"]

contours_repris = volumes.get("departements_aux_contours_repris", [])
if contours_repris:
    st.info(
        "Les contours des communes n'ont pas pu être téléchargés pour : "
        + ", ".join(contours_repris)
        + ". La carte utilise les derniers contours connus ; les ventes, elles, sont à jour.",
        icon=":material/map:",
    )
colonnes = st.columns(4)
colonnes[0].metric("Ventes analysées", formats.entier(volumes["ventes"]), border=True)
colonnes[1].metric("Communes et arrondissements", formats.entier(volumes["zones"]), border=True)
colonnes[2].metric("Départements", len(perimetre["departements"]), border=True)
colonnes[3].metric(
    "Période", f"{min(perimetre['annees'])} à {max(perimetre['annees'])}", border=True
)

# --- Pipeline --------------------------------------------------------------------
st.subheader("Le parcours des données", anchor=False)
st.graphviz_chart(SCHEMA_PIPELINE)
st.markdown(
    """
- **Extraction (Bash).** Un script shell télécharge avec `curl` un fichier de ventes par
  département et par année, ainsi que les contours des communes. Il vérifie chaque fichier
  (archive intacte, colonnes attendues) et tient un inventaire avec empreinte SHA-256.
- **Nettoyage (Python).** Seules les ventes d'un seul appartement ou d'une seule maison sont
  gardées, puis les valeurs aberrantes sont écartées.
- **Transformation (Python).** Tous les indicateurs affichés sont calculés à l'avance, pour
  chaque combinaison de territoire, de type de bien et de période.
- **Exposition (Streamlit).** Le dashboard ne lit que ces petits fichiers : il démarre vite
  et consomme peu de mémoire.
"""
)

# --- Bilan du nettoyage ----------------------------------------------------------
st.subheader("Ce que le nettoyage garde et écarte", anchor=False)
bilan = meta.get("bilan_nettoyage", {})
if bilan:
    lignes = [
        {"Étape": LIBELLES_BILAN.get(cle, cle), "Lignes restantes": valeur}
        for cle, valeur in bilan.items()
        if cle in LIBELLES_BILAN
    ]
    tableau = pd.DataFrame(lignes)
    tableau["Part des lignes brutes"] = (
        tableau["Lignes restantes"] / tableau["Lignes restantes"].iloc[0] * 100
    ).round(1)
    st.dataframe(
        tableau,
        hide_index=True,
        column_config={
            "Lignes restantes": st.column_config.NumberColumn(format="localized"),
            "Part des lignes brutes": st.column_config.ProgressColumn(
                format="%.1f %%", min_value=0, max_value=100
            ),
        },
    )
    st.caption(
        "Le fichier brut compte une ligne par local et par parcelle, et non une ligne par vente : "
        "une maison vendue avec trois parcelles de terrain y occupe trois lignes. "
        "C'est la principale raison de l'écart entre lignes brutes et ventes analysées."
    )

seuils = meta.get("seuils", {})
if seuils:
    st.markdown(
        f"""
**Bornes appliquées.** Surface entre {formats.surface(seuils["surface_min_m2"])} et
{formats.surface(seuils["surface_max_m2"])} ; prix entre {formats.euros(seuils["prix_min_euros"])}
et {formats.euros(seuils["prix_max_euros"])} ; prix au m² entre
{formats.euros_m2(seuils["prix_m2_min_euros"])} et {formats.euros_m2(seuils["prix_m2_max_euros"])}.
"""
    )

with st.expander("Définitions et limites"):
    st.markdown(
        """
- **Prix médian.** La moitié des ventes se sont conclues en dessous, l'autre moitié au-dessus.
  Contrairement à la moyenne, la médiane n'est pas tirée vers le haut par quelques biens
  d'exception.
- **Quartiles.** Un quart des ventes sont sous le 1er quartile, un quart au-dessus du 3e.
- **Variation des prix.** Sur la vue d'ensemble, elle est calculée à répartition constante des
  ventes entre départements et types de bien. Sans cela, la médiane régionale pourrait monter
  alors que les prix baissent partout, simplement parce que Paris pèse plus dans les ventes.
- **Prix au m².** Prix de vente divisé par la surface réelle bâtie déclarée (et non la surface
  Carrez).
- **Zone.** Une commune, ou un arrondissement pour Paris.
- **Seuil de ventes.** Les classements ignorent les zones comptant trop peu de ventes, dont la
  médiane changerait du tout au tout avec une vente de plus.
- **Ce que les données ne disent pas.** L'état du bien, l'étage, la présence d'un extérieur ou
  d'un parking ne figurent pas dans DVF. Les ventes sur plan (logements neufs) sont exclues.
- **Délai de publication.** L'administration publie les ventes avec plusieurs mois de retard,
  deux fois par an : les mois les plus récents sont incomplets.
"""
    )

# --- Sources ---------------------------------------------------------------------
st.subheader("Sources", anchor=False)
st.markdown(
    f"""
- [Demandes de valeurs foncières géolocalisées](https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/)
  (Direction générale des finances publiques, Etalab) : les ventes.
- [API Géo](https://geo.api.gouv.fr) : les contours et la population des communes.
- Licence des données : {meta.get("licence", "Licence Ouverte 2.0")}.
"""
)

# --- Téléchargements -------------------------------------------------------------
st.subheader("Télécharger les données calculées", anchor=False)
nom_table = st.selectbox(
    "Table",
    options=[nom for nom in LIBELLES_TABLES if nom in contrat.TABLES],
    format_func=lambda nom: LIBELLES_TABLES[nom],
)
table = donnees.table(nom_table)
st.caption(f"{formats.entier(len(table))} lignes, {len(table.columns)} colonnes. Aperçu :")
st.dataframe(table.head(200), hide_index=True, height=260)
composants.telechargement_csv(table, f"{nom_table}.csv", "Télécharger la table complète en CSV")

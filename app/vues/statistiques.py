"""Page 5 : la répartition des prix et l'effet de la taille du logement."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import composants
import donnees
import formats
import graphiques
from pipeline import config

filtres = composants.en_tete(
    "Statistiques",
    "Au-delà du prix médian : comment les prix se répartissent, et ce que changent "
    "la surface et le nombre de pièces.",
)

indicateurs = donnees.indicateurs_territoire(
    filtres.code_territoire, filtres.type_bien, filtres.periode
)
if indicateurs is None:
    composants.aucune_donnee(filtres)
    st.stop()

couleur = graphiques.COULEURS_TYPE.get(filtres.type_bien, graphiques.BLEU)
if filtres.type_bien == config.LIBELLE_TOUS_TYPES:
    couleur = graphiques.BLEU

# --- Répartition des prix au m² --------------------------------------------------
st.subheader("Répartition des prix au m²", anchor=False)

colonnes = st.columns(3)
colonnes[0].metric(
    "1er quartile",
    formats.euros_m2(indicateurs["prix_m2_q1"]),
    border=True,
    help="Un quart des ventes se sont conclues en dessous de ce prix.",
)
colonnes[1].metric(
    "Médiane",
    formats.euros_m2(indicateurs["prix_m2_median"]),
    border=True,
    help="La moitié des ventes en dessous, l'autre moitié au-dessus.",
)
colonnes[2].metric(
    "3e quartile",
    formats.euros_m2(indicateurs["prix_m2_q3"]),
    border=True,
    help="Un quart des ventes se sont conclues au-dessus de ce prix.",
)

distribution = donnees.table("distribution")
distribution = distribution[
    (distribution["code_territoire"] == filtres.code_territoire)
    & (distribution["type_bien"] == filtres.type_bien)
    & (distribution["periode"] == filtres.periode)
].sort_values("tranche_prix_m2")
largeur = donnees.metadonnees().get("largeur_tranche_prix_m2", config.LARGEUR_TRANCHE_PRIX_M2)
st.plotly_chart(
    graphiques.histogramme(distribution, largeur, indicateurs["prix_m2_median"], couleur),
    config=graphiques.CONFIG_PLOTLY,
)
st.caption(
    f"Chaque barre compte les ventes d'une tranche de {largeur} €/m². "
    "La moitié des ventes se situent entre le 1er et le 3e quartile."
)

# --- Effet de la taille du logement ----------------------------------------------
st.subheader("Prix médian au m² selon la taille du logement", anchor=False)

typologie = donnees.table("typologie")
typologie = typologie[
    (typologie["code_territoire"] == filtres.code_territoire)
    & (typologie["type_bien"] == filtres.type_bien)
    & (typologie["periode"] == filtres.periode)
]


def graphique_typologie(dimension: str, ordre: list[str]) -> None:
    table = typologie[typologie["dimension"] == dimension].copy()
    table["modalite"] = pd.Categorical(table["modalite"], categories=ordre, ordered=True)
    table = table.dropna(subset=["modalite"]).sort_values("modalite")
    table["modalite"] = table["modalite"].astype(str)
    table["texte_ventes"] = table["nb_ventes"].map(formats.entier)
    table["texte_prix"] = table["prix_median"].map(formats.euros)
    st.plotly_chart(
        graphiques.barres_horizontales(
            table,
            "modalite",
            "prix_m2_median",
            couleur=couleur,
            donnees_survol={"texte_ventes": "Ventes", "texte_prix": "Prix médian d'un bien"},
        ),
        config=graphiques.CONFIG_PLOTLY,
    )


gauche, droite = st.columns(2, gap="large")
with gauche:
    st.markdown("**Selon le nombre de pièces**")
    graphique_typologie("Nombre de pièces", config.CLASSES_PIECES)
with droite:
    st.markdown("**Selon la surface**")
    graphique_typologie("Surface", config.CLASSES_SURFACE)
st.caption(
    "Les petites surfaces se vendent plus cher au mètre carré : le prix total est plus "
    "accessible, et elles se concentrent dans les secteurs les plus recherchés."
)

# --- Dispersion par département --------------------------------------------------
st.subheader("Niveau et dispersion des prix par département", anchor=False)

par_departement = donnees.table("prix_territoire")
par_departement = par_departement[
    (par_departement["type_bien"] == filtres.type_bien)
    & (par_departement["periode"] == filtres.periode)
    & (par_departement["code_territoire"] != config.CODE_REGION)
].merge(donnees.territoires(), on="code_territoire")
par_departement = par_departement.sort_values("prix_m2_median", ascending=False)
par_departement["libelle"] = (
    par_departement["nom_territoire"] + " (" + par_departement["code_territoire"] + ")"
)
st.plotly_chart(
    graphiques.intervalles(par_departement, "libelle", couleur),
    config=graphiques.CONFIG_PLOTLY,
)
st.caption(
    "Le point marque le prix médian ; le trait va du 1er au 3e quartile et contient "
    "la moitié des ventes. Un trait long signale un marché très hétérogène."
)

# --- Prix selon la surface -------------------------------------------------------
st.subheader("Prix de vente selon la surface", anchor=False)

echantillon = donnees.table("echantillon_ventes")
if not filtres.est_regional:
    echantillon = echantillon[echantillon["code_departement"] == filtres.code_territoire]
if filtres.type_bien != config.LIBELLE_TOUS_TYPES:
    echantillon = echantillon[echantillon["type_bien"] == filtres.type_bien]
if filtres.periode != config.LIBELLE_TOUTE_PERIODE:
    echantillon = echantillon[echantillon["annee"] == int(filtres.periode)]

if echantillon.empty:
    st.info("Aucune vente de l'échantillon ne correspond à cette sélection.")
else:
    figure = graphiques.nuage(echantillon)
    # Les axes s'arrêtent au 99e centile : quelques biens d'exception
    # tasseraient sinon tous les autres points dans un coin.
    figure.update_xaxes(range=[0, echantillon["surface"].quantile(0.99)])
    figure.update_yaxes(range=[0, echantillon["valeur_fonciere"].quantile(0.99)])
    st.plotly_chart(figure, config=graphiques.CONFIG_PLOTLY)
    st.caption(
        f"{formats.entier(len(echantillon))} ventes tirées au hasard parmi "
        f"{formats.entier(indicateurs['nb_ventes'])} : assez pour voir la forme du nuage "
        "sans ralentir l'affichage. Les 1 % de biens les plus grands ou les plus chers "
        "sortent du cadre."
    )

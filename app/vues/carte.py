"""Page 2 : la carte interactive des prix par commune et par arrondissement."""

from __future__ import annotations

import streamlit as st

import composants
import donnees
import formats
import graphiques
from pipeline import config

# Indicateur affiché -> (colonne, titre de la légende, suffixe des valeurs)
INDICATEURS = {
    "Prix médian au m²": ("prix_m2_median", "Prix médian au m²", " €"),
    "Prix médian d'un bien": ("prix_median", "Prix médian d'un bien", " €"),
    "Nombre de ventes": ("nb_ventes", "Nombre de ventes", ""),
}

# Niveau de zoom de départ selon l'étendue du territoire.
ZOOMS = {config.CODE_REGION: 7.7, "75": 10.9, "92": 10.2, "93": 10.2, "94": 10.2}
ZOOM_GRANDE_COURONNE = 8.6

filtres = composants.en_tete(
    "Carte des prix",
    "Chaque commune (ou arrondissement de Paris) est colorée selon l'indicateur choisi. "
    "Survolez une zone pour lire ses chiffres.",
)

gauche, droite = st.columns([2, 3])
choix = gauche.selectbox("Indicateur", options=list(INDICATEURS))
seuil = droite.slider(
    "Nombre minimal de ventes pour afficher une zone",
    min_value=1,
    max_value=100,
    value=10,
    help="Avec très peu de ventes, le prix médian d'une zone ne veut pas dire grand-chose.",
)
colonne, titre_legende, suffixe = INDICATEURS[choix]

gauche, droite = st.columns([2, 3])
budget = gauche.number_input(
    "Mon budget (€)",
    min_value=10_000,
    value=None,
    step=10_000,
    placeholder="Facultatif, par exemple 320000",
    help="Seules les zones à votre portée restent sur la carte : celles où un logement de la "
    "surface souhaitée, au prix médian au m², ne dépasse pas ce budget (hors frais de notaire).",
)
surface = droite.number_input(
    "Surface souhaitée (m²)",
    min_value=int(config.SURFACE_MIN),
    max_value=int(config.SURFACE_MAX),
    value=45,
    step=5,
)

zones = donnees.prix_zones(filtres.code_territoire, filtres.type_bien, filtres.periode)
if zones.empty:
    composants.aucune_donnee(filtres)
    st.stop()

affichees = zones[zones["a_un_contour"] & (zones["nb_ventes"] >= seuil)].copy()
if affichees.empty:
    st.info("Aucune zone n'atteint ce nombre de ventes : baissez le seuil.")
    st.stop()

if budget is not None:
    plafond = budget / surface
    total = len(affichees)
    affichees = affichees[affichees["prix_m2_median"] <= plafond]
    recherche = f"{formats.surface(surface)} pour {formats.euros(budget)}"
    if affichees.empty:
        st.info(
            f"Aucune zone à votre portée : {recherche}, soit {formats.euros_m2(plafond)} au plus. "
            "Augmentez le budget, réduisez la surface ou élargissez le territoire."
        )
        st.stop()
    st.success(
        f"**{formats.entier(len(affichees))} zones sur {formats.entier(total)} à votre portée** : "
        f"{recherche}, soit un prix médian d'au plus {formats.euros_m2(plafond)}.",
        icon=":material/savings:",
    )

affichees["texte_prix_m2"] = affichees["prix_m2_median"].map(formats.euros_m2)
affichees["texte_ventes"] = affichees["nb_ventes"].map(formats.entier)
affichees["texte_prix"] = affichees["prix_median"].map(formats.euros)
affichees["texte_surface"] = affichees["surface_mediane"].map(formats.surface)

# La carte est centrée sur les zones du territoire choisi.
referentiel = donnees.table("zones")
referentiel = referentiel[referentiel["code_zone"].isin(affichees["code_zone"])]
centre = {"lat": referentiel["latitude"].mean(), "lon": referentiel["longitude"].mean()}

st.plotly_chart(
    graphiques.carte_zones(
        affichees,
        donnees.contours(filtres.code_territoire),
        colonne,
        titre_legende,
        suffixe,
        centre,
        ZOOMS.get(filtres.code_territoire, ZOOM_GRANDE_COURONNE),
    ),
    config={"scrollZoom": True, "displayModeBar": False},
)

masquees = int((zones["nb_ventes"] < seuil).sum())
sans_contour = int((~zones["a_un_contour"] & (zones["nb_ventes"] >= seuil)).sum())
legende = f"{formats.entier(len(affichees))} zones affichées"
if masquees:
    legende += f" · {formats.entier(masquees)} masquées (moins de {seuil} ventes)"
if sans_contour:
    legende += f" · {sans_contour} sans contour connu (communes fusionnées)"
st.caption(
    legende + ". L'échelle de couleur couvre 90 % des zones : les valeurs extrêmes "
    "prennent la teinte la plus claire ou la plus foncée."
)

with st.expander("Voir les données de la carte sous forme de tableau"):
    tableau = affichees[
        [
            "nom_zone",
            "nom_departement",
            "prix_m2_median",
            "prix_median",
            "surface_mediane",
            "nb_ventes",
        ]
    ].sort_values(colonne, ascending=False)
    st.dataframe(
        tableau,
        hide_index=True,
        column_config={
            "nom_zone": "Zone",
            "nom_departement": "Département",
            "prix_m2_median": st.column_config.NumberColumn("Prix médian au m²", format="%d €"),
            "prix_median": st.column_config.NumberColumn("Prix médian d'un bien", format="%d €"),
            "surface_mediane": st.column_config.NumberColumn("Surface médiane", format="%d m²"),
            "nb_ventes": st.column_config.NumberColumn("Ventes", format="%d"),
        },
    )
    composants.telechargement_csv(tableau, "carte_prix_zones.csv")

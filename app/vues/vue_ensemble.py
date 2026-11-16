"""Page 1 : les chiffres clés du marché pour la sélection courante."""

from __future__ import annotations

import streamlit as st

import composants
import donnees
import formats
import graphiques
from pipeline import config


def comparaison(filtres: composants.Filtres, prix_actuel: float) -> str | None:
    """Phrase de comparaison affichée sous le prix médian au m².

    Pour une année : variation par rapport à l'année précédente.
    Pour toute la période : variation entre la première et la dernière année.
    """
    annees = sorted(str(annee) for annee in donnees.metadonnees()["perimetre"]["annees"])
    if filtres.periode == config.LIBELLE_TOUTE_PERIODE:
        if len(annees) < 2:
            return None
        debut = donnees.indicateurs_territoire(
            filtres.code_territoire, filtres.type_bien, annees[0]
        )
        fin = donnees.indicateurs_territoire(filtres.code_territoire, filtres.type_bien, annees[-1])
        if debut is None or fin is None:
            return None
        variation = fin["prix_m2_median"] / debut["prix_m2_median"] - 1
        return f"{formats.pourcentage(variation)} entre {annees[0]} et {annees[-1]}"

    precedente = str(int(filtres.periode) - 1)
    reference = donnees.indicateurs_territoire(
        filtres.code_territoire, filtres.type_bien, precedente
    )
    if reference is None:
        return None
    variation = prix_actuel / reference["prix_m2_median"] - 1
    return f"{formats.pourcentage(variation)} par rapport à {precedente}"


def carte_zone(titre: str, zone) -> None:
    """Encadré présentant une zone remarquable (la plus chère ou la moins chère)."""
    with st.container(border=True):
        st.caption(titre)
        st.subheader(f"{zone['nom_zone']} ({zone['code_departement']})", anchor=False)
        st.markdown(
            f"**{formats.euros_m2(zone['prix_m2_median'])}** de prix médian · "
            f"{formats.entier(zone['nb_ventes'])} ventes · "
            f"bien médian à {formats.euros(zone['prix_median'])}"
        )


filtres = composants.en_tete(
    "Vue d'ensemble",
    "Les chiffres clés des ventes de logements en Île-de-France, "
    "pour situer un budget d'achat en un coup d'œil.",
)

indicateurs = donnees.indicateurs_territoire(
    filtres.code_territoire, filtres.type_bien, filtres.periode
)
if indicateurs is None:
    composants.aucune_donnee(filtres)
    st.stop()

# --- Chiffres clés ---------------------------------------------------------------
colonnes = st.columns(4)
colonnes[0].metric(
    "Prix médian au m²",
    formats.euros_m2(indicateurs["prix_m2_median"]),
    delta=comparaison(filtres, indicateurs["prix_m2_median"]),
    delta_color="off",  # une hausse n'est ni bonne ni mauvaise en soi
    border=True,
    help="La moitié des ventes se sont conclues en dessous de ce prix, l'autre moitié au-dessus.",
)
colonnes[1].metric("Ventes analysées", formats.entier(indicateurs["nb_ventes"]), border=True)
colonnes[2].metric("Prix médian d'un bien", formats.euros(indicateurs["prix_median"]), border=True)
colonnes[3].metric("Surface médiane", formats.surface(indicateurs["surface_mediane"]), border=True)

# --- Zones la plus chère et la moins chère ---------------------------------------
zones = donnees.prix_zones(filtres.code_territoire, filtres.type_bien, filtres.periode)
zones = zones[zones["nb_ventes"] >= donnees.SEUIL_VENTES_DEFAUT].sort_values("prix_m2_median")

if len(zones) >= 2:
    moins_chere, plus_chere = zones.iloc[0], zones.iloc[-1]
    gauche, droite = st.columns(2)
    with gauche:
        carte_zone("Zone la plus chère", plus_chere)
    with droite:
        carte_zone("Zone la moins chère", moins_chere)
    rapport = plus_chere["prix_m2_median"] / moins_chere["prix_m2_median"]
    st.caption(
        f"Le mètre carré coûte {str(round(rapport, 1)).replace('.', ',')} fois plus cher "
        f"dans la première que dans la seconde. Classement limité aux "
        f"{formats.entier(len(zones))} zones comptant au moins "
        f"{donnees.SEUIL_VENTES_DEFAUT} ventes : en dessous, une médiane n'est pas fiable."
    )
else:
    st.info(
        f"Moins de deux zones atteignent {donnees.SEUIL_VENTES_DEFAUT} ventes pour "
        "cette sélection : pas de classement fiable."
    )

# --- Évolution et comparaison entre départements ---------------------------------
gauche, droite = st.columns([3, 2], gap="large")

with gauche:
    st.subheader("Évolution du prix médian au m²", anchor=False)
    evolution = donnees.table("evolution_territoire")
    evolution = evolution[evolution["code_territoire"] == filtres.code_territoire]
    evolution = evolution.sort_values(["type_bien", "mois"])
    evolution["tendance"] = donnees.lisser(evolution, ["type_bien"], "prix_m2_median")
    if filtres.type_bien == config.LIBELLE_TOUS_TYPES:
        series = {
            type_bien: graphiques.COULEURS_TYPE[type_bien]
            for type_bien in ("Appartement", "Maison")
        }
    else:
        series = {filtres.type_bien: graphiques.COULEURS_TYPE[filtres.type_bien]}
    st.plotly_chart(
        graphiques.courbes(evolution, "mois", "tendance", "type_bien", series),
        config=graphiques.CONFIG_PLOTLY,
    )
    st.caption(
        f"{filtres.nom_territoire}, moyenne glissante sur 3 mois des médianes mensuelles, "
        "sur toute la période disponible (le filtre de période ne s'applique pas à cette courbe)."
    )

with droite:
    st.subheader("Prix médian au m² par département", anchor=False)
    prix = donnees.table("prix_territoire")
    prix = prix[
        (prix["type_bien"] == filtres.type_bien)
        & (prix["periode"] == filtres.periode)
        & (prix["code_territoire"] != config.CODE_REGION)
    ].merge(donnees.territoires(), on="code_territoire")
    prix = prix.sort_values("prix_m2_median", ascending=False)
    prix["libelle"] = prix["nom_territoire"] + " (" + prix["code_territoire"] + ")"
    prix["texte_ventes"] = prix["nb_ventes"].map(formats.entier)
    st.plotly_chart(
        graphiques.barres_horizontales(
            prix, "libelle", "prix_m2_median", donnees_survol={"texte_ventes": "Ventes"}
        ),
        config=graphiques.CONFIG_PLOTLY,
    )

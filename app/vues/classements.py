"""Page 3 : les zones les plus chères, les moins chères, et celles qui bougent le plus."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import composants
import donnees
import formats
import graphiques

filtres = composants.en_tete(
    "Classements",
    "Où le mètre carré est-il le plus cher, le moins cher, et où les prix ont-ils le plus changé ?",
)

gauche, droite = st.columns(2)
nombre = gauche.slider("Nombre de zones par classement", 5, 20, 10)
seuil = droite.slider(
    "Nombre minimal de ventes pour classer une zone",
    min_value=10,
    max_value=200,
    value=donnees.SEUIL_VENTES_DEFAUT,
    step=10,
    help="Une médiane calculée sur quelques ventes varie beaucoup d'une vente à l'autre.",
)

onglet_prix, onglet_variation = st.tabs(["Niveau des prix", "Variation des prix"])

# --- Onglet 1 : niveau des prix --------------------------------------------------
with onglet_prix:
    zones = donnees.prix_zones(filtres.code_territoire, filtres.type_bien, filtres.periode)
    zones = zones[zones["nb_ventes"] >= seuil].sort_values("prix_m2_median", ascending=False)

    if zones.empty:
        st.info("Aucune zone n'atteint ce nombre de ventes : baissez le seuil.")
    else:
        zones["libelle"] = zones["nom_zone"] + " (" + zones["code_departement"] + ")"
        zones["texte_ventes"] = zones["nb_ventes"].map(formats.entier)
        zones["rang"] = range(1, len(zones) + 1)
        survol = {"texte_ventes": "Ventes"}

        gauche, droite = st.columns(2, gap="large")
        with gauche:
            st.subheader("Les plus chères", anchor=False)
            st.plotly_chart(
                graphiques.barres_horizontales(
                    zones.head(nombre), "libelle", "prix_m2_median", donnees_survol=survol
                ),
                config=graphiques.CONFIG_PLOTLY,
            )
        with droite:
            st.subheader("Les moins chères", anchor=False)
            st.plotly_chart(
                graphiques.barres_horizontales(
                    zones.tail(nombre).iloc[::-1],
                    "libelle",
                    "prix_m2_median",
                    donnees_survol=survol,
                ),
                config=graphiques.CONFIG_PLOTLY,
            )

        st.subheader(f"Classement complet ({formats.entier(len(zones))} zones)", anchor=False)
        tableau = zones[
            [
                "rang",
                "nom_zone",
                "nom_departement",
                "prix_m2_median",
                "prix_m2_q1",
                "prix_m2_q3",
                "prix_median",
                "surface_mediane",
                "nb_ventes",
            ]
        ]
        st.dataframe(
            tableau,
            hide_index=True,
            height=420,
            column_config={
                "rang": st.column_config.NumberColumn("Rang", width="small"),
                "nom_zone": "Zone",
                "nom_departement": "Département",
                "prix_m2_median": st.column_config.NumberColumn("Prix médian au m²", format="%d €"),
                "prix_m2_q1": st.column_config.NumberColumn(
                    "1er quartile", format="%d €", help="Un quart des ventes sont en dessous."
                ),
                "prix_m2_q3": st.column_config.NumberColumn(
                    "3e quartile", format="%d €", help="Un quart des ventes sont au-dessus."
                ),
                "prix_median": st.column_config.NumberColumn(
                    "Prix médian d'un bien", format="%d €"
                ),
                "surface_mediane": st.column_config.NumberColumn("Surface médiane", format="%d m²"),
                "nb_ventes": st.column_config.NumberColumn("Ventes", format="%d"),
            },
        )
        composants.telechargement_csv(tableau, "classement_zones.csv")

# --- Onglet 2 : variation des prix -----------------------------------------------
with onglet_variation:
    variation = donnees.variation_zones(filtres.code_territoire, filtres.type_bien)
    if variation.empty:
        st.info("Il faut au moins deux années de données pour calculer une variation.")
    else:
        annee_debut = variation.attrs["annee_debut"]
        annee_fin = variation.attrs["annee_fin"]
        # Le seuil s'applique aux deux années : sinon la variation compare
        # une médiane solide à une médiane fragile.
        variation = variation[
            (variation["nb_ventes_debut"] >= seuil) & (variation["nb_ventes_fin"] >= seuil)
        ].sort_values("variation", ascending=False)

        st.caption(
            f"Variation du prix médian au m² entre {annee_debut} et {annee_fin}, pour les zones "
            f"comptant au moins {seuil} ventes chacune de ces deux années. "
            "Le filtre de période ne s'applique pas à cet onglet."
        )
        if variation.empty:
            st.info("Aucune zone n'atteint ce nombre de ventes les deux années : baissez le seuil.")
        else:
            variation["libelle"] = (
                variation["nom_zone"] + " (" + variation["code_departement"] + ")"
            )
            variation["texte_debut"] = variation["prix_m2_median_debut"].map(formats.euros_m2)
            variation["texte_fin"] = variation["prix_m2_median_fin"].map(formats.euros_m2)
            survol = {"texte_debut": annee_debut, "texte_fin": annee_fin}

            def classement(titre: str, lignes: pd.DataFrame, si_vide: str) -> None:
                st.subheader(titre, anchor=False)
                if lignes.empty:
                    st.info(si_vide)
                    return
                st.plotly_chart(
                    graphiques.barres_horizontales(
                        lignes.head(nombre),
                        "libelle",
                        "variation",
                        format_valeur=formats.pourcentage,
                        donnees_survol=survol,
                    ),
                    config=graphiques.CONFIG_PLOTLY,
                )

            # Une zone en baisse ne figure jamais parmi les hausses, même
            # quand tous les prix du territoire reculent (et inversement).
            gauche, droite = st.columns(2, gap="large")
            with gauche:
                classement(
                    "Les plus fortes hausses",
                    variation[variation["variation"] > 0],
                    f"Aucune zone en hausse entre {annee_debut} et {annee_fin}.",
                )
            with droite:
                classement(
                    "Les plus fortes baisses",
                    variation[variation["variation"] < 0].iloc[::-1],
                    f"Aucune zone en baisse entre {annee_debut} et {annee_fin}.",
                )

            tableau = variation[
                [
                    "nom_zone",
                    "nom_departement",
                    "prix_m2_median_debut",
                    "prix_m2_median_fin",
                    "variation",
                    "nb_ventes_debut",
                    "nb_ventes_fin",
                ]
            ].assign(variation=lambda table: (table["variation"] * 100).round(1))
            with st.expander("Voir toutes les variations sous forme de tableau"):
                st.dataframe(
                    tableau,
                    hide_index=True,
                    column_config={
                        "nom_zone": "Zone",
                        "nom_departement": "Département",
                        "prix_m2_median_debut": st.column_config.NumberColumn(
                            f"Prix médian au m² en {annee_debut}", format="%d €"
                        ),
                        "prix_m2_median_fin": st.column_config.NumberColumn(
                            f"Prix médian au m² en {annee_fin}", format="%d €"
                        ),
                        "variation": st.column_config.NumberColumn("Variation", format="%.1f %%"),
                        "nb_ventes_debut": st.column_config.NumberColumn(
                            f"Ventes en {annee_debut}", format="%d"
                        ),
                        "nb_ventes_fin": st.column_config.NumberColumn(
                            f"Ventes en {annee_fin}", format="%d"
                        ),
                    },
                )
                composants.telechargement_csv(tableau, "variation_zones.csv")

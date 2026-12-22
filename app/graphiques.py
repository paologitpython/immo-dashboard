"""Graphiques Plotly du dashboard.

Règles de lecture appliquées partout :
  - une couleur désigne toujours la même chose (appartement en bleu, maison
    en orange, chaque département garde sa couleur d'une page à l'autre) ;
  - une grandeur continue (le prix sur la carte) utilise une seule teinte,
    du clair au foncé ;
  - un seul axe vertical par graphique, jamais deux échelles superposées.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

import formats

BLEU = "#2a78d6"
ORANGE = "#eb6834"
GRIS = "#898781"

COULEURS_TYPE = {"Appartement": BLEU, "Maison": ORANGE, "Tous": GRIS}

# Une couleur fixe par territoire : elle ne change pas quand on en retire un.
COULEURS_TERRITOIRE = {
    "IDF": GRIS,
    "75": "#2a78d6",
    "92": "#eb6834",
    "93": "#1baf7a",
    "94": "#eda100",
    "77": "#e87ba4",
    "78": "#008300",
    "91": "#6250d6",
    "95": "#e34948",
}

# Quatre couleurs au plus pour comparer des communes choisies librement.
COULEURS_SELECTION = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6"]

RAMPE_BLEUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

CONFIG_PLOTLY = {"displayModeBar": False, "locale": "fr"}

# Les axes écrivent « 10 000 » et non « 10k », peu lisible pour le grand public.
FORMAT_ENTIER = ",.0f"


def habiller(figure: go.Figure, hauteur: int = 360) -> go.Figure:
    """Applique la mise en page commune à tous les graphiques."""
    figure.update_layout(
        height=hauteur,
        margin={"l": 0, "r": 10, "t": 30, "b": 0},
        separators=", ",  # virgule décimale, espace pour les milliers
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0, "title": None},
        hoverlabel={"namelength": -1},
        xaxis_title=None,
        yaxis_title=None,
    )
    return figure


def courbes(
    donnees: pd.DataFrame,
    colonne_x: str,
    colonne_y: str,
    colonne_serie: str,
    couleurs: dict[str, str],
    libelles: dict[str, str] | None = None,
    unite: str = " €/m²",
    hauteur: int = 380,
) -> go.Figure:
    """Une courbe par série, avec une infobulle commune à toutes les séries."""
    figure = go.Figure()
    for serie in couleurs:
        morceau = donnees[donnees[colonne_serie] == serie]
        if morceau.empty:
            continue
        nom = (libelles or {}).get(serie, serie)
        figure.add_trace(
            go.Scatter(
                x=morceau[colonne_x],
                y=morceau[colonne_y],
                name=nom,
                mode="lines",
                line={"color": couleurs[serie], "width": 2},
                hovertemplate="%{y:,.0f}" + unite + "<extra>" + nom + "</extra>",
            )
        )
    figure.update_layout(hovermode="x unified")
    figure.update_yaxes(ticksuffix=unite, tickformat=FORMAT_ENTIER)
    return habiller(figure, hauteur)


def barres_horizontales(
    donnees: pd.DataFrame,
    colonne_libelle: str,
    colonne_valeur: str,
    couleur: str = BLEU,
    format_valeur=formats.euros_m2,
    hauteur: int | None = None,
    donnees_survol: dict[str, str] | None = None,
) -> go.Figure:
    """Barres horizontales triées, avec la valeur écrite au bout de chaque barre."""
    textes = [format_valeur(valeur) for valeur in donnees[colonne_valeur]]
    survol = "<b>%{y}</b><br>%{text}"
    personnalise = None
    if donnees_survol:
        personnalise = donnees[list(donnees_survol)].to_numpy()
        for position, libelle in enumerate(donnees_survol.values()):
            survol += f"<br>{libelle} : %{{customdata[{position}]}}"
    figure = go.Figure(
        go.Bar(
            x=donnees[colonne_valeur],
            y=donnees[colonne_libelle],
            orientation="h",
            marker={"color": couleur, "cornerradius": 4},
            text=textes,
            textposition="outside",
            cliponaxis=False,
            customdata=personnalise,
            hovertemplate=survol + "<extra></extra>",
        )
    )
    figure.update_yaxes(autorange="reversed", ticks="")
    figure.update_xaxes(showticklabels=False, showgrid=False, zeroline=False)
    figure.update_layout(bargap=0.25, uniformtext={"minsize": 11, "mode": "show"})
    figure = habiller(figure, hauteur or max(220, 30 * len(donnees) + 50))
    if not donnees.empty and (donnees[colonne_valeur] < 0).all():
        # Barres vers la gauche : l'axe s'allonge pour que la valeur, écrite
        # au bout de la barre, ne recouvre pas le nom de la zone.
        figure.update_xaxes(range=[donnees[colonne_valeur].min() * 1.3, 0])
    else:
        # La marge droite laisse la place à la valeur écrite après la barre.
        figure.update_layout(margin={"r": 90})
    return figure


def carte_zones(
    donnees: pd.DataFrame,
    contours: dict,
    colonne_valeur: str,
    titre_legende: str,
    suffixe: str,
    centre: dict[str, float],
    zoom: float,
) -> go.Figure:
    """Carte des zones colorées selon un indicateur (une teinte, clair -> foncé).

    L'échelle de couleur s'arrête aux 5e et 95e centiles : sans cela, les
    quelques zones très chères écraseraient les nuances de toutes les autres.
    """
    valeurs = donnees[colonne_valeur]
    borne_basse, borne_haute = valeurs.quantile(0.05), valeurs.quantile(0.95)
    if borne_basse == borne_haute:
        borne_basse, borne_haute = valeurs.min(), valeurs.max()

    figure = go.Figure(
        go.Choroplethmap(
            geojson=contours,
            locations=donnees["code_zone"],
            featureidkey="id",
            z=valeurs,
            zmin=borne_basse,
            zmax=borne_haute,
            colorscale=[
                [position / (len(RAMPE_BLEUE) - 1), couleur]
                for position, couleur in enumerate(RAMPE_BLEUE)
            ],
            marker={"opacity": 0.82, "line": {"width": 0.4, "color": "#ffffff"}},
            colorbar={
                "title": {"text": titre_legende, "side": "top"},
                "ticksuffix": suffixe,
                "thickness": 12,
                "len": 0.6,
                "x": 0.01,
                "xanchor": "left",
                "y": 0.98,
                "yanchor": "top",
                "bgcolor": "rgba(252,252,251,0.85)",
                "tickfont": {"color": "#0b0b0b"},
            },
            customdata=donnees[
                ["nom_zone", "texte_prix_m2", "texte_ventes", "texte_prix", "texte_surface"]
            ].to_numpy(),
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Prix médian au m² : %{customdata[1]}<br>"
                "Ventes : %{customdata[2]}<br>"
                "Prix médian d'un bien : %{customdata[3]}<br>"
                "Surface médiane : %{customdata[4]}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        map={"style": "carto-positron", "center": centre, "zoom": zoom},
        height=620,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        separators=", ",
    )
    return figure


def histogramme(
    donnees: pd.DataFrame,
    largeur_tranche: int,
    mediane: float | None,
    couleur: str = BLEU,
) -> go.Figure:
    """Répartition des ventes par tranche de prix au m², avec la médiane."""
    figure = go.Figure(
        go.Bar(
            x=donnees["tranche_prix_m2"] + largeur_tranche / 2,
            y=donnees["nb_ventes"],
            width=largeur_tranche * 0.92,
            marker={"color": couleur},
            customdata=donnees[["tranche_prix_m2"]].assign(
                fin=donnees["tranche_prix_m2"] + largeur_tranche
            ),
            hovertemplate=(
                "De %{customdata[0]:,.0f} à %{customdata[1]:,.0f} €/m²<br>"
                "%{y:,.0f} ventes<extra></extra>"
            ),
        )
    )
    if mediane is not None and not pd.isna(mediane):
        figure.add_vline(
            x=mediane,
            line={"color": "#0b0b0b", "width": 1.5, "dash": "dot"},
            annotation_text=f"Médiane : {formats.euros_m2(mediane)}",
            annotation_position="top right",
        )
    figure.update_xaxes(ticksuffix=" €/m²", tickformat=FORMAT_ENTIER)
    figure.update_yaxes(tickformat=FORMAT_ENTIER)
    return habiller(figure, 360)


def intervalles(
    donnees: pd.DataFrame,
    colonne_libelle: str,
    couleur: str = BLEU,
) -> go.Figure:
    """Pour chaque ligne : un trait du 1er au 3e quartile et un point à la médiane.

    Montre à la fois le niveau des prix et leur dispersion.
    """
    figure = go.Figure()
    for _, ligne in donnees.iterrows():
        figure.add_trace(
            go.Scatter(
                x=[ligne["prix_m2_q1"], ligne["prix_m2_q3"]],
                y=[ligne[colonne_libelle]] * 2,
                mode="lines",
                line={"color": couleur, "width": 6},
                opacity=0.35,
                hoverinfo="skip",
                showlegend=False,
            )
        )
    figure.add_trace(
        go.Scatter(
            x=donnees["prix_m2_median"],
            y=donnees[colonne_libelle],
            mode="markers",
            marker={"color": couleur, "size": 11, "line": {"color": "#ffffff", "width": 2}},
            customdata=donnees[["prix_m2_q1", "prix_m2_q3", "nb_ventes"]].to_numpy(),
            hovertemplate=(
                "<b>%{y}</b><br>Médiane : %{x:,.0f} €/m²<br>"
                "La moitié des ventes entre %{customdata[0]:,.0f} et "
                "%{customdata[1]:,.0f} €/m²<br>%{customdata[2]:,.0f} ventes<extra></extra>"
            ),
            showlegend=False,
        )
    )
    # L'axe couvre tous les traits, avec un peu de marge de chaque côté.
    figure.update_xaxes(
        ticksuffix=" €/m²",
        tickformat=FORMAT_ENTIER,
        range=[donnees["prix_m2_q1"].min() * 0.9, donnees["prix_m2_q3"].max() * 1.05],
    )
    figure.update_yaxes(autorange="reversed", ticks="")
    return habiller(figure, max(240, 34 * len(donnees) + 60))


def nuage(donnees: pd.DataFrame) -> go.Figure:
    """Prix de vente selon la surface, une couleur par type de bien."""
    figure = go.Figure()
    for type_bien in ("Appartement", "Maison"):
        morceau = donnees[donnees["type_bien"] == type_bien]
        if morceau.empty:
            continue
        figure.add_trace(
            go.Scattergl(
                x=morceau["surface"],
                y=morceau["valeur_fonciere"],
                name=type_bien,
                mode="markers",
                marker={"color": COULEURS_TYPE[type_bien], "size": 5, "opacity": 0.45},
                customdata=morceau[["nom_zone", "prix_m2", "annee"]].to_numpy(),
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[2]})<br>"
                    "%{x:,.0f} m², %{y:,.0f} €<br>%{customdata[1]:,.0f} €/m²"
                    "<extra>" + type_bien + "</extra>"
                ),
            )
        )
    figure.update_xaxes(ticksuffix=" m²", tickformat=FORMAT_ENTIER)
    figure.update_yaxes(ticksuffix=" €", tickformat=FORMAT_ENTIER)
    return habiller(figure, 440)


def barres_empilees(
    donnees: pd.DataFrame,
    colonne_x: str,
    colonne_y: str,
    colonne_serie: str,
    couleurs: dict[str, str],
) -> go.Figure:
    """Barres empilées (volumes de ventes par type de bien)."""
    figure = go.Figure()
    for serie, couleur in couleurs.items():
        morceau = donnees[donnees[colonne_serie] == serie]
        if morceau.empty:
            continue
        figure.add_trace(
            go.Bar(
                x=morceau[colonne_x],
                y=morceau[colonne_y],
                name=serie,
                marker={"color": couleur, "line": {"color": "#fcfcfb", "width": 1}},
                hovertemplate="%{y:,.0f} ventes<extra>" + serie + "</extra>",
            )
        )
    figure.update_layout(barmode="stack", hovermode="x unified", bargap=0.15)
    figure.update_yaxes(tickformat=FORMAT_ENTIER)
    figure = habiller(figure, 300)
    # La légende suit l'ordre d'empilement, de bas en haut.
    figure.update_layout(legend={"traceorder": "normal"})
    return figure

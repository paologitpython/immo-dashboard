"""Page 4 : l'évolution des prix et des volumes de ventes dans le temps."""

from __future__ import annotations

import streamlit as st

import composants
import donnees
import graphiques
from pipeline import config

MAX_COMMUNES = len(graphiques.COULEURS_SELECTION)
VENTES_MIN_PAR_TRIMESTRE = 5

filtres = composants.en_tete(
    "Évolution",
    "Comment les prix et le nombre de ventes ont-ils évolué ? "
    "Cette page montre toute la période disponible : le filtre de période ne s'y applique pas.",
)

territoires = donnees.territoires()
noms = territoires.set_index("code_territoire")["nom_territoire"].to_dict()

# --- Prix par territoire, mois par mois ------------------------------------------
st.subheader("Prix médian au m², mois par mois", anchor=False)

selection_defaut = list(dict.fromkeys([filtres.code_territoire, config.CODE_REGION]))
gauche, droite = st.columns([3, 2])
choisis = gauche.multiselect(
    "Territoires à comparer",
    options=territoires["code_territoire"].tolist(),
    default=selection_defaut,
    format_func=lambda code: noms[code] if code == config.CODE_REGION else f"{code} · {noms[code]}",
)
with droite:
    lissage = st.toggle(
        "Moyenne glissante sur 3 mois",
        value=True,
        help="Atténue les à-coups d'un mois sur l'autre pour faire ressortir la tendance.",
    )
    base_100 = st.toggle(
        "Base 100 au premier mois",
        value=False,
        help="Ramène chaque territoire à 100 au départ : on compare les rythmes d'évolution "
        "plutôt que les niveaux de prix.",
    )

evolution = donnees.table("evolution_territoire")
evolution = evolution[
    (evolution["type_bien"] == filtres.type_bien) & evolution["code_territoire"].isin(choisis)
].sort_values(["code_territoire", "mois"])

if evolution.empty:
    st.info("Choisissez au moins un territoire.")
else:
    evolution = evolution.assign(valeur=evolution["prix_m2_median"])
    if lissage:
        evolution["valeur"] = donnees.lisser(evolution, ["code_territoire"], "valeur")
    if base_100:
        evolution["valeur"] = evolution.groupby("code_territoire")["valeur"].transform(
            lambda serie: serie / serie.iloc[0] * 100
        )
    couleurs = {
        code: graphiques.COULEURS_TERRITOIRE[code]
        for code in graphiques.COULEURS_TERRITOIRE
        if code in choisis
    }
    st.plotly_chart(
        graphiques.courbes(
            evolution,
            "mois",
            "valeur",
            "code_territoire",
            couleurs,
            libelles=noms,
            unite="" if base_100 else " €/m²",
        ),
        config=graphiques.CONFIG_PLOTLY,
    )
    st.caption(
        f"Biens : {filtres.libelle_biens}. Sans moyenne glissante, la courbe est en dents de "
        "scie : d'un mois à l'autre, la part des secteurs chers dans les ventes enregistrées "
        "varie. Les derniers mois peuvent encore être complétés, car l'administration publie "
        "les ventes avec plusieurs mois de décalage."
    )

# --- Volumes de ventes -----------------------------------------------------------
st.subheader(f"Nombre de ventes par mois : {filtres.nom_territoire}", anchor=False)

volumes = donnees.table("evolution_territoire")
volumes = volumes[volumes["code_territoire"] == filtres.code_territoire]
if filtres.type_bien == config.LIBELLE_TOUS_TYPES:
    types_affiches = ["Appartement", "Maison"]
else:
    types_affiches = [filtres.type_bien]
volumes = volumes[volumes["type_bien"].isin(types_affiches)].sort_values("mois")
st.plotly_chart(
    graphiques.barres_empilees(
        volumes,
        "mois",
        "nb_ventes",
        "type_bien",
        {type_bien: graphiques.COULEURS_TYPE[type_bien] for type_bien in types_affiches},
    ),
    config=graphiques.CONFIG_PLOTLY,
)

# --- Comparaison de communes -----------------------------------------------------
st.subheader("Comparer des communes, trimestre par trimestre", anchor=False)

zones = donnees.prix_zones(
    filtres.code_territoire, filtres.type_bien, config.LIBELLE_TOUTE_PERIODE
).sort_values("nb_ventes", ascending=False)
zones["libelle"] = zones["nom_zone"] + " (" + zones["code_departement"] + ")"
libelles_zones = zones.set_index("code_zone")["libelle"].to_dict()

# La clé dépend du territoire : en changer repart sur une sélection valide.
communes = st.multiselect(
    f"Communes ou arrondissements ({MAX_COMMUNES} au plus)",
    options=zones.sort_values("libelle")["code_zone"].tolist(),
    default=zones["code_zone"].head(2).tolist(),
    format_func=lambda code: libelles_zones.get(code, code),
    max_selections=MAX_COMMUNES,
    key=f"communes_{filtres.code_territoire}",
    help="Tapez les premières lettres d'une commune pour la trouver.",
)

if not communes:
    st.info("Choisissez au moins une commune.")
else:
    par_zone = donnees.table("evolution_zone")
    trimestres = sorted(par_zone["trimestre"].unique())
    par_zone = par_zone[
        (par_zone["type_bien"] == filtres.type_bien)
        & par_zone["code_zone"].isin(communes)
        & (par_zone["nb_ventes"] >= VENTES_MIN_PAR_TRIMESTRE)
    ]
    if par_zone.empty:
        st.info("Pas assez de ventes par trimestre dans ces communes pour tracer une courbe.")
    else:
        par_zone = donnees.completer_trimestres(par_zone, trimestres)
        couleurs = dict(zip(communes, graphiques.COULEURS_SELECTION, strict=False))
        figure = graphiques.courbes(
            par_zone, "trimestre", "prix_m2_median", "code_zone", couleurs, libelles=libelles_zones
        )
        figure.update_traces(mode="lines+markers", marker={"size": 6})
        figure.update_xaxes(
            tickangle=-45,
            categoryorder="array",
            categoryarray=trimestres,
        )
        st.plotly_chart(figure, config=graphiques.CONFIG_PLOTLY)
        st.caption(
            f"Les trimestres comptant moins de {VENTES_MIN_PAR_TRIMESTRE} ventes ne sont pas "
            "tracés : la courbe peut donc présenter des trous."
        )

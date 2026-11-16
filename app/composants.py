"""Éléments d'interface partagés par toutes les pages : filtres et en-têtes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import streamlit as st

import donnees
from pipeline import config

TYPES_BIEN = [config.LIBELLE_TOUS_TYPES, "Appartement", "Maison"]


@dataclass(frozen=True)
class Filtres:
    """Sélection courante, commune à toutes les pages."""

    code_territoire: str
    nom_territoire: str
    type_bien: str
    periode: str

    @property
    def est_regional(self) -> bool:
        return self.code_territoire == config.CODE_REGION

    @property
    def libelle_biens(self) -> str:
        if self.type_bien == config.LIBELLE_TOUS_TYPES:
            return "appartements et maisons"
        return f"{self.type_bien.lower()}s"

    @property
    def libelle_periode(self) -> str:
        if self.periode == config.LIBELLE_TOUTE_PERIODE:
            annees = donnees.metadonnees()["perimetre"]["annees"]
            return f"{min(annees)} à {max(annees)}"
        return self.periode

    @property
    def resume(self) -> str:
        return f"{self.nom_territoire} · {self.libelle_biens} · {self.libelle_periode}"


def barre_laterale() -> None:
    """Affiche les trois filtres communs dans la barre latérale.

    Chaque filtre a une clé : Streamlit garde sa valeur dans la session
    quand l'utilisateur change de page.
    """
    territoires = donnees.territoires()
    codes = territoires["code_territoire"].tolist()
    noms = territoires.set_index("code_territoire")["nom_territoire"].to_dict()

    with st.sidebar:
        st.subheader("Filtres")
        st.selectbox(
            "Territoire",
            options=codes,
            format_func=lambda code: (
                noms[code] if code == config.CODE_REGION else f"{code} · {noms[code]}"
            ),
            key="filtre_territoire",
            help="Toute la région ou un seul département.",
        )
        st.radio("Type de bien", options=TYPES_BIEN, key="filtre_type", horizontal=True)
        st.selectbox("Période", options=donnees.periodes(), key="filtre_periode")
        st.divider()
        _pied_de_barre()


def _pied_de_barre() -> None:
    """Indique d'où viennent les données affichées et leur fraîcheur."""
    _, origine = donnees.source_active()
    meta = donnees.metadonnees()
    date = datetime.fromisoformat(meta["genere_le"]).strftime("%d/%m/%Y")
    derniere_vente = datetime.fromisoformat(meta["perimetre"]["derniere_vente"]).strftime(
        "%d/%m/%Y"
    )
    if origine == donnees.ORIGINE_PIPELINE:
        st.caption(f"Données calculées par le pipeline le {date}.")
    else:
        st.caption(f"Instantané de secours du {date} (le pipeline n'a pas été exécuté ici).")
    st.caption(f"Ventes jusqu'au {derniere_vente}. Source : DVF, data.gouv.fr.")


def filtres_courants() -> Filtres:
    code = st.session_state.get("filtre_territoire", config.CODE_REGION)
    return Filtres(
        code_territoire=code,
        nom_territoire=donnees.nom_territoire(code),
        type_bien=st.session_state.get("filtre_type", config.LIBELLE_TOUS_TYPES),
        periode=st.session_state.get("filtre_periode", config.LIBELLE_TOUTE_PERIODE),
    )


def en_tete(titre: str, description: str) -> Filtres:
    """Titre de page, phrase d'explication et rappel de la sélection."""
    filtres = filtres_courants()
    st.title(titre)
    st.caption(f"{description}  \n**Sélection :** {filtres.resume}")
    return filtres


def aucune_donnee(filtres: Filtres) -> None:
    st.info(
        f"Aucune vente pour cette sélection ({filtres.resume}). "
        "Élargissez le territoire, le type de bien ou la période."
    )


def telechargement_csv(table, nom_fichier: str, libelle: str = "Télécharger en CSV") -> None:
    """Bouton de téléchargement d'une table (séparateur « ; » pour Excel français)."""
    st.download_button(
        libelle,
        data=table.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name=nom_fichier,
        mime="text/csv",
    )

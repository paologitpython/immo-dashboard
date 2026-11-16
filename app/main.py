"""Point d'entrée du dashboard immobilier d'Île-de-France.

Lancement : streamlit run app/main.py  (ou, plus simplement : ./deploy.sh)

Ce fichier ne dessine aucune page : il déclare la navigation, affiche les
filtres communs dans la barre latérale et passe la main à la page choisie.
"""

from __future__ import annotations

import sys
from pathlib import Path

# La racine du projet est ajoutée au chemin d'import pour que le dashboard
# réutilise la configuration et le contrat de données du pipeline.
RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import streamlit as st  # noqa: E402

import composants  # noqa: E402

st.set_page_config(
    page_title="Immobilier Île-de-France",
    page_icon=":material/home_work:",
    layout="wide",
    initial_sidebar_state="expanded",
)

PAGES = [
    st.Page(
        "vues/vue_ensemble.py",
        title="Vue d'ensemble",
        icon=":material/dashboard:",
        default=True,
    ),
    st.Page("vues/carte.py", title="Carte", icon=":material/map:"),
    st.Page("vues/classements.py", title="Classements", icon=":material/leaderboard:"),
    st.Page("vues/evolution.py", title="Évolution", icon=":material/show_chart:"),
    st.Page("vues/statistiques.py", title="Statistiques", icon=":material/bar_chart:"),
    st.Page("vues/methode.py", title="Données et méthode", icon=":material/database:"),
]

page = st.navigation(PAGES)

try:
    composants.barre_laterale()
except FileNotFoundError as erreur:
    st.error(
        "Les données du dashboard sont introuvables.  \n"
        "Lancez le pipeline (`./pipeline/run_pipeline.sh`) ou vérifiez que le "
        f"dossier `data/secours` du dépôt est complet.  \nDétail : {erreur}"
    )
    st.stop()

page.run()

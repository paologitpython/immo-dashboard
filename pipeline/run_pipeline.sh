#!/usr/bin/env bash
# =============================================================================
# Orchestrateur du pipeline : enchaîne les étapes et relie leurs résultats.
#
#   1. extraction      (Bash)    source        -> data/raw
#   2. nettoyage       (Python)  data/raw      -> data/clean
#   3. transformation  (Python)  data/clean    -> data/final
#   4. vérification    (Python)  contrôle du contrat de données de data/final
#
# Pourquoi en Bash ? Lancer des programmes l'un après l'autre et réagir à
# leur code retour est le rôle du shell. Chaque étape reste un programme
# autonome, testable seul, écrit dans le langage le plus adapté à sa tâche.
#
# Les connecteurs entre étapes :
#   - le code retour : 0 = l'étape suivante peut partir, autre = arrêt ;
#   - des fichiers : CSV compressés (Bash -> Python), Parquet (Python -> Python).
#
# Codes retour : 0 succès, 10 extraction, 20 nettoyage, 30 transformation,
#                40 vérification, 2 mauvaise utilisation.
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"
charger_env "${RACINE}/.env"

DEPUIS="extraction"
OPTIONS_EXTRACTION=""

afficher_aide() {
    cat <<AIDE
Usage : pipeline/run_pipeline.sh [--force] [--depuis <étape>] [--help]

Exécute le pipeline de données de bout en bout.

Options :
  --force            retélécharge les données brutes même si elles existent
  --depuis <étape>   reprend à partir de : extraction (défaut), nettoyage
                     ou transformation
  --help             affiche cette aide

Variables d'environnement (ou fichier .env) :
  DEPARTEMENTS, ANNEES   périmètre téléchargé (voir .env.example)
  IMMO_DATA_DIR          dossier des données (défaut : data/)
  PYTHON                 interpréteur Python à utiliser
AIDE
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --force) OPTIONS_EXTRACTION="--force" ;;
        --depuis)
            [[ $# -ge 2 ]] || abandonner "L'option --depuis attend un nom d'étape." 2
            DEPUIS="$2"
            shift
            ;;
        -h|--help) afficher_aide; exit 0 ;;
        *) afficher_aide >&2; abandonner "Option inconnue : $1" 2 ;;
    esac
    shift
done

case "$DEPUIS" in
    extraction)     PREMIERE_ETAPE=1 ;;
    nettoyage)      PREMIERE_ETAPE=2 ;;
    transformation) PREMIERE_ETAPE=3 ;;
    *) abandonner "Étape inconnue : « ${DEPUIS} » (extraction, nettoyage ou transformation)." 2 ;;
esac

# --- Choix de l'interpréteur Python -------------------------------------------
# Dans un environnement virtuel activé, « python » est le bon interpréteur
# sur tous les systèmes (sous Windows, « python3 » n'existe pas toujours).
if [[ -z "${PYTHON:-}" ]]; then
    if [[ -n "${VIRTUAL_ENV:-}" ]] && commande_existe python; then
        PYTHON="python"
    elif commande_existe python3; then
        PYTHON="python3"
    elif commande_existe python; then
        PYTHON="python"
    else
        abandonner "Python est introuvable. Lancez ./deploy.sh, qui prépare l'environnement." 20
    fi
fi

if ! "$PYTHON" -c "import pandas, pyarrow, shapely" 2>/dev/null; then
    abandonner "Les bibliothèques Python manquent pour « ${PYTHON} ». Lancez ./deploy.sh ou : pip install -r requirements.txt" 20
fi

# --- Journal ------------------------------------------------------------------
# Tout ce qui s'affiche est aussi ajouté (>>) à un fichier de log, si le
# dossier est accessible en écriture. Sinon, on continue sans fichier.
DOSSIER_LOGS="${IMMO_LOG_DIR:-${RACINE}/logs}"
if mkdir -p "$DOSSIER_LOGS" 2>/dev/null && [[ -w "$DOSSIER_LOGS" ]]; then
    FICHIER_LOG="${DOSSIER_LOGS}/pipeline.log"
    exec > >(tee -a "$FICHIER_LOG") 2>&1
else
    FICHIER_LOG=""
fi

# Les étapes calculent elles-mêmes le dossier par défaut : on ne l'exporte
# pas, pour ne transmettre aux programmes que ce que l'utilisateur a choisi.
DOSSIER_DONNEES="${IMMO_DATA_DIR:-${RACINE}/data}"

# Python écrit en UTF-8 sur tous les systèmes (par défaut, Windows utilise
# un autre encodage et les accents des messages seraient illisibles).
export PYTHONUTF8=1

# executer_etape <numéro> <nom> <code d'échec> <commande...>
executer_etape() {
    local numero="$1" nom="$2" code_echec="$3"
    shift 3

    if (( numero < PREMIERE_ETAPE )); then
        log_info "Étape ${numero}/4 (${nom}) : ignorée (--depuis ${DEPUIS})"
        return 0
    fi

    log_info "Étape ${numero}/4 (${nom}) : démarrage"
    local debut=$SECONDS
    if "$@"; then
        log_ok "Étape ${numero}/4 (${nom}) : terminée en $(( SECONDS - debut )) s"
    else
        local code=$?
        log_erreur "Étape ${numero}/4 (${nom}) : échec (code ${code})"
        log_erreur "Le pipeline s'arrête : les données finales précédentes restent intactes."
        exit "$code_echec"
    fi
}

# Les modules Python se lancent depuis la racine du projet.
cd "$RACINE"

log_info "=== Pipeline immo-dashboard ==="
log_info "Données : ${DOSSIER_DONNEES} | Python : $("$PYTHON" --version 2>&1)"
debut_pipeline=$SECONDS

# shellcheck disable=SC2086  # OPTIONS_EXTRACTION est volontairement découpée
executer_etape 1 "extraction" 10 bash "${RACINE}/pipeline/extraction.sh" $OPTIONS_EXTRACTION
executer_etape 2 "nettoyage" 20 "$PYTHON" -m pipeline.nettoyage
executer_etape 3 "transformation" 30 "$PYTHON" -m pipeline.transformation
executer_etape 4 "vérification" 40 "$PYTHON" -m pipeline.contrat "${DOSSIER_DONNEES}/final"

log_ok "Pipeline terminé en $(( SECONDS - debut_pipeline )) s"
if [[ -n "$FICHIER_LOG" ]]; then
    log_info "Journal : ${FICHIER_LOG}"
fi

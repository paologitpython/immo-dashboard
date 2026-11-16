#!/usr/bin/env bash
# =============================================================================
# Point d'entrée du conteneur Docker.
#
#   app       (défaut) lance le dashboard Streamlit
#   pipeline  lance le pipeline de données (options transmises telles quelles)
#   autre     exécute la commande donnée (utile pour dépanner : « bash »)
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RACINE"

case "${1:-app}" in
    app)
        # Dans un conteneur, il faut écouter sur 0.0.0.0 : avec 127.0.0.1,
        # l'application ne serait joignable que depuis l'intérieur du
        # conteneur. C'est la publication du port (docker-compose.yml) qui
        # décide qui peut réellement s'y connecter.
        #
        # « exec » remplace ce script par Streamlit : il reçoit directement
        # le signal d'arrêt de « docker stop » et se ferme proprement.
        exec python -m streamlit run app/main.py \
            --server.address=0.0.0.0 \
            --server.port="${PORT:-8501}"
        ;;
    pipeline)
        shift
        exec bash pipeline/run_pipeline.sh "$@"
        ;;
    *)
        exec "$@"
        ;;
esac

#!/usr/bin/env bash
# =============================================================================
# Test de santé : le dashboard répond-il ?
#
# Code retour 0 si oui, 1 sinon. Utilisé par Docker (HEALTHCHECK) et
# utilisable à la main : scripts/healthcheck.sh [port]
# =============================================================================
set -euo pipefail

PORT_TESTE="${1:-${PORT:-8501}}"

# /_stcore/health est la route de santé fournie par Streamlit.
if curl --noproxy '*' --fail --silent --max-time 4 --output /dev/null \
        "http://127.0.0.1:${PORT_TESTE}/_stcore/health"; then
    echo "OK : le dashboard répond sur le port ${PORT_TESTE}."
    exit 0
fi
echo "ÉCHEC : aucune réponse sur le port ${PORT_TESTE}." >&2
exit 1

#!/usr/bin/env bash
# =============================================================================
# Test de santé : le dashboard répond-il ?
#
# Code retour 0 si oui, 1 sinon. Utilisé par Docker (HEALTHCHECK) et
# utilisable à la main : scripts/healthcheck.sh [port]
# =============================================================================
set -euo pipefail

PORT_TESTE="${1:-${PORT:-8501}}"

# /sante est la route de santé du serveur (app/serveur.py).
if curl --noproxy '*' --fail --silent --max-time 4 --output /dev/null \
        "http://127.0.0.1:${PORT_TESTE}/sante"; then
    echo "OK : le dashboard répond sur le port ${PORT_TESTE}."
    exit 0
fi
echo "ÉCHEC : aucune réponse sur le port ${PORT_TESTE}." >&2
exit 1

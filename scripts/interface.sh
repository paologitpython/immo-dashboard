#!/usr/bin/env bash
# =============================================================================
# Lance l'interface 3D en une commande : export des données, construction du
# site, puis serveur local. Le dashboard Streamlit (./deploy.sh) n'est pas touché.
#
#   ./scripts/interface.sh                 choisit la méthode disponible
#   ./scripts/interface.sh docker|local    impose la méthode
#   ./scripts/interface.sh preparer        construit le site sans le servir
#
# « local » demande Node 22 et Python avec pandas ; « docker », seulement Docker.
# Variable facultative : PORT_INTERFACE (8600 par défaut).
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"

IMAGE="immo-interface"
NODE_MIN=22
cd "$RACINE"

local_possible() {
    commande_existe npm && commande_existe node || return 1
    (( $(node -p 'process.versions.node.split(".")[0]') >= NODE_MIN )) || return 1
    choisir_python "$RACINE" && "$PYTHON" -c 'import pandas, pyarrow' 2>/dev/null
}

docker_possible() {
    commande_existe docker && avec_delai 10 docker info >/dev/null 2>&1
}

preparer() {
    log_info "Export des données pour l'interface"
    "$PYTHON" -m pipeline.export_web interface/public/donnees.json
    # Les paquets ne sont réinstallés que si le verrou a changé.
    if [[ ! -f interface/node_modules/.package-lock.json ]] \
        || [[ interface/package-lock.json -nt interface/node_modules/.package-lock.json ]]; then
        log_info "Installation des paquets de l'interface"
        reessayer 3 npm --prefix interface ci --no-audit --no-fund
    fi
    log_info "Construction du site"
    npm --prefix interface run build --silent
}

annoncer() {
    if attendre_http "http://127.0.0.1:${PORT}/donnees.json" 30 "${1:-}"; then
        log_ok "Interface prête : http://localhost:${PORT}  (Ctrl+C pour arrêter)"
    else
        log_erreur "L'interface ne répond pas sur le port ${PORT}."
    fi
}

servir_local() {
    preparer
    "$PYTHON" interface/servir.py interface/dist 127.0.0.1 "$PORT" &
    local serveur=$!
    # shellcheck disable=SC2064  # le numéro du processus est figé ici, volontairement
    trap "kill ${serveur} 2>/dev/null || true" EXIT INT TERM
    annoncer "$serveur"
    wait "$serveur"
}

servir_docker() {
    log_info "Construction de l'image ${IMAGE} (quelques minutes la première fois)"
    docker build --quiet --file interface/Dockerfile --tag "$IMAGE" . >/dev/null
    annoncer &
    docker run --rm --init --publish "127.0.0.1:${PORT}:8600" "$IMAGE"
}

METHODE="${1:-auto}"
if [[ "$METHODE" == "auto" ]]; then
    if local_possible; then METHODE="local"
    elif docker_possible; then METHODE="docker"
    else abandonner "Il faut Docker, ou bien Node ${NODE_MIN} et Python avec pandas (voir README)."
    fi
fi

case "$METHODE" in
    preparer) local_possible || abandonner "Il faut Node ${NODE_MIN} et Python avec pandas."; preparer; exit 0 ;;
    local) local_possible || abandonner "Il faut Node ${NODE_MIN} et Python avec pandas." ;;
    docker) docker_possible || abandonner "Docker n'est pas disponible." ;;
    *) abandonner "Méthode inconnue : ${METHODE}. Choisir docker, local ou preparer." 2 ;;
esac

PORT="$(premier_port_libre "${PORT_INTERFACE:-8600}")" || abandonner "Aucun port libre."
"servir_${METHODE}"

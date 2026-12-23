#!/usr/bin/env bash
# =============================================================================
# Construit le site du dashboard : interface/ (React, Three.js) -> app/site.
#
#   ./scripts/interface.sh             construit et teste le site
#   ./scripts/interface.sh verifier    échoue si app/site n'est pas à jour (CI)
#   ./scripts/interface.sh dev         serveur de développement, rechargé à chaud
#
# Utile seulement pour modifier l'interface : le site construit est versionné,
# donc ./deploy.sh n'a besoin ni de Node ni de ce script.
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"

NODE_MIN=22
SITE="app/site"
cd "$RACINE"

verifier_outils() {
    exiger_commande npm "Node ${NODE_MIN} est requis pour construire l'interface : https://nodejs.org"
    (( $(node -p 'process.versions.node.split(".")[0]') >= NODE_MIN )) \
        || abandonner "Node ${NODE_MIN} ou plus récent est requis (version actuelle : $(node --version))."
    if ! choisir_python "$RACINE" || ! "$PYTHON" -c 'import pandas, pyarrow' 2>/dev/null; then
        abandonner "Python avec pandas est requis. Lancez ./deploy.sh local, qui prépare l'environnement."
    fi
}

# npm ignore en silence l'échec d'un paquet facultatif, même quand Vite en a
# besoin : on vérifie donc que Vite se charge après l'installation.
installer_paquets() {
    npm --prefix interface ci --no-audit --no-fund \
        && ( cd interface && node -e 'import("vite")' )
}

preparer_paquets() {
    # Les paquets ne sont réinstallés que si le verrou a changé.
    if [[ ! -f interface/node_modules/.package-lock.json ]] \
        || [[ interface/package-lock.json -nt interface/node_modules/.package-lock.json ]]; then
        log_info "Installation des paquets de l'interface…"
        reessayer 3 installer_paquets || abandonner "L'installation des paquets a échoué."
    fi
}

exporter_donnees() {
    "$PYTHON" -m pipeline.export_web interface/public/donnees.json
}

construire() {
    # Le serveur calcule donnees.json lui-même : le site construit ne le contient pas.
    log_info "Construction du site…"
    npm --prefix interface run build --silent
    rm -f "${SITE}/donnees.json"
    log_ok "Site construit : $(du -sh "$SITE" | awk '{print $1}') dans ${SITE}"
}

case "${1:-construire}" in
    construire|verifier|dev) ACTION="${1:-construire}" ;;
    *) abandonner "Action inconnue : $1 (construire, verifier ou dev)." 2 ;;
esac

verifier_outils
preparer_paquets
exporter_donnees

if [[ "$ACTION" == "dev" ]]; then
    exec npm --prefix interface run dev
fi

log_info "Tests de l'interface…"
npm --prefix interface test --silent
construire

if [[ "$ACTION" == "verifier" ]]; then
    [[ -z "$(git status --porcelain -- "$SITE")" ]] \
        || abandonner "app/site ne correspond pas à interface/. Lancez ./scripts/interface.sh, puis commitez app/site."
    log_ok "Le site versionné correspond à ses sources."
fi

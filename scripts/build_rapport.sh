#!/usr/bin/env bash
# =============================================================================
# Compile le rapport LaTeX en PDF : docs/rapport/rapport.pdf
#
# Utilise tectonic, un compilateur LaTeX autonome qui télécharge seul les
# extensions nécessaires (installation : https://tectonic-typesetting.github.io
# ou « brew install tectonic »).
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"

SOURCE="${RACINE}/docs/rapport/rapport.tex"

exiger_commande tectonic "Installez-le : brew install tectonic (macOS) ou voir https://tectonic-typesetting.github.io"
[[ -f "$SOURCE" ]] || abandonner "Fichier introuvable : ${SOURCE}"

log_info "Compilation de $(basename "$SOURCE")…"
# Les fichiers intermédiaires (.aux, .log) ne sont pas conservés.
tectonic "$SOURCE" \
    || abandonner "La compilation LaTeX a échoué."

log_ok "Rapport généré : ${SOURCE%.tex}.pdf"

#!/usr/bin/env bash
# =============================================================================
# Met à jour l'instantané de secours (data/secours) à partir des dernières
# données calculées par le pipeline (data/final).
#
# L'instantané est versionné dans Git : il permet au dashboard de démarrer
# sans réseau, et c'est lui que sert la démonstration en ligne.
# À lancer après un pipeline réussi, puis commiter data/secours.
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"

SOURCE="${IMMO_DATA_DIR:-${RACINE}/data}/final"
DESTINATION="${RACINE}/data/secours"
choisir_python "$RACINE" || abandonner "Python est introuvable. Lancez ./deploy.sh, qui prépare l'environnement."

cd "$RACINE"

[[ -d "$SOURCE" ]] || abandonner "Dossier introuvable : ${SOURCE}. Lancez d'abord pipeline/run_pipeline.sh."

# On ne remplace l'instantané que par des données complètes.
"$PYTHON" -m pipeline.contrat "$SOURCE" \
    || abandonner "Les données de ${SOURCE} ne respectent pas le contrat : instantané inchangé."

mkdir -p "$DESTINATION"
rm -f "${DESTINATION}"/*.parquet "${DESTINATION}"/*.json "${DESTINATION}"/*.geojson
cp "${SOURCE}"/* "${DESTINATION}/"

log_ok "Instantané mis à jour : $(du -sh "$DESTINATION" | awk '{print $1}') dans ${DESTINATION}"
log_info "Pensez à l'enregistrer : git add data/secours && git commit"

#!/usr/bin/env bash
# =============================================================================
# lib.sh : fonctions Bash partagées par deploy.sh, le pipeline et les scripts.
#
# Ce fichier ne s'exécute pas : il se charge avec « source scripts/lib.sh ».
# Il reste compatible avec Bash 3.2 (macOS), Git Bash (Windows) et Linux :
# pas de tableaux associatifs, pas de « mapfile », pas de « ${var,,} ».
# =============================================================================

# Garde-fou : empêche un double chargement.
if [[ -n "${_IMMO_LIB_CHARGEE:-}" ]]; then
    return 0
fi
_IMMO_LIB_CHARGEE=1

# --- Journalisation -----------------------------------------------------------

# Les couleurs ne sont activées que dans un vrai terminal (pas dans un fichier
# de log ni dans la CI), et se désactivent avec NO_COLOR=1.
if [[ -t 1 ]] && [[ -z "${NO_COLOR:-}" ]]; then
    _C_ROUGE=$'\033[31m'; _C_VERT=$'\033[32m'; _C_JAUNE=$'\033[33m'
    _C_BLEU=$'\033[34m'; _C_RAZ=$'\033[0m'
else
    _C_ROUGE=""; _C_VERT=""; _C_JAUNE=""; _C_BLEU=""; _C_RAZ=""
fi

horodatage() {
    date '+%Y-%m-%d %H:%M:%S'
}

log_info() {
    printf '%s %s[INFO]%s  %s\n' "$(horodatage)" "$_C_BLEU" "$_C_RAZ" "$*"
}

log_ok() {
    printf '%s %s[OK]%s    %s\n' "$(horodatage)" "$_C_VERT" "$_C_RAZ" "$*"
}

# Les avertissements et les erreurs partent sur la sortie d'erreur (stderr),
# pour ne pas polluer une sortie standard qu'un autre programme lirait.
log_alerte() {
    printf '%s %s[ALERTE]%s %s\n' "$(horodatage)" "$_C_JAUNE" "$_C_RAZ" "$*" >&2
}

log_erreur() {
    printf '%s %s[ERREUR]%s %s\n' "$(horodatage)" "$_C_ROUGE" "$_C_RAZ" "$*" >&2
}

# Arrête le script avec un message et un code retour (1 par défaut).
abandonner() {
    local message="$1"
    local code="${2:-1}"
    log_erreur "$message"
    exit "$code"
}

# --- Système ------------------------------------------------------------------

commande_existe() {
    command -v "$1" >/dev/null 2>&1
}

# exiger_commande <commande> <conseil d'installation>
exiger_commande() {
    if ! commande_existe "$1"; then
        abandonner "Commande introuvable : « $1 ». ${2:-}"
    fi
}

# Affiche linux, macos, windows ou inconnu.
detecter_os() {
    case "$(uname -s 2>/dev/null)" in
        Linux*)               echo "linux" ;;
        Darwin*)              echo "macos" ;;
        MINGW*|MSYS*|CYGWIN*) echo "windows" ;;
        *)                    echo "inconnu" ;;
    esac
}

# Taille d'un fichier en octets (« stat » n'a pas les mêmes options partout).
taille_fichier() {
    wc -c < "$1" | tr -d '[:space:]'
}

# Empreinte SHA-256 : sha256sum sous Linux et Git Bash, shasum sous macOS.
empreinte_sha256() {
    if commande_existe sha256sum; then
        sha256sum "$1" | awk '{print $1}'
    elif commande_existe shasum; then
        shasum -a 256 "$1" | awk '{print $1}'
    else
        echo "indisponible"
    fi
}

# choisir_python <racine du projet> : définit PYTHON s'il ne l'est pas déjà.
# Ordre : environnement virtuel activé, puis .venv créé par deploy.sh (même
# non activé), puis Python du système. Sous Windows, « python3 » n'existe pas
# toujours. Code retour 1 si aucun Python n'est trouvé.
choisir_python() {
    local racine="$1" candidat
    [[ -z "${PYTHON:-}" ]] || return 0
    if [[ -n "${VIRTUAL_ENV:-}" ]] && commande_existe python; then
        PYTHON="python"
        return 0
    fi
    for candidat in "${racine}/.venv/bin/python" "${racine}/.venv/Scripts/python.exe" python3 python; do
        if commande_existe "$candidat"; then
            PYTHON="$candidat"
            return 0
        fi
    done
    return 1
}

# --- Configuration ------------------------------------------------------------

# charger_env <fichier>
# Lit un fichier « CLE=valeur » ligne par ligne, sans jamais l'exécuter
# (contrairement à « source .env », qui lancerait n'importe quelle commande
# écrite dedans). Une variable déjà définie dans l'environnement garde sa
# valeur : la ligne de commande et la CI ont priorité sur le fichier.
charger_env() {
    local fichier="$1"
    local cle valeur
    [[ -f "$fichier" ]] || return 0
    while IFS='=' read -r cle valeur || [[ -n "$cle" ]]; do
        # Retire le retour chariot des fichiers édités sous Windows (CRLF).
        cle="${cle%$'\r'}"
        valeur="${valeur%$'\r'}"
        # Ignore les lignes vides, les commentaires et les clés invalides.
        [[ "$cle" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        # Retire d'éventuels guillemets autour de la valeur.
        valeur="${valeur%\"}"; valeur="${valeur#\"}"
        valeur="${valeur%\'}"; valeur="${valeur#\'}"
        if [[ -z "${!cle+defini}" ]]; then
            export "$cle=$valeur"
        fi
    done < "$fichier"
}

# --- Réseau -------------------------------------------------------------------

# port_est_libre <port> : vrai si rien n'écoute sur ce port en local.
# « /dev/tcp » est une fonctionnalité de Bash lui-même : aucun outil externe
# (lsof, ss, netstat) n'est requis, donc le test marche sur les trois systèmes.
port_est_libre() {
    local port="$1"
    if (exec 3<>"/dev/tcp/127.0.0.1/${port}") 2>/dev/null; then
        return 1
    fi
    return 0
}

# premier_port_libre <port de départ> : essaie le port demandé puis les 20
# suivants, et affiche le premier libre.
premier_port_libre() {
    local port="$1"
    local limite=$(( port + 20 ))
    while (( port <= limite )); do
        if port_est_libre "$port"; then
            echo "$port"
            return 0
        fi
        port=$(( port + 1 ))
    done
    return 1
}

# attendre_http <url> <délai max en secondes> [pid]
# Interroge l'URL chaque seconde jusqu'à obtenir une réponse HTTP correcte.
# Si un numéro de processus est fourni et que ce processus s'arrête, on
# n'attend pas la fin du délai : code retour 2 tout de suite.
attendre_http() {
    local url="$1"
    local delai="${2:-60}"
    local pid="${3:-}"
    local ecoule=0
    while (( ecoule < delai )); do
        if curl --fail --silent --show-error --max-time 3 --output /dev/null "$url" 2>/dev/null; then
            return 0
        fi
        if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then
            return 2
        fi
        sleep 1
        ecoule=$(( ecoule + 1 ))
    done
    return 1
}

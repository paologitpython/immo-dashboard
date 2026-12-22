#!/usr/bin/env bash
# =============================================================================
# deploy.sh : déploie le dashboard immobilier en une commande.
#
#   git clone <dépôt> && cd immo-dashboard && ./deploy.sh
#
# Le script choisit seul la meilleure méthode disponible sur la machine :
#   - mode docker : construit l'image, exécute le pipeline, lance le conteneur ;
#   - mode local  : crée un environnement virtuel Python, installe les
#                   dépendances, exécute le pipeline, lance Streamlit.
#
# Il fonctionne sous Linux, macOS et Windows (Git Bash ou WSL), et peut être
# relancé autant de fois que nécessaire : il remplace l'instance précédente.
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"
cd "$RACINE"

DOSSIER_LOGS="${RACINE}/logs"
DOSSIER_EXECUTION="${RACINE}/.run"
FICHIER_PID="${DOSSIER_EXECUTION}/app.pid"
FICHIER_PORT="${DOSSIER_EXECUTION}/app.port"
DELAI_DEMARRAGE=120   # secondes laissées au dashboard pour répondre
ESSAIS_PORT=3         # tentatives si le port se révèle pris au dernier moment

MODE="auto"
COMMANDE="deployer"
LANCER_PIPELINE=1
DETACHE=0
PORT_DEMANDE=""
COMPOSE=()
PYTHON_SYSTEME=()

afficher_aide() {
    cat <<'AIDE'
Usage : ./deploy.sh [mode] [options]
        ./deploy.sh stop | status | logs

Modes :
  auto      (défaut) Docker s'il est installé et démarré, sinon local
  docker    force le déploiement dans un conteneur Docker
  local     force le déploiement dans un environnement virtuel Python

Commandes :
  stop      arrête le dashboard (Docker et local)
  status    indique si le dashboard tourne
  logs      affiche les journaux du dashboard

Options :
  --port <n>        port du dashboard (défaut : PORT du fichier .env, soit 8501)
  --sans-pipeline   ne télécharge pas les données : le dashboard utilise les
                    dernières données calculées, sinon l'instantané de secours
  --detache         mode local : rend la main une fois le dashboard démarré
  --help            affiche cette aide

Exemples :
  ./deploy.sh                       déploiement automatique
  ./deploy.sh docker --port 9000    Docker, sur le port 9000
  ./deploy.sh local --sans-pipeline démarrage rapide sans téléchargement
AIDE
}

# --- Lecture des arguments ----------------------------------------------------
while [[ $# -gt 0 ]]; do
    case "$1" in
        auto|docker|local) MODE="$1" ;;
        stop|status|logs)  COMMANDE="$1" ;;
        --port)
            [[ $# -ge 2 ]] || abandonner "L'option --port attend un numéro de port." 2
            PORT_DEMANDE="$2"
            shift
            ;;
        --sans-pipeline) LANCER_PIPELINE=0 ;;
        --detache)       DETACHE=1 ;;
        -h|--help)       afficher_aide; exit 0 ;;
        *) afficher_aide >&2; abandonner "Argument inconnu : $1" 2 ;;
    esac
    shift
done

# --- Docker -------------------------------------------------------------------

# Interroge Docker une seule fois et garde sa réponse. Docker Desktop peut
# rester muet pendant son démarrage : l'attente est limitée. La réponse passe
# par un fichier, car un sous-programme de Docker encore ouvert retiendrait
# une substitution $( ).
DOCKER_ETAT=""
DOCKER_REPONSE=""
DELAI_DOCKER="${DELAI_DOCKER:-20}"

interroger_docker() {
    local reponse
    [[ -z "$DOCKER_ETAT" ]] || return 0
    DOCKER_ETAT="indisponible"
    commande_existe docker || return 0
    reponse="$(mktemp)"
    if avec_delai "$DELAI_DOCKER" docker info > "$reponse" 2>&1; then
        DOCKER_ETAT="disponible"
    fi
    DOCKER_REPONSE="$(cat "$reponse")"
    rm -f "$reponse"
    # Notre image est une image Linux.
    case "$DOCKER_REPONSE" in
        *"OSType: windows"*) DOCKER_ETAT="indisponible" ;;
    esac
}

# Vrai si Docker est installé, répond et exécute des conteneurs Linux.
docker_disponible() {
    interroger_docker
    [[ "$DOCKER_ETAT" == "disponible" ]]
}

# Docker Compose existe en deux formes : le greffon récent « docker compose »
# et l'ancien programme « docker-compose ». On accepte les deux, à condition
# que la version installée sache lire notre fichier.
detecter_compose() {
    if docker compose version >/dev/null 2>&1; then
        COMPOSE=(docker compose)
    elif commande_existe docker-compose; then
        COMPOSE=(docker-compose)
    else
        return 1
    fi
    if ! "${COMPOSE[@]}" config >/dev/null 2>&1; then
        COMPOSE=()
        return 1
    fi
}

# Dans un réseau d'entreprise ou d'université, l'accès à Internet passe parfois
# par un proxy : on le transmet aux conteneurs, sauf s'il tourne sur cette
# machine, car ils ne pourraient pas le joindre à la même adresse.
transmettre_proxy() {
    local http="${http_proxy:-${HTTP_PROXY:-}}" https="${https_proxy:-${HTTPS_PROXY:-}}"
    case "$http" in *127.0.0.1*|*localhost*) http="" ;; esac
    case "$https" in *127.0.0.1*|*localhost*) https="" ;; esac
    export PROXY_HTTP="$http" PROXY_HTTPS="$https"
    export PROXY_EXCLUSIONS="${no_proxy:-${NO_PROXY:-}}"
}

# Explique pourquoi Docker est inutilisable, avec la marche à suivre.
expliquer_docker_indisponible() {
    if ! commande_existe docker; then
        log_erreur "Docker n'est pas installé : https://docs.docker.com/get-docker/"
        return
    fi
    case "$DOCKER_REPONSE" in
        *"OSType: windows"*)
            log_erreur "Docker Desktop est en mode « conteneurs Windows »."
            log_erreur "Clic droit sur son icône, puis « Switch to Linux containers »."
            ;;
        *"permission denied"*)
            log_erreur "Votre utilisateur n'a pas le droit de parler à Docker."
            log_erreur "Sous Linux : sudo usermod -aG docker \"\$USER\", puis reconnectez-vous."
            ;;
        *)
            log_erreur "Docker est installé mais son service ne répond pas."
            log_erreur "Windows / macOS : démarrez Docker Desktop. Linux : sudo systemctl start docker"
            ;;
    esac
}

instance_docker_active() {
    [[ ${#COMPOSE[@]} -gt 0 ]] && [[ -n "$("${COMPOSE[@]}" ps -q app 2>/dev/null || true)" ]]
}

arreter_docker() {
    if docker_disponible && detecter_compose && instance_docker_active; then
        log_info "Arrêt du conteneur…"
        "${COMPOSE[@]}" down --remove-orphans
        log_ok "Conteneur arrêté (les données restent dans le volume Docker)."
    fi
}

# Le réseau de la machine évite les téléchargements figés, mais certains
# constructeurs d'images l'interdisent : le deuxième essai s'en passe.
construire_image() {
    local reseau
    log_info "Construction de l'image Docker (quelques minutes la première fois)…"
    transmettre_proxy
    for reseau in host default host; do
        if RESEAU_CONSTRUCTION="$reseau" "${COMPOSE[@]}" build; then
            return 0
        fi
        log_alerte "La construction a échoué (réseau de construction : ${reseau})."
    done
    return 1
}

deployer_docker() {
    local options_run=(--rm)
    # Sans terminal (intégration continue), Compose ne doit pas en demander un.
    [[ -t 0 ]] || options_run+=(-T)

    if [[ "$LANCER_PIPELINE" -eq 1 ]]; then
        log_info "Exécution du pipeline de données dans un conteneur…"
        if "${COMPOSE[@]}" --profile outils run "${options_run[@]}" pipeline; then
            log_ok "Données à jour."
        else
            log_alerte "Le pipeline a échoué (réseau indisponible ?)."
            log_alerte "Le dashboard démarre quand même, avec les dernières données valides ou l'instantané de secours."
        fi
    else
        log_info "Pipeline ignoré (--sans-pipeline)."
    fi

    # Entre le test du port et le démarrage, un autre programme peut le
    # prendre : dans ce cas on réessaie sur le port libre suivant.
    local essai=1
    log_info "Démarrage du conteneur sur le port ${PORT}…"
    until "${COMPOSE[@]}" up -d app; do
        (( essai < ESSAIS_PORT )) || abandonner "Impossible de démarrer le conteneur."
        essai=$(( essai + 1 ))
        PORT="$(premier_port_libre $(( PORT + 1 )))" || abandonner "Aucun port libre."
        export PORT
        log_alerte "Démarrage refusé (port pris ?) : nouvel essai sur le port ${PORT}."
    done

    if ! attendre_http "http://${ADRESSE_TEST}:${PORT}/_stcore/health" "$DELAI_DEMARRAGE"; then
        log_erreur "Le dashboard ne répond pas. Dernières lignes du journal :"
        "${COMPOSE[@]}" logs --tail 40 app >&2 || true
        abandonner "Déploiement Docker en échec."
    fi
}

# --- Mode local ---------------------------------------------------------------

version_python_acceptee() {
    "$@" -c 'import sys; sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 14) else 1)' 2>/dev/null
}

# Cherche un Python 3.12 à 3.14. Sous Windows, « python3 » n'existe pas
# toujours : on essaie aussi « python » et le lanceur « py -3 ».
trouver_python() {
    local candidat
    for candidat in python3.12 python3.13 python3.14 python3 python; do
        if commande_existe "$candidat" && version_python_acceptee "$candidat"; then
            PYTHON_SYSTEME=("$candidat")
            return 0
        fi
    done
    if commande_existe py && version_python_acceptee py -3; then
        PYTHON_SYSTEME=(py -3)
        return 0
    fi
    return 1
}

# Active l'environnement virtuel. Son script d'activation est dans bin/
# sous Linux et macOS, dans Scripts/ sous Windows.
activer_venv() {
    local script=""
    if [[ -f "${RACINE}/.venv/bin/activate" ]]; then
        script="${RACINE}/.venv/bin/activate"
    elif [[ -f "${RACINE}/.venv/Scripts/activate" ]]; then
        script="${RACINE}/.venv/Scripts/activate"
    else
        return 1
    fi
    # Le script d'activation lit des variables parfois non définies.
    set +u
    # shellcheck disable=SC1090  # chemin connu seulement à l'exécution
    source "$script"
    set -u
}

preparer_venv() {
    # Un environnement existant mais inutilisable (dossier déplacé, Python
    # désinstallé, version trop ancienne) est recréé.
    if activer_venv && version_python_acceptee python; then
        log_info "Environnement virtuel existant réutilisé (.venv)."
    else
        trouver_python || abandonner "Python 3.12 à 3.14 est introuvable. Installez-le (https://www.python.org/downloads/) ou utilisez Docker : ./deploy.sh docker"
        log_info "Création de l'environnement virtuel avec $("${PYTHON_SYSTEME[@]}" --version 2>&1)…"
        rm -rf "${RACINE}/.venv"
        "${PYTHON_SYSTEME[@]}" -m venv "${RACINE}/.venv" \
            || abandonner "Impossible de créer l'environnement virtuel (sous Debian/Ubuntu : sudo apt install python3-venv)."
        activer_venv || abandonner "Environnement virtuel créé mais impossible à activer."
    fi

    # Les dépendances ne sont réinstallées que si requirements.txt a changé :
    # l'empreinte du fichier est gardée dans l'environnement.
    local empreinte temoin
    empreinte="$(empreinte_sha256 "${RACINE}/requirements.txt")"
    temoin="${RACINE}/.venv/.requirements.sha256"
    if [[ -f "$temoin" ]] && [[ "$(cat "$temoin")" == "$empreinte" ]]; then
        log_info "Dépendances déjà installées."
    else
        log_info "Installation des dépendances Python…"
        export PIP_DEFAULT_TIMEOUT=60 PIP_RETRIES=10
        python -m pip install --quiet --upgrade pip \
            || log_alerte "Mise à jour de pip impossible : la version présente est conservée."
        reessayer 3 python -m pip install --quiet -r "${RACINE}/requirements.txt" \
            || abandonner "L'installation des dépendances a échoué (réseau ? droits d'écriture ?)."
        echo "$empreinte" > "$temoin"
        log_ok "Dépendances installées."
    fi
}

# Le numéro enregistré ne suffit pas : après un redémarrage de la machine, le
# système peut l'avoir donné à un autre programme, qu'il ne faut pas arrêter.
instance_locale_active() {
    local pid
    [[ -f "$FICHIER_PID" ]] || return 1
    pid="$(cat "$FICHIER_PID")"
    kill -0 "$pid" 2>/dev/null || return 1
    case "$(commande_du_processus "$pid")" in
        *streamlit*main.py*) return 0 ;;
        *)                   return 1 ;;
    esac
}

arreter_local() {
    local pid attente=0
    if instance_locale_active; then
        pid="$(cat "$FICHIER_PID")"
        log_info "Arrêt du dashboard local (processus ${pid})…"
        # Demande d'arrêt propre d'abord ; arrêt forcé après 10 secondes.
        kill "$pid" 2>/dev/null || true
        while kill -0 "$pid" 2>/dev/null && (( attente < 10 )); do
            sleep 1
            attente=$(( attente + 1 ))
        done
        kill -9 "$pid" 2>/dev/null || true
        log_ok "Dashboard local arrêté."
    fi
    rm -f "$FICHIER_PID" "$FICHIER_PORT"
}

deployer_local() {
    preparer_venv

    if [[ "$LANCER_PIPELINE" -eq 1 ]]; then
        log_info "Exécution du pipeline de données…"
        if bash "${RACINE}/pipeline/run_pipeline.sh"; then
            log_ok "Données à jour."
        else
            log_alerte "Le pipeline a échoué (réseau indisponible ?)."
            log_alerte "Le dashboard démarre quand même, avec les dernières données valides ou l'instantané de secours."
        fi
    else
        log_info "Pipeline ignoré (--sans-pipeline)."
    fi

    mkdir -p "$DOSSIER_EXECUTION"
    # Dès que Streamlit est lancé, Ctrl+C doit l'arrêter avec le script.
    trap 'echo; arreter_local; exit 0' INT TERM
    local essai=1 pid etat
    while true; do
        log_info "Démarrage de Streamlit sur le port ${PORT}…"
        nohup python -m streamlit run "${RACINE}/app/main.py" \
            --server.address="$ADRESSE_ECOUTE" \
            --server.port="$PORT" >> "${DOSSIER_LOGS}/app.log" 2>&1 &
        pid="$!"
        echo "$pid" > "$FICHIER_PID"
        echo "$PORT" > "$FICHIER_PORT"

        etat=0
        attendre_http "http://${ADRESSE_TEST}:${PORT}/_stcore/health" "$DELAI_DEMARRAGE" "$pid" || etat=$?
        [[ "$etat" -eq 0 ]] && return 0

        # Code 2 : Streamlit s'est arrêté tout seul. Le plus souvent, un
        # autre programme a pris le port entre notre test et le démarrage :
        # on réessaie sur le port libre suivant.
        if [[ "$etat" -eq 2 ]] && (( essai < ESSAIS_PORT )); then
            essai=$(( essai + 1 ))
            PORT="$(premier_port_libre $(( PORT + 1 )))" || break
            export PORT
            log_alerte "Streamlit n'a pas pu démarrer (port pris ?) : nouvel essai sur le port ${PORT}."
            continue
        fi
        break
    done

    log_erreur "Le dashboard ne répond pas. Dernières lignes du journal :"
    tail -n 30 "${DOSSIER_LOGS}/app.log" >&2 || true
    arreter_local
    abandonner "Déploiement local en échec."
}

# --- Commandes annexes --------------------------------------------------------

commande_stop() {
    arreter_local
    arreter_docker
    log_ok "Plus aucune instance du dashboard ne tourne."
}

commande_status() {
    local actif=0
    if instance_locale_active; then
        log_ok "Mode local : actif (processus $(cat "$FICHIER_PID"), port $(cat "$FICHIER_PORT" 2>/dev/null || echo '?'))."
        actif=1
    fi
    if docker_disponible && detecter_compose && instance_docker_active; then
        log_ok "Mode Docker : actif."
        "${COMPOSE[@]}" ps app
        actif=1
    fi
    if [[ "$actif" -eq 0 ]]; then
        log_info "Le dashboard ne tourne pas. Lancez ./deploy.sh"
        return 1
    fi
}

commande_logs() {
    if docker_disponible && detecter_compose && instance_docker_active; then
        "${COMPOSE[@]}" logs --tail 100 app
    elif [[ -f "${DOSSIER_LOGS}/app.log" ]]; then
        tail -n 100 "${DOSSIER_LOGS}/app.log"
    else
        log_info "Aucun journal pour l'instant."
    fi
}

# Adresse de cette machine sur le réseau local (au mieux, selon le système).
adresse_reseau() {
    local adresse=""
    if commande_existe hostname; then
        adresse="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
    fi
    if [[ -z "$adresse" ]] && commande_existe ipconfig; then
        adresse="$(ipconfig getifaddr en0 2>/dev/null || true)"
    fi
    echo "$adresse"
}

afficher_bilan() {
    local mode="$1" ip=""
    echo
    echo "================================================================"
    echo "  Dashboard déployé (mode ${mode})"
    echo
    echo "  Ouvrez :   http://localhost:${PORT}"
    if [[ "$ADRESSE_ECOUTE" == "0.0.0.0" ]]; then
        ip="$(adresse_reseau)"
        [[ -n "$ip" ]] && echo "  Réseau :   http://${ip}:${PORT}"
    fi
    echo
    echo "  Arrêter :  ./deploy.sh stop"
    echo "  État :     ./deploy.sh status"
    echo "  Journaux : ./deploy.sh logs"
    echo "================================================================"
}

# --- Programme principal ------------------------------------------------------

case "$COMMANDE" in
    stop)   commande_stop;   exit 0 ;;
    status) commande_status; exit $? ;;
    logs)   commande_logs;   exit 0 ;;
esac

# Tout ce qui s'affiche est aussi ajouté au journal de déploiement.
# Ctrl+C est envoyé à tous les programmes du terminal : « tee » doit l'ignorer,
# sinon il s'arrête le premier et le script ne peut plus rien écrire ni
# terminer proprement. Il s'arrête de lui-même à la fin du script.
mkdir -p "$DOSSIER_LOGS"
exec > >(trap '' INT TERM; exec tee -a "${DOSSIER_LOGS}/deploy.log") 2>&1

log_info "=== Déploiement immo-dashboard ($(detecter_os), $(uname -m)) ==="

# 1. Configuration : .env est créé à partir du modèle au premier lancement.
if [[ ! -f "${RACINE}/.env" ]]; then
    cp "${RACINE}/.env.example" "${RACINE}/.env"
    log_info "Fichier .env créé à partir de .env.example."
fi
charger_env "${RACINE}/.env"

exiger_commande curl "curl est requis pour télécharger les données et tester le dashboard."

# Python écrit en UTF-8 sur tous les systèmes (Windows a un autre défaut).
export PYTHONUTF8=1

PORT="${PORT_DEMANDE:-${PORT:-8501}}"
ADRESSE_ECOUTE="${ADRESSE_ECOUTE:-127.0.0.1}"
if ! [[ "$PORT" =~ ^[0-9]+$ ]] || (( PORT < 1024 || PORT > 65535 )); then
    abandonner "Port invalide : « ${PORT} ». Choisissez un nombre entre 1024 et 65535 (en dessous de 1024, il faudrait les droits administrateur)." 2
fi
# Adresse utilisée pour tester le dashboard depuis cette machine.
case "$ADRESSE_ECOUTE" in
    0.0.0.0|127.0.0.1|localhost) ADRESSE_TEST="127.0.0.1" ;;
    *)                           ADRESSE_TEST="$ADRESSE_ECOUTE" ;;
esac

# 2. Choix du mode.
MODE_DEMANDE="$MODE"
if [[ "$MODE" == "auto" ]]; then
    if docker_disponible && detecter_compose; then
        MODE="docker"
        log_info "Docker est disponible : déploiement dans un conteneur."
    else
        MODE="local"
        log_info "Docker est indisponible : déploiement dans un environnement virtuel Python."
    fi
elif [[ "$MODE" == "docker" ]]; then
    if ! docker_disponible; then
        expliquer_docker_indisponible
        abandonner "Mode docker impossible. Essayez : ./deploy.sh local"
    fi
    detecter_compose || abandonner "Docker Compose est introuvable ou trop ancien : https://docs.docker.com/compose/install/"
fi

# L'image se construit avant d'arrêter l'instance en place : un échec ne coupe
# pas un dashboard qui fonctionne. En mode auto, le mode local prend le relais.
if [[ "$MODE" == "docker" ]] && ! construire_image; then
    [[ "$MODE_DEMANDE" == "auto" ]] \
        || abandonner "La construction de l'image a échoué. Essayez : ./deploy.sh local"
    log_alerte "La construction de l'image a échoué : bascule en mode local."
    MODE="local"
fi

# 3. Une instance précédente est arrêtée : relancer le script ne crée pas
#    de doublon et ne bute pas sur son propre port.
arreter_local
arreter_docker

# 4. Si le port est pris par un autre programme, on prend le suivant libre.
PORT_LIBRE="$(premier_port_libre "$PORT")" \
    || abandonner "Aucun port libre entre ${PORT} et $(( PORT + 20 )). Précisez-en un : ./deploy.sh --port <n>"
if [[ "$PORT_LIBRE" != "$PORT" ]]; then
    log_alerte "Le port ${PORT} est déjà utilisé par un autre programme : utilisation du port ${PORT_LIBRE}."
    PORT="$PORT_LIBRE"
fi
export PORT ADRESSE_ECOUTE

# 5. Déploiement.
if [[ "$MODE" == "docker" ]]; then
    deployer_docker
    afficher_bilan "docker"
    log_ok "Déploiement terminé."
else
    deployer_local
    afficher_bilan "local"
    log_ok "Déploiement terminé."
    if [[ "$DETACHE" -eq 0 ]]; then
        # Le script reste au premier plan : Ctrl+C arrête le dashboard.
        log_info "Appuyez sur Ctrl+C pour arrêter le dashboard."
        wait "$(cat "$FICHIER_PID")" 2>/dev/null || true
        arreter_local
    fi
fi

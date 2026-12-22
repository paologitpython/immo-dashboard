#!/usr/bin/env bash
# =============================================================================
# Étape 1 du pipeline : EXTRACTION (source de données -> données brutes)
#
# Télécharge avec curl :
#   - les ventes immobilières DVF géolocalisées (data.gouv.fr), un fichier
#     CSV compressé par département et par année ;
#   - les contours des communes et des arrondissements de Paris (API Géo).
#
# Pourquoi en Bash ? Cette étape ne calcule rien : elle télécharge, réessaie,
# vérifie qu'un fichier existe et qu'il est intact. C'est le terrain du shell
# (curl, gzip, tests sur fichiers), sans dépendance Python à installer.
#
# Contrat avec l'étape suivante :
#   - sortie : <données>/raw/dvf/dvf_<année>_<département>.csv.gz
#              <données>/raw/contours/contours_<département>.geojson
#              <données>/raw/manifeste.csv (inventaire des fichiers)
#   - les ventes sont indispensables : code retour 1 si un seul fichier DVF
#     manque ou est invalide, et l'orchestrateur s'arrête ;
#   - exception : la source ne publie que les cinq dernières années. Une année
#     absente (404) pour tous les départements est signalée puis ignorée ;
#   - les contours changent très rarement : s'ils sont indisponibles,
#     l'étape réussit quand même (avec une alerte) et la transformation
#     reprend les derniers contours connus, fournis avec le dépôt.
# =============================================================================
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib.sh
source "${RACINE}/scripts/lib.sh"

# --- Paramètres (surchargeables par l'environnement ou le fichier .env) -------
charger_env "${RACINE}/.env"

DEPARTEMENTS="${DEPARTEMENTS:-75,77,78,91,92,93,94,95}"
ANNEES="${ANNEES:-2021,2022,2023,2024,2025}"
DOSSIER_DONNEES="${IMMO_DATA_DIR:-${RACINE}/data}"
URL_DVF="${URL_DVF:-https://files.data.gouv.fr/geo-dvf/latest/csv}"
URL_API_GEO="${URL_API_GEO:-https://geo.api.gouv.fr}"

# Durée maximale d'un téléchargement, en secondes. Les fichiers de ventes
# sont gros ; l'API Géo répond en quelques secondes ou pas du tout, et il
# est inutile de l'attendre longtemps puisqu'un repli existe.
DELAI_DVF="${DELAI_DVF:-600}"
DELAI_CONTOURS="${DELAI_CONTOURS:-60}"

DOSSIER_BRUT="${DOSSIER_DONNEES}/raw"
MANIFESTE="${DOSSIER_BRUT}/manifeste.csv"

# Colonnes que l'étape de nettoyage lit (COLONNES_LUES dans nettoyage.py) :
# si l'une manque, le fichier est rejeté ici plutôt que de faire planter
# Python plus loin. Un test vérifie que les deux listes restent identiques.
COLONNES_ATTENDUES="id_mutation date_mutation nature_mutation valeur_fonciere adresse_numero adresse_nom_voie code_postal code_commune nom_commune code_departement lot1_numero code_type_local surface_reelle_bati nombre_pieces_principales longitude latitude"

FORCER=0

afficher_aide() {
    cat <<AIDE
Usage : pipeline/extraction.sh [--force] [--help]

Télécharge les données brutes (ventes DVF et contours géographiques).

Options :
  --force   retélécharge même les fichiers déjà présents et valides
  --help    affiche cette aide

Variables d'environnement (ou fichier .env) :
  DEPARTEMENTS   départements, séparés par des virgules  (${DEPARTEMENTS})
  ANNEES         années, séparées par des virgules        (${ANNEES})
  IMMO_DATA_DIR  dossier des données                      (${DOSSIER_DONNEES})
AIDE
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --force)   FORCER=1 ;;
        -h|--help) afficher_aide; exit 0 ;;
        *)         afficher_aide >&2; abandonner "Option inconnue : $1" 2 ;;
    esac
    shift
done

# --- Fonctions ----------------------------------------------------------------

DELAI_FIGE="${DELAI_FIGE:-10}"

# telecharger <url> <destination> <durée maximale en secondes>
# Écrit d'abord dans un fichier « .partiel », renommé seulement si le
# téléchargement réussit : une coupure réseau ne laisse jamais un fichier
# tronqué à la place du bon.
# Code retour : 0 succès, 4 fichier absent de la source (404), 1 autre échec.
telecharger() {
    local url="$1"
    local destination="$2"
    local delai="$3"
    local partiel="${destination}.partiel"
    local code_http essai

    # « curl --retry » ne réessaie ni une connexion refusée ni une connexion
    # coupée. Sur 48 fichiers, un tel incident n'est pas rare : on réessaie
    # donc ici, quelle que soit l'erreur, sauf si le fichier n'existe pas.
    # Une connexion peut aussi se figer sans se couper : on l'abandonne dès
    # qu'elle ne reçoit presque plus rien pendant DELAI_FIGE secondes.
    for essai in 1 2 3 4 5; do
        if code_http="$(curl --fail --location --silent \
                --connect-timeout 10 --max-time "$delai" \
                --speed-limit 100 --speed-time "$DELAI_FIGE" \
                --write-out '%{http_code}' \
                --output "$partiel" "$url")"; then
            mv "$partiel" "$destination"
            return 0
        fi
        rm -f "$partiel"
        [[ "$code_http" != "404" ]] || return 4
        [[ "$essai" -eq 5 ]] || sleep 1
    done
    return 1
}

# dvf_est_valide <fichier> : non vide, archive gzip intacte, colonnes présentes.
dvf_est_valide() {
    local fichier="$1"
    local entete colonne

    [[ -s "$fichier" ]] || return 1
    gzip -t "$fichier" 2>/dev/null || return 1

    # « head » ferme le tube après une ligne : gzip reçoit alors un signal
    # d'arrêt, ce qui est normal ; « || true » évite que pipefail y voie
    # une erreur.
    entete="$(gzip -dc "$fichier" 2>/dev/null | head -n 1 || true)"
    # Un fichier produit sous Windows termine ses lignes par un retour
    # chariot : sans ce retrait, la dernière colonne ne serait pas reconnue.
    entete="${entete%$'\r'}"
    for colonne in $COLONNES_ATTENDUES; do
        case ",${entete}," in
            *",${colonne},"*) ;;
            *) log_alerte "Colonne absente dans $(basename "$fichier") : ${colonne}"
               return 1 ;;
        esac
    done
    return 0
}

# contours_valides <fichier> : non vide et au format GeoJSON attendu.
contours_valides() {
    local fichier="$1"
    [[ -s "$fichier" ]] || return 1
    grep -q '"FeatureCollection"' "$fichier" || return 1
    grep -q '"coordinates"' "$fichier" || return 1
}

# recuperer <type : dvf|contours> <url> <destination>
# Réutilise le fichier local s'il est valide, sinon le télécharge et le
# vérifie. Affiche « cache » ou « telecharge » ; en cas d'échec, code retour 4
# si le fichier n'existe pas à la source, 1 sinon.
recuperer() {
    local type="$1" url="$2" destination="$3"
    local verifier="dvf_est_valide" delai="$DELAI_DVF" code=0
    if [[ "$type" == "contours" ]]; then
        verifier="contours_valides"
        delai="$DELAI_CONTOURS"
    fi

    if [[ "$FORCER" -eq 0 ]] && "$verifier" "$destination"; then
        echo "cache"
        return 0
    fi
    telecharger "$url" "$destination" "$delai" || code=$?
    if [[ "$code" -eq 0 ]] && "$verifier" "$destination"; then
        echo "telecharge"
        return 0
    fi
    # Échec : on ne supprime le fichier local que s'il est invalide. Un
    # ancien fichier intact (cas de --force sans réseau) est conservé.
    "$verifier" "$destination" || rm -f "$destination"
    [[ "$code" -eq 4 ]] && return 4
    return 1
}

# Les fichiers sont petits et nombreux : en récupérer huit à la fois divise le
# temps d'attente par plus de deux. Chaque tâche écrit « <code retour> <statut> »
# dans un fichier, que la boucle principale relit ensuite dans l'ordre.
TELECHARGEMENTS_SIMULTANES=8
nb_taches=0

# lancer_recuperation <type> <url> <destination> : « recuperer » en arrière-plan.
lancer_recuperation() {
    local destination="$3"
    {
        code=0
        statut="$(recuperer "$@")" || code=$?
        echo "$code $statut" > "${DOSSIER_RESULTATS}/$(basename "$destination")"
    } &
    nb_taches=$(( nb_taches + 1 ))
    if (( nb_taches % TELECHARGEMENTS_SIMULTANES == 0 )); then
        wait
    fi
}

# lire_resultat <destination> : affiche le statut et rend le code retour.
lire_resultat() {
    local code statut
    read -r code statut < "${DOSSIER_RESULTATS}/$(basename "$1")" || return 1
    echo "$statut"
    return "$code"
}

# --- Programme principal ------------------------------------------------------

exiger_commande curl "Installez curl (il est fourni avec Git Bash, macOS et la plupart des Linux)."
exiger_commande gzip "Installez gzip."

mkdir -p "${DOSSIER_BRUT}/dvf" "${DOSSIER_BRUT}/contours"

log_info "Extraction vers ${DOSSIER_BRUT}"
log_info "Départements : ${DEPARTEMENTS} | années : ${ANNEES}"

# Les listes « 75,77,78 » deviennent « 75 77 78 » pour les boucles for.
liste_departements="$(echo "$DEPARTEMENTS" | tr ',' ' ')"
liste_annees="$(echo "$ANNEES" | tr ',' ' ')"

date_extraction="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
manifeste_temporaire="${MANIFESTE}.partiel"
DOSSIER_RESULTATS="$(mktemp -d)"
trap 'rm -rf "$manifeste_temporaire" "$DOSSIER_RESULTATS"' EXIT
echo "fichier,type,source,octets,lignes,sha256,statut,date_extraction" > "$manifeste_temporaire"

nb_ok=0
nb_ventes=0               # fichiers de ventes valides
nb_echecs=0               # fichiers de ventes manquants : bloquant
annees_absentes=""        # années que la source ne publie plus : non bloquant
nb_contours_manquants=0   # contours manquants : non bloquant

# Adresses des fichiers. Pour Paris, l'API Géo donne les 20 arrondissements
# (DVF y range les ventes par arrondissement) ; ailleurs, les communes.
url_ventes() {
    echo "${URL_DVF}/$1/departements/$2.csv.gz"
}

url_contours() {
    if [[ "$1" == "75" ]]; then
        echo "${URL_API_GEO}/communes?type=arrondissement-municipal&codeDepartement=75&format=geojson&geometry=contour&fields=nom,code,population"
    else
        echo "${URL_API_GEO}/departements/$1/communes?format=geojson&geometry=contour&fields=nom,code,population"
    fi
}

# Récupération de tous les fichiers, huit à la fois.
for annee in $liste_annees; do
    for departement in $liste_departements; do
        lancer_recuperation dvf "$(url_ventes "$annee" "$departement")" \
            "${DOSSIER_BRUT}/dvf/dvf_${annee}_${departement}.csv.gz"
    done
done
for departement in $liste_departements; do
    lancer_recuperation contours "$(url_contours "$departement")" \
        "${DOSSIER_BRUT}/contours/contours_${departement}.geojson"
done
wait

# 1) Ventes DVF : un fichier par année et par département.
for annee in $liste_annees; do
    nb_trouves=0
    nb_absents=0
    for departement in $liste_departements; do
        url="$(url_ventes "$annee" "$departement")"
        fichier="${DOSSIER_BRUT}/dvf/dvf_${annee}_${departement}.csv.gz"

        if statut="$(lire_resultat "$fichier")"; then
            # Nombre de ventes brutes : toutes les lignes sauf l'en-tête.
            lignes="$(gzip -dc "$fichier" | wc -l | tr -d '[:space:]')"
            lignes=$(( lignes - 1 ))
            echo "dvf/$(basename "$fichier"),dvf,${url},$(taille_fichier "$fichier"),${lignes},$(empreinte_sha256 "$fichier"),${statut},${date_extraction}" >> "$manifeste_temporaire"
            log_ok "DVF ${annee} / ${departement} : ${lignes} lignes (${statut})"
            nb_ok=$(( nb_ok + 1 ))
            nb_trouves=$(( nb_trouves + 1 ))
        elif [[ $? -eq 4 ]]; then
            log_alerte "DVF ${annee} / ${departement} : absent de la source (${url})"
            nb_absents=$(( nb_absents + 1 ))
        else
            log_erreur "DVF ${annee} / ${departement} : échec (${url})"
            nb_echecs=$(( nb_echecs + 1 ))
        fi
    done
    # Absente partout, l'année n'est pas (ou plus) publiée. Absente pour une
    # partie des départements seulement, elle donnerait des totaux faux.
    if [[ "$nb_absents" -gt 0 ]] && [[ "$nb_absents" -eq $(( $(wc -w <<< "$liste_departements") )) ]]; then
        annees_absentes="${annees_absentes} ${annee}"
    else
        nb_echecs=$(( nb_echecs + nb_absents ))
    fi
    nb_ventes=$(( nb_ventes + nb_trouves ))
done

# 2) Contours géographiques : un fichier par département.
for departement in $liste_departements; do
    url="$(url_contours "$departement")"
    fichier="${DOSSIER_BRUT}/contours/contours_${departement}.geojson"

    if statut="$(lire_resultat "$fichier")"; then
        # Une zone = une occurrence de « "code": » dans le GeoJSON.
        zones="$(grep -o '"code":' "$fichier" | wc -l | tr -d '[:space:]')"
        echo "contours/$(basename "$fichier"),contours,\"${url}\",$(taille_fichier "$fichier"),${zones},$(empreinte_sha256 "$fichier"),${statut},${date_extraction}" >> "$manifeste_temporaire"
        log_ok "Contours ${departement} : ${zones} zones (${statut})"
        nb_ok=$(( nb_ok + 1 ))
    else
        log_alerte "Contours ${departement} : indisponibles (${url})"
        nb_contours_manquants=$(( nb_contours_manquants + 1 ))
    fi
done

# Bilan : awk additionne la colonne « lignes » des fichiers DVF du manifeste.
total_lignes="$(awk -F',' '$2 == "dvf" { somme += $5 } END { print somme + 0 }' "$manifeste_temporaire")"
log_info "Bilan : ${nb_ok} fichiers valides, ${nb_echecs} échecs, ${total_lignes} lignes DVF brutes"

if [[ "$nb_echecs" -gt 0 ]]; then
    abandonner "Extraction incomplète : ${nb_echecs} fichier(s) de ventes manquant(s)." 1
fi
if [[ "$nb_ventes" -eq 0 ]]; then
    abandonner "Aucune des années demandées (${ANNEES}) n'est publiée par la source." 1
fi

# Le nettoyage lit les fichiers inscrits au manifeste, et eux seuls : il n'est
# remplacé qu'après une extraction réussie.
mv "$manifeste_temporaire" "$MANIFESTE"
log_info "Manifeste : ${MANIFESTE}"

if [[ -n "$annees_absentes" ]]; then
    log_alerte "Années non publiées par la source, ignorées :${annees_absentes}. Ajustez ANNEES dans .env."
fi
if [[ "$nb_contours_manquants" -gt 0 ]]; then
    log_alerte "${nb_contours_manquants} fichier(s) de contours indisponible(s) : la transformation reprendra les derniers contours connus."
fi
log_ok "Extraction terminée."

# Feuille de route

Ce document dit où va le projet, ce qui est fait, ce qui reste, et pourquoi
chaque choix technique a été pris. Il relie chaque étape au cours
« Ingénierie du code » (R. Rahari, M2 MoSEF).

- [1. Vision du produit](#1-vision-du-produit)
- [2. Backlog](#2-backlog)
- [3. Versions](#3-versions)
- [4. Du cours au projet](#4-du-cours-au-projet)
- [5. Écarts assumés par rapport au cours](#5-écarts-assumés-par-rapport-au-cours)
- [6. Journal des décisions](#6-journal-des-décisions)
- [7. Risques](#7-risques)

## 1. Vision du produit

**Pitch** (format du cours, chapitre 3, p. 50) :

> **Pour** les particuliers **qui veulent** acheter un logement en
> Île-de-France sans connaître les prix de chaque commune, **immo-dashboard
> est un** tableau de bord **qui** montre en un coup d'œil où le mètre carré
> est le plus cher, le moins cher, et comment il évolue, à partir des ventes
> réellement conclues.

**Persona.** Camille, 31 ans, premier achat, budget de 320 000 €. Elle
travaille à Paris et hésite entre un deux-pièces en petite couronne et une
maison plus loin. Les annonces lui donnent des prix demandés, pas des prix
réellement payés.

**Ce que le projet n'est pas.** Ni un outil d'estimation d'un bien précis, ni
un assistant auquel on pose des questions : c'est un tableau de bord, que
l'on lit.

**Priorité.** Un outil d'aide à la décision n'a de valeur que s'il est
disponible. L'application reste donc simple, et l'effort porte sur le
déploiement, la portabilité et la documentation.

## 2. Backlog

Récits utilisateur au format « En tant que…, je veux…, afin de… » (chapitre 3,
p. 53), classés par priorité.

| N° | Récit | État |
|---|---|---|
| US1 | En tant qu'utilisateur, je veux déployer avec `git clone` puis `./deploy.sh`, afin de lancer l'application sans aide. | Fait |
| US2 | En tant qu'utilisateur, je veux que le déploiement marche sous Linux, macOS et Windows, afin de ne pas dépendre de ma machine. | Fait, vérifié par la CI |
| US3 | En tant qu'acheteur, je veux voir le prix médian au m² de ma zone, afin de situer mon budget. | Fait |
| US4 | En tant qu'acheteur, je veux connaître les zones les plus chères et les moins chères, afin d'orienter ma recherche. | Fait |
| US5 | En tant qu'acheteur, je veux une carte interactive des prix, afin de comparer des communes voisines. | Fait |
| US6 | En tant qu'acheteur, je veux voir l'évolution des prix, afin de savoir si le marché monte ou baisse. | Fait |
| US7 | En tant qu'exploitant, je veux que l'application démarre même sans réseau, afin de ne jamais montrer une page d'erreur. | Fait (instantané de secours) |
| US8 | En tant qu'exploitant, je veux savoir quelle étape du pipeline a échoué, afin de corriger vite. | Fait (codes retour, journaux) |
| US9 | En tant que contributeur, je veux que chaque modification soit testée automatiquement, afin de ne rien casser. | Fait (GitHub Actions) |
| US10 | En tant que visiteur, je veux consulter le dashboard en ligne, afin de le voir sans rien installer. | Fait ([démonstration](https://immo-dashboard-6cr9.onrender.com)) |
| US13 | En tant qu'acheteur, je veux saisir mon budget et la surface souhaitée, afin de ne voir que les zones à ma portée. | Fait |
| US11 | En tant qu'acheteur, je veux filtrer par nombre de pièces sur la carte, afin d'affiner ma recherche. | Plus tard |
| US12 | En tant qu'acheteur, je veux comparer aux loyers, afin d'arbitrer entre achat et location. | Plus tard |

**Définition de « terminé »** (chapitre 3, p. 55), reprise dans le modèle de
pull request : `./deploy.sh` fonctionne, les tests passent, `shellcheck` et
`ruff` ne signalent rien, la documentation est à jour, aucun secret n'entre
dans le dépôt.

## 3. Versions

### v1.0 : produit minimum viable

Le plus petit ensemble qui répond au besoin (chapitre 3, p. 57).

| Étape | Branche | Contenu |
|---|---|---|
| 0 | `main` | Dépôt, pitch, `.gitignore`, `.gitattributes` |
| 1 | `feature/pipeline-extraction` | Extraction en Bash, fonctions communes |
| 2 | `feature/pipeline-traitement` | Nettoyage, transformation, orchestrateur, contrat, instantané |
| 3 | `feature/dashboard` | Application Streamlit, six pages |
| 4 | `feature/deploiement` | Dockerfile, Docker Compose, `deploy.sh` |
| 5 | `feature/qualite-ci` | Tests, GitHub Actions, `render.yaml` |
| 6 | `feature/documentation` | README, cette feuille de route, rapport |
| 7 | `develop` vers `main` | Version livrable, étiquette `v1.0.0` |

### v1.1 : fiabilité et filtre par budget

| Branche | Contenu |
|---|---|
| `feature/fiabilite-deploiement` | Test de port borné, arrêt propre, reprise après une coupure réseau |
| `feature/docker-robuste` | Détection des Docker inutilisables, reprise des téléchargements, proxy |
| `feature/fiabilite-pipeline` | Années retirées par la source, périmètre respecté |
| `feature/telechargements-paralleles` | Huit téléchargements à la fois, connexions figées abandonnées |
| `feature/justesse-dashboard` | Variations à composition constante, classements corrigés |
| `feature/filtre-budget` | Carte filtrée selon le budget et la surface (US13) |
| `feature/dependances-figees` | Dépendances indirectes figées |

### v2.0 : interface 3D

| Branche | Contenu |
|---|---|
| `feature/interface-3d` | Interface React et Three.js à la place de Streamlit, serveur Python sans dépendance web, comparaison de deux communes |

### Pistes

- Carte filtrable par nombre de pièces (US11).
- Données de loyers pour comparer achat et location (US12).
- Mise à jour automatique de l'instantané par une pull request mensuelle.
- Image Docker plus légère (581 Mo aujourd'hui, contre 849 Mo en v1.1, surtout des bibliothèques).

## 4. Du cours au projet

Pour chaque notion du cours : où elle sert dans le dépôt, et pourquoi. Les
pages renvoient aux PDF des chapitres.

### Chapitre 1 : les enjeux du DevOps

| Notion | Où dans le projet | Pourquoi |
|---|---|---|
| Casser le mur entre « dev » et « ops » (p. 16-18) | Un seul dépôt contient le code, son déploiement et sa documentation | Celui qui écrit l'application écrit aussi de quoi la faire tourner ailleurs |
| Architecture applicative (p. 27) | `pipeline/` : extraction, chargement, transformation, exposition | Le projet suit ce schéma étape par étape |
| Client-serveur (p. 31) | `app/serveur.py` est le serveur, le navigateur le client | Explique l'adresse d'écoute et le port |
| Cloud ou serveur interne (p. 32-33) | `./deploy.sh` (serveur interne) et `render.yaml` (cloud) | La même image Docker sert les deux |
| Le déploiement local pose des problèmes de portabilité (p. 35-39, quiz p. 58) | Mode Docker par défaut, mode local en repli | Docker règle la portabilité ; le mode local reste possible sans Docker |
| Le shell, interface avec le noyau (p. 56-57) | Tous les scripts commencent par `#!/usr/bin/env bash` | On précise quel shell exécute le script |

### Chapitre 2 : administration système et scripts

| Notion | Où dans le projet | Pourquoi |
|---|---|---|
| Arborescence et chemins (p. 5-8) | `RACINE="$(cd "$(dirname ...)" && pwd)"` dans chaque script | Le script marche quel que soit le dossier d'où on le lance |
| Utilisateurs, `root`, `sudo` (p. 13-20) | `USER immo` dans le `Dockerfile` | Une faille dans l'application ne donne pas les droits administrateur |
| Droits `rwx`, `chmod`, `ls -l` (p. 21-32) | Scripts en 755 dans Git, `chmod a+rX` dans l'image, `/donnees` seul dossier inscriptible | Sans le droit `x`, `./deploy.sh` répond « Permission denied » |
| Gestionnaire de paquets (p. 33-35) | `apt-get install curl` dans le `Dockerfile`, `pip` pour Python | Des versions compatibles et figées |
| Réseau, adresse IP, ports (p. 37-43) | `ADRESSE_ECOUTE`, `PORT`, publication `127.0.0.1:8501:8501` | Décide qui peut joindre le dashboard |
| `curl` pour appeler une API (p. 53) | `pipeline/extraction.sh`, `scripts/healthcheck.sh` | Télécharger les données et tester que le dashboard répond |
| Rendre un script exécutable (p. 55-56) | `chmod +x`, vérifié par un test | Le test final est `./deploy.sh`, pas `bash deploy.sh` |
| Variables d'environnement (p. 59-61) | `.env`, `PORT`, `IMMO_DATA_DIR`, `PYTHONUTF8` | Rien n'est écrit en dur pour une machine |
| Variables et arguments `$1`, `$@`, `$?` (p. 62-69) | Options de `deploy.sh`, codes retour du pipeline | Le code retour est le connecteur entre les étapes |
| `if`, `elif`, `case` (p. 70-78) | Choix du mode, lecture des options | `case` rend la liste des options lisible |
| Boucles `for` et `while` (p. 79-82) | Boucle sur les années et les départements, attente du dashboard | Une seule écriture pour 40 téléchargements |
| Fonctions et `source` (p. 83-84) | `scripts/lib.sh`, chargé par tous les scripts | Le code commun n'est écrit qu'une fois |

### Chapitre 3 : scripts avancés, Python, Git, Docker

| Notion | Où dans le projet | Pourquoi |
|---|---|---|
| Tests sur fichiers `-f`, `-s`, `-d` (p. 13) | Validation des téléchargements | Un `curl` raté laisse un fichier vide : `-s` le détecte |
| Tests sur chaînes `-z`, `-n`, `=~` (p. 14-15) | Validation du port, lecture de `.env` | Refuser une entrée invalide avec un message clair |
| Tube `\|` et redirections `>`, `>>` (p. 17-19) | `gzip -dc \| head`, `tee -a logs/deploy.log` | Chaîner des outils simples, garder une trace |
| `awk` (p. 20-25) | Total des lignes dans le manifeste, lecture d'une empreinte | Une somme sur une colonne sans lancer Python |
| Lancer Python depuis le shell (p. 31-35) | `run_pipeline.sh` lance `python -m pipeline.nettoyage` | Le shell orchestre, Python calcule |
| Environnement virtuel, `requirements.txt` (p. 36-41) | Mode local de `deploy.sh` | Dépendances isolées, sans droits administrateur |
| Agilité : pitch, récits, MVP (p. 46-58) | Sections 1 à 3 de ce document | Ne construire que ce qui répond au besoin |
| Environnements dev, test, production (p. 59) | Branches `feature/*`, `develop`, `main` | `main` est la version en production |
| Risques d'un déploiement sans test (p. 60-62) | GitHub Actions avant toute mise en ligne | Render ne déploie que si les contrôles passent |
| Monitoring (p. 63) | `HEALTHCHECK`, `./deploy.sh status`, journaux | Savoir si l'application répond vraiment |
| GitFlow (p. 68, 77-87) | `main`, `develop`, `feature/*`, fusions sans avance rapide | Chaque fonctionnalité reste visible dans l'historique |
| Pull request et relecture (p. 107-114) | Une pull request par fonctionnalité | Trace de ce qui a été ajouté et vérifié |
| `git clone` récupère la branche par défaut (p. 122) | `main` ne reçoit que des versions qui fonctionnent | C'est elle que l'on clone |
| Conteneur ou machine virtuelle (p. 127-129) | Image `python:3.12-slim` | Le conteneur partage le noyau : léger et rapide |
| Docker règle la portabilité (p. 130) | `Dockerfile`, `docker-compose.yml` | Même environnement sur toutes les machines |
| `FROM`, `COPY`, `RUN`, `ENTRYPOINT` (p. 136-147) | `Dockerfile` | Même structure que l'exemple VeLibre du cours |
| `install.sh` et `launch.sh` (p. 148-149) | `deploy.sh` les réunit en une commande | Un seul script à lancer |
| Montage de données dans le conteneur (p. 149) | Volume nommé `donnees` | Voir l'écart n° 4 ci-dessous |

## 5. Écarts assumés par rapport au cours

Les supports de cours servent à apprendre une notion à la fois. Sur six
points, le projet fait volontairement autrement.

1. **Comparer des nombres.** Le cours écrit `[[ $balance < 0 ]]`
   (chapitre 2, p. 71). Entre doubles crochets, `<` compare des textes :
   `[[ 10 < 9 ]]` est vrai. Le projet utilise `(( ))` ou `-lt`, comme le
   corrige le chapitre 3 (p. 11-12).
2. **Activer un environnement virtuel.** Le cours donne
   `source .venv/Scripts/activate` (chapitre 1, p. 37), valable sous Windows
   seulement. `deploy.sh` teste `bin/activate` puis `Scripts/activate`.
3. **Version de Python.** Le cours part de `python:3.7` (chapitre 3, p. 144),
   qui n'est plus maintenu. Le projet utilise `python:3.12-slim`.
4. **Données du conteneur.** Le cours monte un dossier de la machine avec
   `--mount type=bind` (chapitre 3, p. 149). Sous Linux, le conteneur écrit
   alors avec un autre utilisateur que le propriétaire du dossier, et sur
   Red Hat ou CentOS, SELinux bloque l'accès. Un volume nommé évite les deux.
5. **Guillemets autour des variables.** Le cours écrit `$1` et `$OUTPUT_PATH`
   sans guillemets (chapitre 3, p. 79). Un chemin avec un espace casse alors
   le script. Toutes les variables du projet sont entre guillemets, et
   `shellcheck` le vérifie.
6. **Arrêter un conteneur.** Le cours utilise `docker kill` (chapitre 3,
   p. 133), qui coupe net. Le projet utilise `docker compose down`, qui
   laisse l'application se fermer, et `exec` dans le point d'entrée pour
   qu'elle reçoive le signal.

`chmod 777`, cité en exemple (chapitre 2, p. 32), n'est utilisé nulle part :
755 suffit pour un script, et le code de l'image est en lecture seule.

## 6. Journal des décisions

| Décision | Alternative écartée | Raison |
|---|---|---|
| Données ouvertes DVF par téléchargement | Scraping de sites d'annonces | Le scraping casse au premier changement de page et enfreint les conditions d'utilisation ; DVF donne les prix réellement payés |
| Île-de-France, par commune | Paris seul ; France entière | 20 zones, c'est peu pour un classement ; la France entière multiplie par douze le temps de pipeline |
| Extraction en Bash | Extraction en Python (`requests`) | Télécharger et vérifier des fichiers est le rôle du shell, sans dépendance à installer |
| Nettoyage et calculs en Python | `awk` | Regrouper les lignes d'une vente et calculer des médianes en `awk` serait illisible |
| Parquet entre les étapes Python | CSV | Typé, compressé, lu en une fraction de seconde |
| Indicateurs calculés à l'avance | Calcul à chaque clic dans le dashboard | Le dashboard lit 2 Mo au lieu de 700 000 ventes : il tient dans 512 Mo de mémoire |
| Ventes d'un seul logement uniquement | Répartir le prix d'une vente groupée | Le prix porte sur toute la vente : le répartir serait inventer des données |
| Médiane et quartiles | Moyenne | Quelques biens d'exception tirent la moyenne vers le haut |
| Variation des prix à répartition constante des ventes | Comparer les médianes brutes de deux années | La médiane régionale monte de 1,9 % entre 2021 et 2025 parce que Paris pèse plus dans les ventes, alors qu'aucun département n'est en hausse ; à répartition constante, elle baisse de 7,1 % |
| Seuil de 30 ventes pour classer une zone | Classer toutes les zones | Avec cinq ventes, une médiane change du tout au tout à la vente suivante |
| Ventes bloquantes, contours non bloquants | Arrêter le pipeline au moindre fichier manquant | Les limites des communes ne changent presque jamais : une API de contours en panne ne doit pas priver le dashboard de ventes fraîches |
| Instantané de secours versionné | Dépendre du réseau au démarrage | L'application doit démarrer quoi qu'il arrive |
| Interface React et Three.js (v2.0) | Streamlit (v1.0 et v1.1), Next.js | Une carte en relief que l'on tourne et qui se transforme d'une page à l'autre est hors de portée de Streamlit ; Next.js ajouterait un serveur Node inutile pour un site statique |
| Site construit versionné dans `app/site` | Construction au déploiement | `./deploy.sh` ne demande ni Node ni npm ; la CI vérifie que le site correspond à ses sources |
| Docker par défaut, environnement virtuel en repli | Un seul des deux | Docker pour la portabilité, le repli pour une machine sans Docker |
| Écoute sur `127.0.0.1` par défaut | `0.0.0.0` | Ne pas exposer l'application au réseau sans décision explicite |
| Render avec `render.yaml` | Réglages manuels dans l'interface | Le serveur se reconstruit à l'identique depuis le dépôt |
| Fusion des pull requests avec un commit de fusion | Fusion en avance rapide ou par rebasage | Garde la forme GitFlow : chaque fonctionnalité reste visible dans l'historique |

## 7. Risques

| Risque | Parade |
|---|---|
| L'API Géo ne répond pas (constaté pendant la recette : 2 fichiers sur 8 en échec) | Les contours ne sont pas bloquants : reprise des derniers contours connus, délai d'attente limité à 60 secondes |
| data.gouv.fr change l'adresse ou le format des fichiers | Contrôle des colonnes à l'extraction ; surveillance mensuelle (`sources.yml`) ; instantané de secours |
| La source retire l'année la plus ancienne (elle n'en garde que cinq) | Une année absente pour tous les départements est signalée et ignorée, sans bloquer le pipeline |
| Réseau instable pendant l'installation | Trois essais, puis bascule de Docker vers le mode local en mode automatique |
| Connexion figée ou coupée pendant un téléchargement | Abandon après 10 s sans données et cinq essais pour les données ; `pip` reprend là où il s'est arrêté |
| Docker muet, trop ancien ou en mode conteneurs Windows | Détecté avant de commencer (20 s au plus), puis bascule en mode local |
| Accès à Internet par un proxy | Adresse du proxy transmise à la construction et au pipeline ; jamais utilisée pour tester le dashboard |
| Réseau à paquets réduits (VPN, partage de connexion, WSL 2) : les téléchargements se figent dans Docker | Second essai de construction avec le réseau de la machine, taille des paquets abaissée à 1400 octets dans `docker-compose.yml` |
| Pas de réseau sur la machine | Le dashboard démarre avec l'instantané |
| Port 8501 déjà pris | `deploy.sh` prend le port libre suivant |
| Docker absent ou arrêté | Bascule en mode local |
| Python trop ancien ou trop récent | `deploy.sh` cherche une version 3.12 à 3.14 et explique quoi installer |
| Script enregistré avec des fins de ligne Windows | `.gitattributes` impose LF ; un test le vérifie |
| Render gratuit : mise en veille après 15 minutes | Le premier affichage prend environ une minute ; précisé dans le README |

# immo-dashboard

[![Intégration continue](https://github.com/paologitpython/immo-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/paologitpython/immo-dashboard/actions/workflows/ci.yml)

**Pour** les particuliers **qui veulent** acheter un logement en Île-de-France
sans connaître les prix de chaque commune, **immo-dashboard est un** tableau de
bord **qui** montre en un coup d'œil où le mètre carré est le plus cher, le
moins cher, et comment il évolue, à partir des ventes réellement conclues.

![Vue d'ensemble du dashboard](docs/images/vue_ensemble.png)

Projet du cours « Ingénierie du code » (R. Rahari, M2 MoSEF, Université
Paris 1 Panthéon-Sorbonne). L'objectif du cours est le **déploiement** : ce
dépôt contient l'application, son pipeline de données, et tout ce qu'il faut
pour la faire tourner sur une autre machine sans aide.

## Déployer en une ligne

```bash
git clone https://github.com/paologitpython/immo-dashboard.git && cd immo-dashboard && ./deploy.sh
```

La même ligne fonctionne sous Linux, macOS et Windows (dans Git Bash ou WSL).

Le script affiche l'adresse à ouvrir, par défaut <http://localhost:8501>.

Il lui faut **soit Docker, soit Python 3.12 à 3.14**. Il choisit seul :
Docker s'il est installé et démarré, sinon un environnement virtuel Python.
Le premier lancement prend quelques minutes, surtout pour télécharger les
bibliothèques et les données. Durées mesurées sur un PC sous Windows (WSL 2) :

| | Docker | Local |
|---|---|---|
| Premier lancement, données complètes | 4 min 20 | moins de 4 min |
| Relance avec `--sans-pipeline` | 10 s | quelques secondes |

Pour voir le dashboard au plus vite, sans télécharger les données :
`./deploy.sh --sans-pipeline`.

## Sommaire

- [Ce que fait l'application](#ce-que-fait-lapplication)
- [Prérequis](#prérequis)
- [Utiliser deploy.sh](#utiliser-deploysh)
- [Configuration](#configuration)
- [Le pipeline de données](#le-pipeline-de-données)
- [Réseau et permissions](#réseau-et-permissions)
- [Démonstration en ligne sur Render](#démonstration-en-ligne-sur-render)
- [Tests et intégration continue](#tests-et-intégration-continue)
- [Structure du dépôt](#structure-du-dépôt)
- [Dépannage](#dépannage)
- [Contribuer](#contribuer)
- [Sources, auteurs](#sources-auteurs)

## Ce que fait l'application

Le dashboard analyse **677 665 ventes** d'appartements et de maisons conclues
en Île-de-France de 2021 à 2025, dans 1 287 communes et arrondissements.
Trois filtres communs à toutes les pages : territoire, type de bien, période.

| Page | Ce qu'on y lit |
|---|---|
| **Vue d'ensemble** | Prix médian au m², nombre de ventes, zone la plus chère et la moins chère, tendance |
| **Carte** | Communes et arrondissements colorés selon le prix ; avec un budget et une surface, seules les zones accessibles restent affichées |
| **Classements** | Zones les plus chères, les moins chères, plus fortes hausses et baisses |
| **Évolution** | Prix et volumes mois par mois, comparaison de communes |
| **Statistiques** | Répartition des prix, effet de la surface et du nombre de pièces |
| **Données et méthode** | Origine des données, règles de nettoyage, téléchargements |

![Carte des prix](docs/images/carte.png)

## Prérequis

| Système | Mode Docker (recommandé) | Mode local |
|---|---|---|
| **Linux** | Docker Engine et le greffon Compose | Python 3.12 à 3.14, `python3-venv`, `curl` |
| **macOS** | Docker Desktop, démarré | Python 3.12 à 3.14 (`brew install python@3.12`) |
| **Windows** | Docker Desktop, démarré | Python 3.12 à 3.14 depuis python.org |

Dans tous les cas : **Git** et **Bash**. Sous Windows, lancez les commandes
dans **Git Bash** (installé avec Git) ou dans WSL, pas dans PowerShell.

## Utiliser deploy.sh

```text
./deploy.sh [mode] [options]
./deploy.sh stop | status | logs
```

| Commande | Effet |
|---|---|
| `./deploy.sh` | Déploie avec Docker s'il est disponible, sinon en local |
| `./deploy.sh docker` | Force le mode Docker |
| `./deploy.sh local` | Force le mode environnement virtuel Python |
| `./deploy.sh stop` | Arrête le dashboard |
| `./deploy.sh status` | Indique s'il tourne |
| `./deploy.sh logs` | Affiche ses journaux |

| Option | Effet |
|---|---|
| `--port 9000` | Change le port (défaut : 8501) |
| `--sans-pipeline` | Ne télécharge pas les données : démarrage en quelques secondes |
| `--detache` | Mode local : rend la main une fois le dashboard démarré |
| `--help` | Affiche l'aide |

### Ce que fait le script, dans l'ordre

1. Crée `.env` à partir de `.env.example` s'il n'existe pas.
2. Choisit le mode et vérifie les prérequis, avec un message qui dit quoi
   installer s'il manque quelque chose.
3. **Mode Docker** : construit l'image, en réessayant si le réseau est
   instable. Si elle ne se construit pas et que le mode n'a pas été imposé,
   passe en mode local.
4. Arrête une instance déjà lancée (le relancer ne crée pas de doublon), puis
   vérifie que le port est libre, sinon prend le suivant.
5. **Mode Docker** : exécute le pipeline dans un conteneur, démarre le
   dashboard.
   **Mode local** : crée `.venv`, installe les dépendances (seulement si
   `requirements.txt` a changé), exécute le pipeline, démarre Streamlit.
6. Attend que le dashboard réponde, puis affiche son adresse.

Si le pipeline échoue (pas de réseau, par exemple), le dashboard démarre
quand même avec un **instantané des données fourni dans le dépôt**.

## Configuration

Tout se règle dans le fichier `.env`, propre à chaque machine et jamais
versionné. Le modèle commenté est [.env.example](.env.example).

| Variable | Défaut | Rôle |
|---|---|---|
| `PORT` | `8501` | Port du dashboard sur la machine |
| `ADRESSE_ECOUTE` | `127.0.0.1` | `127.0.0.1` : cette machine seulement. `0.0.0.0` : tout le réseau |
| `DEPARTEMENTS` | les 8 d'Île-de-France | Départements téléchargés par le pipeline |
| `ANNEES` | `2021` à `2025` | Années téléchargées |

La source ne publie que les cinq dernières années. Si une année demandée n'y
figure plus, le pipeline le signale et continue avec les autres.

Une variable définie dans le terminal a priorité sur le fichier :

```bash
PORT=9000 ./deploy.sh
```

## Le pipeline de données

```mermaid
flowchart LR
    S[("Sources<br/>DVF, API Géo")] -->|"Extraction<br/>Bash, curl"| R["Données brutes<br/>data/raw"]
    R -->|"Nettoyage<br/>Python"| C["Données nettoyées<br/>data/clean"]
    C -->|"Transformation<br/>Python"| F["Données finales<br/>data/final"]
    F -->|Exposition| D["Dashboard<br/>Streamlit"]
    X["Instantané<br/>data/secours"] -.->|"si data/final<br/>est absent"| D
```

| Étape | Fichier | Langage | Pourquoi ce langage |
|---|---|---|---|
| Extraction | [pipeline/extraction.sh](pipeline/extraction.sh) | **Bash** | Télécharger, réessayer, vérifier des fichiers : le rôle du shell, sans dépendance |
| Nettoyage | [pipeline/nettoyage.py](pipeline/nettoyage.py) | Python | Typer, regrouper les lignes d'une vente, filtrer : des opérations sur des tableaux |
| Transformation | [pipeline/transformation.py](pipeline/transformation.py) | Python | Médianes et quartiles pour chaque combinaison de filtres |
| Orchestration | [pipeline/run_pipeline.sh](pipeline/run_pipeline.sh) | **Bash** | Lancer des programmes et réagir à leur code retour |

**Les connecteurs entre étapes :**

- **Le code retour.** Une étape qui échoue arrête le pipeline. Le code de
  sortie dit laquelle : 10 extraction, 20 nettoyage, 30 transformation,
  40 vérification.
- **Des fichiers au format adapté.** CSV compressés entre Bash et Python
  (lus sans être décompressés sur le disque), Parquet entre les étapes Python
  (typé, compact), JSON pour les métadonnées.
- **Des écritures atomiques.** Chaque étape écrit dans un fichier ou un
  dossier provisoire, renommé seulement en cas de succès : une étape
  interrompue ne laisse jamais de données à moitié écrites.
- **Indispensable ou non.** Sans les ventes, rien à calculer : un fichier DVF
  manquant arrête le pipeline (sauf si la source ne publie plus l'année
  entière, qui est alors ignorée). Les contours des communes, eux, changent très
  rarement : si l'API Géo ne répond pas, l'extraction le signale et la
  transformation reprend les derniers contours connus, fournis avec le dépôt.
- **Un contrat de données.** [pipeline/contrat.py](pipeline/contrat.py) liste
  les fichiers et les colonnes attendus par le dashboard. Le pipeline refuse
  de publier un résultat incomplet.

Lancer le pipeline seul (après `./deploy.sh local`, il utilise `.venv` sans
qu'il soit nécessaire de l'activer) :

```bash
./pipeline/run_pipeline.sh                      # tout
./pipeline/run_pipeline.sh --depuis nettoyage   # sans retélécharger
./pipeline/run_pipeline.sh --force              # retélécharge tout
```

Le détail des dossiers est dans [data/README.md](data/README.md).

## Réseau et permissions

**Qui peut joindre le dashboard ?** Par défaut, seulement la machine qui
l'héberge (`ADRESSE_ECOUTE=127.0.0.1`). Pour l'ouvrir au réseau, sur un
serveur :

1. Mettez `ADRESSE_ECOUTE=0.0.0.0` dans `.env`, puis relancez `./deploy.sh`.
2. Ouvrez le port dans le pare-feu du serveur :

   ```bash
   sudo ufw allow 8501/tcp                                              # Ubuntu, Debian
   sudo firewall-cmd --add-port=8501/tcp --permanent && sudo firewall-cmd --reload   # Red Hat, CentOS
   ```

3. Les autres machines ouvrent `http://<adresse-du-serveur>:8501`.

Dans le conteneur, Streamlit écoute toujours sur `0.0.0.0` : c'est la
publication du port par Docker (`127.0.0.1:8501:8501` ou `0.0.0.0:8501:8501`)
qui décide de l'exposition réelle.

**Avec quels droits tourne l'application ?**

| Mesure | Où |
|---|---|
| Utilisateur sans privilèges (uid 10001), jamais `root` | `Dockerfile` |
| Système de fichiers du conteneur en lecture seule | `docker-compose.yml` |
| Aucune capacité Linux, pas d'élévation de privilèges | `docker-compose.yml` |
| Seul le volume des données est inscriptible, et uniquement par le pipeline | `docker-compose.yml` |
| Scripts exécutables (mode 755) enregistrés dans Git | vérifié par un test |
| Port supérieur à 1024 : aucun droit administrateur requis | `deploy.sh` |
| Le fichier `.env` est lu, jamais exécuté | `scripts/lib.sh` |

Sous Linux, pour utiliser Docker sans `sudo` :

```bash
sudo usermod -aG docker "$USER"   # puis fermez et rouvrez la session
```

## Démonstration en ligne sur Render

Le fichier [render.yaml](render.yaml) décrit le service : Render construit
l'image avec le `Dockerfile` du dépôt et la met en ligne. Rien n'est réglé à
la main dans l'interface.

Mise en service, une seule fois :

1. Sur <https://dashboard.render.com>, cliquez sur **New**, puis **Blueprint**.
2. Choisissez le dépôt `immo-dashboard` et validez.

Ensuite, chaque mise à jour de la branche `main` est déployée
automatiquement, mais seulement après la réussite de l'intégration continue.

À savoir sur l'offre gratuite : le service s'endort après 15 minutes sans
visite, et le premier affichage suivant prend environ une minute. La
démonstration sert l'instantané de données du dépôt ; le pipeline n'y est
pas exécuté.

> Adresse de la démonstration : à inscrire ici après la mise en service.

## Tests et intégration continue

```bash
python -m venv .venv && source .venv/bin/activate   # Scripts/activate sous Windows
pip install -r requirements-dev.txt

pytest                                             # 115 tests
shellcheck -x deploy.sh scripts/*.sh pipeline/*.sh # scripts Bash
ruff check . && ruff format --check .              # code Python
```

| Fichier de tests | Ce qu'il vérifie |
|---|---|
| `tests/test_nettoyage.py` | Chaque règle de nettoyage, sur des ventes fabriquées |
| `tests/test_transformation.py` | Les calculs, et le contrat de données |
| `tests/test_scripts.py` | Les scripts Bash, contre un faux serveur HTTP local (sans Internet) |
| `tests/test_deploiement.py` | `deploy.sh` en réel : démarrage, Ctrl+C, `status`, `stop` |
| `tests/test_dashboard.py` | Chaque page s'affiche sans erreur |
| `tests/test_donnees.py` | Les calculs faits par le dashboard |
| `tests/test_dependances.py` | `requirements.txt` et `uv.lock` donnent les mêmes versions |
| `tests/test_instantane.py` | L'instantané versionné est complet et plausible |

À chaque push et pull request, [GitHub Actions](.github/workflows/ci.yml)
rejoue le test de l'évaluateur sur des machines neuves :

| Tâche | Ce qu'elle fait |
|---|---|
| Qualité et tests | `shellcheck`, `ruff`, `pytest` |
| Déploiement Docker | `./deploy.sh docker`, test de santé, utilisateur non-root |
| Déploiement local | `./deploy.sh local` sous **Linux, macOS et Windows** |

Un second workflow, [sources.yml](.github/workflows/sources.yml), exécute
chaque mois le pipeline complet contre les vrais services, pour être prévenu
si une source change.

## Structure du dépôt

```text
immo-dashboard/
├── deploy.sh                 Point d'entrée : déploie en une commande (Bash)
├── Dockerfile                Image du dashboard et du pipeline
├── docker-compose.yml        Services app et pipeline, volume des données
├── render.yaml               Déploiement Render décrit en code
├── .env.example              Modèle de configuration
├── requirements.txt          Dépendances d'exécution, versions figées
├── uv.lock                   Résolution des versions, d'où vient requirements.txt
├── requirements-dev.txt      Outils de test et de contrôle
├── pyproject.toml            Description du projet, réglages ruff et pytest
├── pipeline/
│   ├── extraction.sh         Étape 1 : téléchargement (Bash)
│   ├── nettoyage.py          Étape 2 : nettoyage (Python)
│   ├── transformation.py     Étape 3 : indicateurs (Python)
│   ├── run_pipeline.sh       Orchestrateur (Bash)
│   ├── contrat.py            Contrat de données pipeline / dashboard
│   └── config.py             Chemins, périmètre, seuils
├── app/
│   ├── main.py               Navigation et filtres communs
│   ├── donnees.py            Lecture des données, bascule sur l'instantané
│   ├── graphiques.py         Graphiques Plotly
│   ├── composants.py         Filtres et en-têtes
│   ├── formats.py            Nombres au format français
│   └── vues/                 Les six pages
├── scripts/
│   ├── lib.sh                Fonctions Bash communes
│   ├── entrypoint.sh         Point d'entrée du conteneur
│   ├── healthcheck.sh        Test de santé
│   ├── maj_instantane.sh     Met à jour data/secours
│   └── build_rapport.sh      Compile le rapport LaTeX
├── data/
│   ├── secours/              Instantané versionné (1,8 Mo)
│   └── README.md             Rôle de chaque dossier de données
├── tests/                    115 tests automatiques
├── docs/
│   ├── feuille_de_route.md   Vision, backlog, décisions, lien avec le cours
│   ├── rapport/              Rapport du projet (LaTeX et PDF)
│   └── images/               Captures d'écran
└── .github/
    ├── workflows/ci.yml      Intégration continue
    ├── workflows/sources.yml Surveillance mensuelle des sources
    └── pull_request_template.md
```

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `Permission denied` sur `./deploy.sh` | Droit d'exécution perdu (archive ZIP) | `chmod +x deploy.sh` ou `bash deploy.sh` |
| `$'\r': command not found` | Fins de ligne Windows | Clonez avec Git plutôt que de télécharger le ZIP |
| « Docker est installé mais son service ne répond pas » | Docker Desktop n'est pas démarré | Démarrez-le, ou `./deploy.sh local` |
| « Votre utilisateur n'a pas le droit de parler à Docker » | Utilisateur hors du groupe `docker` | `sudo usermod -aG docker "$USER"`, puis reconnectez-vous |
| « Python 3.12 à 3.14 est introuvable » | Python absent, trop ancien ou trop récent | Installez Python 3.12, ou utilisez Docker |
| « Impossible de créer l'environnement virtuel » | Paquet `venv` manquant (Debian, Ubuntu) | `sudo apt install python3-venv` |
| « Le port 8501 est déjà utilisé » | Un autre programme l'occupe | Rien à faire : le script prend le suivant et l'affiche |
| « Docker Compose est introuvable ou trop ancien » | Docker Compose ancien | Mettre Docker à jour, ou `./deploy.sh local` |
| « Docker Desktop est en mode conteneurs Windows » | Réglage de Docker Desktop | Clic droit sur son icône, puis « Switch to Linux containers » |
| « La construction de l'image a échoué » | Réseau instable ou filtré | Le script passe seul en mode local ; sinon `./deploy.sh local` |
| « Le pipeline a échoué » | Pas de réseau, ou source indisponible | Le dashboard démarre avec l'instantané ; relancez plus tard |
| « Années non publiées par la source » | La source ne garde que cinq années | Ajustez `ANNEES` dans `.env` |
| « Contours … indisponibles » | L'API Géo ne répond pas | Rien à faire : les ventes sont à jour, la carte utilise les derniers contours connus |
| La page ne s'ouvre pas depuis une autre machine | Écoute limitée à `127.0.0.1`, ou pare-feu | Voir [Réseau et permissions](#réseau-et-permissions) |
| Le dashboard affiche d'anciennes données | Pipeline non relancé | `./deploy.sh` (sans `--sans-pipeline`) |

Les journaux sont dans `logs/` : `deploy.log`, `pipeline.log`, `app.log`.
En mode Docker, les données sont dans le volume `immo-dashboard_donnees`.
Pour tout remettre à zéro :

```bash
./deploy.sh stop
docker compose down --volumes   # supprime aussi les données téléchargées
rm -rf .venv .run logs data/raw data/clean data/final
```

## Contribuer

Le dépôt suit le modèle **GitFlow** :

- `main` : la version livrable, celle que l'on clone. On n'y pousse jamais
  directement : elle ne reçoit que `develop`, par pull request.
- `develop` : l'intégration des fonctionnalités terminées.
- `feature/<nom>` : une branche par fonctionnalité, partie de `develop`.

```bash
git checkout develop && git pull
git checkout -b feature/ma-fonctionnalite
# … modifications, commits …
git push -u origin feature/ma-fonctionnalite
# puis ouvrir une pull request vers develop
```

Les messages de commit sont en français, au format `type(zone): description`
(`feat`, `fix`, `docs`, `test`, `ci`, `data`, `chore`), sur une seule ligne :
une modification par commit.

La vision du produit, le backlog, le journal des décisions et le lien entre
chaque étape et le cours sont dans
[docs/feuille_de_route.md](docs/feuille_de_route.md). Le rapport du projet
est dans [docs/rapport/rapport.pdf](docs/rapport/rapport.pdf).

## Sources, auteurs

**Données.** [Demandes de valeurs foncières géolocalisées](https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/)
(Direction générale des finances publiques, Etalab) et [API Géo](https://geo.api.gouv.fr),
sous Licence Ouverte 2.0.

**Limites.** Les données ne disent rien de l'état du bien, de l'étage ou de
la présence d'un extérieur. Les ventes sur plan sont exclues. Les mois les
plus récents sont incomplets, car les ventes sont publiées avec plusieurs
mois de décalage.

**Auteurs.** Paolo SAKIR et Apollinaire Eyitayo Monteiro, M2 MoSEF,
Université Paris 1 Panthéon-Sorbonne.

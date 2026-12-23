<div align="center">

# immo-dashboard

**Où votre budget vous permet-il d'acheter en Île-de-France ?**

Le tableau de bord des prix immobiliers réellement payés, commune par commune.

[![Intégration continue](https://github.com/paologitpython/immo-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/paologitpython/immo-dashboard/actions/workflows/ci.yml)
![Python 3.12 à 3.14](https://img.shields.io/badge/Python-3.12%20à%203.14-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-prêt%20à%20l'emploi-2496ED?logo=docker&logoColor=white)
![Linux, macOS, Windows](https://img.shields.io/badge/Systèmes-Linux%20·%20macOS%20·%20Windows-555555)

### [Voir la démonstration en ligne](https://immo-dashboard-6cr9.onrender.com) &nbsp;·&nbsp; [Lire le rapport (PDF)](docs/rapport/rapport.pdf) &nbsp;·&nbsp; [Installer en une commande](#démarrage-rapide)

<img src="docs/images/vue_ensemble.png" alt="Vue d'ensemble du tableau de bord" width="850">

</div>

## Le projet en bref

**Le problème.** Les annonces affichent des prix demandés, pas des prix payés.
Les données officielles existent, mais leurs 2,4 millions de lignes sont
inexploitables pour un particulier.

**La solution.** immo-dashboard transforme ces données publiques en réponses
immédiates : saisissez un budget et une surface, la carte affiche les communes
à votre portée.

| 677 665 | 1 287 | 2021 à 2025 | 1 commande |
|:---:|:---:|:---:|:---:|
| ventes analysées | communes et arrondissements | cinq années d'historique | pour tout déployer |

## Démarrage rapide

### 1. Préparer votre poste

| Système | À installer | Terminal à utiliser |
|---|---|---|
| **Windows** | [Git](https://git-scm.com/downloads) et [Docker Desktop](https://www.docker.com/products/docker-desktop/) | Git Bash ou WSL |
| **macOS** | [Git](https://git-scm.com/downloads) et [Docker Desktop](https://www.docker.com/products/docker-desktop/) | Terminal |
| **Linux** | Git, curl et [Docker Engine](https://docs.docker.com/engine/install/) avec Compose | Terminal |

Démarrez Docker avant de continuer. Sans Docker, Python 3.12 à 3.14 suffit :
la commande reste la même.

### 2. Lancer l'application

```bash
git clone https://github.com/paologitpython/immo-dashboard.git && cd immo-dashboard && ./deploy.sh
```

Cette commande construit l'application, télécharge les données officielles,
calcule les indicateurs et démarre le tableau de bord. Aucune configuration
n'est nécessaire. Comptez environ cinq minutes au premier lancement, selon
votre connexion.

### 3. Ouvrir le tableau de bord

Rendez-vous sur **<http://localhost:8501>**. Si ce port est occupé, le suivant
est utilisé : l'adresse exacte s'affiche à la fin de l'installation.

Pour arrêter l'application :

```bash
./deploy.sh stop
```

> **Aperçu immédiat.** `./deploy.sh --sans-pipeline` démarre avec les données
> fournies dans le dépôt, sans les télécharger.

## Fonctionnalités

| Page | Ce qu'elle vous apporte |
|---|---|
| **Vue d'ensemble** | L'Île-de-France en relief : prix au m², prix d'un bien ou nombre de ventes |
| **Carte** | Les communes accessibles avec votre budget et la surface souhaitée, recouvertes par une marée |
| **Classements** | Les zones les plus chères, les plus abordables, et celles qui évoluent le plus |
| **Évolution** | Les prix et les volumes mois par mois, avec comparaison entre communes |
| **Statistiques** | La répartition des prix, selon la surface et le nombre de pièces |
| **Comparer** | Deux communes face à face, et la surface que votre budget achète dans chacune |
| **Données et méthode** | L'origine des données, les règles de calcul et les téléchargements |

Trois filtres communs suivent votre navigation : territoire, type de bien et période.
Glissez la souris pour tourner la carte à 360°, ou lancez « Tour à 360° » pour
qu'elle tourne seule ; « Recentrer » rétablit la vue de départ. Utilisez la
molette pour zoomer, cliquez sur une commune pour ouvrir sa fiche, et réduisez
le panneau pour voir la carte en plan large.

<div align="center">
<img src="docs/images/carte.png" alt="Carte des communes accessibles selon le budget" width="850">
</div>

La [démonstration en ligne](https://immo-dashboard-6cr9.onrender.com) propose
les mêmes pages. Après une période d'inactivité, son premier affichage peut
prendre une minute.

## Architecture

<div align="center">
<img src="docs/images/architecture.png" alt="Des données publiques au tableau de bord : extraction, nettoyage, transformation, exposition" width="850">
</div>

| Étape | Fichier | Rôle |
|---|---|---|
| Extraction | [`pipeline/extraction.sh`](pipeline/extraction.sh) | Télécharge les fichiers en parallèle et contrôle leur intégrité |
| Nettoyage | [`pipeline/nettoyage.py`](pipeline/nettoyage.py) | Reconstitue chaque vente et écarte les valeurs aberrantes |
| Transformation | [`pipeline/transformation.py`](pipeline/transformation.py) | Calcule médianes et quartiles pour chaque combinaison de filtres |
| Orchestration | [`pipeline/run_pipeline.sh`](pipeline/run_pipeline.sh) | Enchaîne les étapes et valide le résultat avant publication |

**Conçu pour rester disponible**

- **Continuité de service.** Si une source ne répond pas, le tableau de bord
  démarre avec les dernières données valides.
- **Installation adaptative.** Si Docker est indisponible, l'application
  s'installe dans un environnement Python isolé.
- **Sécurité par défaut.** L'application s'exécute sans droits
  administrateur, en lecture seule, et n'est accessible que depuis votre poste.

## Utilisation avancée

| Commande | Effet |
|---|---|
| `./deploy.sh` | Déploie avec Docker, ou avec Python si Docker est indisponible |
| `./deploy.sh docker` | Impose Docker |
| `./deploy.sh local` | Impose Python |
| `./deploy.sh status` | Indique si l'application fonctionne |
| `./deploy.sh logs` | Affiche les journaux |
| `./deploy.sh stop` | Arrête l'application |
| `./deploy.sh --port 9000` | Choisit un autre port |
| `./deploy.sh --help` | Affiche toutes les options |

<details>
<summary><b>Configuration</b></summary>

<br>

Les réglages se trouvent dans le fichier `.env`, créé au premier lancement à
partir de [`.env.example`](.env.example).

| Variable | Valeur par défaut | Rôle |
|---|---|---|
| `PORT` | `8501` | Port du tableau de bord |
| `ADRESSE_ECOUTE` | `127.0.0.1` | `127.0.0.1` pour ce poste seul, `0.0.0.0` pour tout le réseau |
| `DEPARTEMENTS` | les 8 d'Île-de-France | Départements analysés |
| `ANNEES` | `2021` à `2025` | Années analysées |

</details>

<details>
<summary><b>Mise à disposition sur un serveur</b></summary>

<br>

1. Indiquez `ADRESSE_ECOUTE=0.0.0.0` dans `.env`, puis relancez `./deploy.sh`.
2. Ouvrez le port dans le pare-feu :

   ```bash
   # Ubuntu, Debian
   sudo ufw allow 8501/tcp

   # Red Hat, CentOS
   sudo firewall-cmd --add-port=8501/tcp --permanent && sudo firewall-cmd --reload
   ```

3. L'application est accessible sur `http://<adresse-du-serveur>:8501`.

La démonstration en ligne est hébergée sur Render et décrite dans
[`render.yaml`](render.yaml). Elle est mise à jour après chaque évolution de
la branche `main` validée par l'intégration continue.

</details>

<details>
<summary><b>Résolution des incidents</b></summary>

<br>

| Message ou symptôme | Solution |
|---|---|
| Docker est installé mais ne répond pas | Démarrez Docker Desktop, ou lancez `./deploy.sh local` |
| Pas de droit d'accès à Docker (Linux) | `sudo usermod -aG docker "$USER"`, puis rouvrez votre session |
| Docker Desktop est en mode conteneurs Windows | Clic droit sur son icône, puis « Switch to Linux containers » |
| La carte 3D ne s'affiche pas | Activez l'accélération graphique du navigateur ; les chiffres restent consultables sans elle |
| La carte manque de fluidité | Réduisez la fenêtre et fermez les autres onglets 3D ; la qualité s'adapte aussi d'elle-même |
| Python 3.12 à 3.14 est introuvable | Installez [Python](https://www.python.org/downloads/), ou utilisez Docker |
| Environnement virtuel impossible à créer (Ubuntu, Debian) | `sudo apt install python3-venv` |
| `Permission denied` | `bash deploy.sh` |

Les journaux sont conservés dans le dossier `logs/`. Pour repartir d'une
installation neuve avec Docker :

```bash
./deploy.sh stop && docker compose down --volumes
```

</details>

## Qualité

Chaque modification est validée automatiquement par 117 tests et par un
déploiement réel : avec Docker sous Linux, avec Python sous Linux, macOS et
Windows. L'interface 3D est reconstruite et comparée à la version fournie. Les sources de données sont contrôlées chaque mois.

<details>
<summary><b>Exécuter les contrôles</b></summary>

<br>

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : source .venv/Scripts/activate
pip install -r requirements-dev.txt

pytest
ruff check . && ruff format --check .
shellcheck -x deploy.sh scripts/*.sh pipeline/*.sh
./scripts/interface.sh           # Node 22 : teste et reconstruit l'interface
```

</details>

<details>
<summary><b>Contribuer</b></summary>

<br>

Le dépôt suit le modèle GitFlow : `main` porte la version publiée, `develop`
rassemble les évolutions, et chacune est développée dans une branche
`feature/<nom>` intégrée par pull request.

Les messages de commit suivent le format `type(zone): description`, avec les
types `feat`, `fix`, `perf`, `docs`, `test`, `ci`, `data` et `chore`.

</details>

## Organisation du dépôt

```text
immo-dashboard/
├── deploy.sh             Déploiement en une commande
├── Dockerfile            Image de l'application
├── docker-compose.yml    Services et volume de données
├── render.yaml           Hébergement de la démonstration
├── app/                  Serveur du tableau de bord et site construit
├── interface/            Sources de l'interface 3D (React, Three.js)
├── pipeline/             Extraction, nettoyage, transformation
├── scripts/              Outils d'exploitation
├── data/                 Données de secours
├── tests/                Tests automatisés
└── docs/                 Rapport, feuille de route, captures
```

## Documentation

| Document | Contenu |
|---|---|
| **[Rapport du projet (PDF)](docs/rapport/rapport.pdf)** | Le problème de l'acheteur, notre réponse et ses bénéfices |
| [Feuille de route](docs/feuille_de_route.md) | Vision, versions et décisions d'architecture |
| [Organisation des données](data/README.md) | Rôle de chaque dossier de données |

## Données et auteurs

**Sources.** [Demandes de valeurs foncières géolocalisées](https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/)
(DGFiP, Etalab) et [API Géo](https://geo.api.gouv.fr), sous Licence Ouverte 2.0.

**Périmètre.** Les prix reflètent les ventes conclues d'appartements et de
maisons, hors ventes sur plan. L'état du bien et l'étage ne figurent pas dans
les données publiques ; les derniers mois se complètent au fil des publications.

**Auteurs.** Paolo SAKIR et Apollinaire Eyitayo MONTEIRO, Master 2 MoSEF,
Université Paris 1 Panthéon-Sorbonne.

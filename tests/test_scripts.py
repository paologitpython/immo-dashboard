"""Tests des scripts Bash : extraction, orchestrateur, fonctions communes.

L'étape d'extraction est testée contre un petit serveur HTTP local qui joue
le rôle de data.gouv.fr et de l'API Géo : les tests n'ont pas besoin
d'Internet et ne dépendent pas de la disponibilité des vrais services.
"""

from __future__ import annotations

import csv
import functools
import gzip
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tests.conftest import contours, ligne_dvf

RACINE = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "deploy.sh",
    "pipeline/extraction.sh",
    "pipeline/run_pipeline.sh",
    "scripts/build_rapport.sh",
    "scripts/lib.sh",
    "scripts/entrypoint.sh",
    "scripts/healthcheck.sh",
    "scripts/interface.sh",
    "scripts/maj_instantane.sh",
]

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="Scripts Bash testés sous Linux et macOS (Windows : voir le workflow de portabilité).",
)


def bash(*arguments: str, env: dict | None = None) -> subprocess.CompletedProcess:
    environnement = {**os.environ, "NO_COLOR": "1", **(env or {})}
    return subprocess.run(
        ["bash", *arguments],
        cwd=RACINE,
        env=environnement,
        capture_output=True,
        text=True,
        timeout=120,
    )


def fonction_lib(code: str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Exécute un bout de Bash après avoir chargé scripts/lib.sh."""
    return bash("-c", f"source scripts/lib.sh; {code}", env=env)


# --- Qualité générale -------------------------------------------------------------


@pytest.mark.parametrize("script", SCRIPTS)
def test_syntaxe_valide(script: str) -> None:
    assert bash("-n", script).returncode == 0


@pytest.mark.parametrize("script", [s for s in SCRIPTS if s != "scripts/lib.sh"])
def test_script_executable(script: str) -> None:
    # Sans le droit d'exécution, « ./deploy.sh » échoue avec « Permission denied ».
    assert os.access(RACINE / script, os.X_OK), f"chmod +x {script}"


@pytest.mark.parametrize("script", SCRIPTS)
def test_fins_de_ligne_unix(script: str) -> None:
    # Un retour chariot Windows (CRLF) dans un script le rend inutilisable.
    assert b"\r\n" not in (RACINE / script).read_bytes()


@pytest.mark.parametrize(
    "script", ["deploy.sh", "pipeline/extraction.sh", "pipeline/run_pipeline.sh"]
)
def test_aide(script: str) -> None:
    resultat = bash(script, "--help")
    assert resultat.returncode == 0
    assert "Usage" in resultat.stdout


@pytest.mark.parametrize(
    "script", ["deploy.sh", "pipeline/extraction.sh", "pipeline/run_pipeline.sh"]
)
def test_option_inconnue_refusee(script: str) -> None:
    resultat = bash(script, "--option-qui-n-existe-pas")
    assert resultat.returncode == 2


# --- Fonctions communes (scripts/lib.sh) ------------------------------------------


def test_charger_env_lit_sans_executer(tmp_path: Path) -> None:
    temoin = tmp_path / "execute"
    fichier = tmp_path / ".env"
    fichier.write_text(
        "# commentaire\n"
        "PORT=9001\r\n"  # fin de ligne Windows
        'TEXTE="avec des espaces"\n'
        f"PIEGE=$(touch {temoin})\n"
        "ligne invalide\n",
        encoding="utf-8",
    )
    resultat = fonction_lib(f'charger_env "{fichier}"; echo "$PORT|$TEXTE"')
    assert resultat.stdout.strip() == "9001|avec des espaces"
    assert not temoin.exists(), "le contenu du fichier .env a été exécuté"


def test_charger_env_ne_remplace_pas_une_variable_existante(tmp_path: Path) -> None:
    fichier = tmp_path / ".env"
    fichier.write_text("PORT=9001\n", encoding="utf-8")
    resultat = fonction_lib(f'charger_env "{fichier}"; echo "$PORT"', env={"PORT": "7000"})
    assert resultat.stdout.strip() == "7000"


def test_detection_d_un_port_occupe(serveur) -> None:
    _, port = serveur
    occupe = fonction_lib(f"port_est_libre {port}")
    assert occupe.returncode != 0
    suivant = fonction_lib(f"premier_port_libre {port}")
    assert int(suivant.stdout.strip()) > port


def test_empreinte_sha256(tmp_path: Path) -> None:
    fichier = tmp_path / "vide"
    fichier.write_bytes(b"")
    resultat = fonction_lib(f'empreinte_sha256 "{fichier}"')
    assert resultat.stdout.strip() == (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


def test_python_du_venv_choisi_sans_activation(tmp_path: Path) -> None:
    """Après ./deploy.sh local, le pipeline se lance seul sans activer .venv."""
    python = tmp_path / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    code = f'unset PYTHON VIRTUAL_ENV; choisir_python "{tmp_path}"; echo "$PYTHON"'
    assert fonction_lib(code).stdout.strip() == str(python)
    # Un choix explicite reste prioritaire.
    code = f'PYTHON=mon-python; choisir_python "{tmp_path}"; echo "$PYTHON"'
    assert fonction_lib(code).stdout.strip() == "mon-python"


# --- Extraction contre un faux serveur --------------------------------------------


class ServeurSilencieux(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *arguments) -> None:  # n'écrit pas chaque requête
        pass


def test_extraction_et_nettoyage_attendent_les_memes_colonnes() -> None:
    """Le connecteur entre l'étape Bash et l'étape Python : la liste des colonnes.

    Elle est écrite deux fois (une par langage) : ce test garantit qu'on ne
    modifie jamais l'une sans l'autre.
    """
    from pipeline import nettoyage

    script = (RACINE / "pipeline" / "extraction.sh").read_text(encoding="utf-8")
    ligne = next(texte for texte in script.splitlines() if texte.startswith("COLONNES_ATTENDUES="))
    colonnes_bash = ligne.split("=", 1)[1].strip('"').split()
    assert sorted(colonnes_bash) == sorted(nettoyage.COLONNES_LUES)


@pytest.fixture
def serveur(tmp_path: Path):
    """Sert un dossier en HTTP sur un port libre : faux data.gouv.fr et API Géo."""
    racine = tmp_path / "serveur"
    dvf = racine / "dvf" / "2025" / "departements"
    dvf.mkdir(parents=True)

    # Le module csv écrit des fins de ligne Windows (CRLF) : le faux fichier
    # vérifie donc au passage que l'extraction les tolère.
    entetes = list(ligne_dvf())
    with gzip.open(dvf / "94.csv.gz", "wt", encoding="utf-8", newline="") as fichier:
        ecrivain = csv.DictWriter(fichier, fieldnames=entetes)
        ecrivain.writeheader()
        ecrivain.writerow(ligne_dvf(id_mutation="2025-1"))
        ecrivain.writerow(ligne_dvf(id_mutation="2025-2", valeur_fonciere=350_000.0))

    # Fichier dont une colonne indispensable a disparu.
    with gzip.open(dvf / "93.csv.gz", "wt", encoding="utf-8", newline="") as fichier:
        fichier.write("id_mutation,date_mutation\n2025-9,2025-01-01\n")

    geo = racine / "geo" / "departements" / "94"
    geo.mkdir(parents=True)
    (geo / "communes").write_text(
        json.dumps(contours([("94080", "Vincennes", 2.43, 48.84)])), encoding="utf-8"
    )

    gestionnaire = functools.partial(ServeurSilencieux, directory=str(racine))
    serveur_http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestionnaire)
    fil = threading.Thread(target=serveur_http.serve_forever, daemon=True)
    fil.start()
    yield racine, serveur_http.server_address[1]
    serveur_http.shutdown()


def environnement_extraction(tmp_path: Path, port: int, departements: str) -> dict:
    return {
        "IMMO_DATA_DIR": str(tmp_path / "data"),
        "IMMO_LOG_DIR": str(tmp_path / "logs"),
        "URL_DVF": f"http://127.0.0.1:{port}/dvf",
        "URL_API_GEO": f"http://127.0.0.1:{port}/geo",
        "DEPARTEMENTS": departements,
        "ANNEES": "2025",
    }


def lire_manifeste(tmp_path: Path) -> list[dict]:
    with open(tmp_path / "data" / "raw" / "manifeste.csv", encoding="utf-8") as fichier:
        return list(csv.DictReader(fichier))


def test_extraction_telecharge_verifie_et_inventorie(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = environnement_extraction(tmp_path, port, "94")

    resultat = bash("pipeline/extraction.sh", env=env)
    assert resultat.returncode == 0, resultat.stderr

    brut = tmp_path / "data" / "raw"
    assert (brut / "dvf" / "dvf_2025_94.csv.gz").stat().st_size > 0
    assert (brut / "contours" / "contours_94.geojson").stat().st_size > 0
    assert not list(brut.rglob("*.partiel"))

    manifeste = {ligne["type"]: ligne for ligne in lire_manifeste(tmp_path)}
    assert manifeste["dvf"]["lignes"] == "2"
    assert manifeste["dvf"]["statut"] == "telecharge"
    assert len(manifeste["dvf"]["sha256"]) == 64
    assert manifeste["contours"]["lignes"] == "1"


def test_extraction_reessaie_apres_une_coupure(tmp_path: Path, serveur, monkeypatch) -> None:
    """Une connexion coupée une fois ne doit pas faire échouer tout le pipeline."""
    _, port = serveur
    repondre = ServeurSilencieux.do_GET
    demandes: list[str] = []

    def couper_la_premiere_fois(self) -> None:
        demandes.append(self.path)
        if demandes.count(self.path) == 1:
            self.close_connection = True  # raccroche sans répondre
        else:
            repondre(self)

    monkeypatch.setattr(ServeurSilencieux, "do_GET", couper_la_premiere_fois)
    resultat = bash("pipeline/extraction.sh", env=environnement_extraction(tmp_path, port, "94"))
    assert resultat.returncode == 0, resultat.stderr
    assert {ligne["type"] for ligne in lire_manifeste(tmp_path)} == {"dvf", "contours"}


def test_extraction_abandonne_une_connexion_figee(tmp_path: Path, serveur, monkeypatch) -> None:
    _, port = serveur
    envoyer = ServeurSilencieux.do_GET
    deja_fige = []

    def figer_la_premiere_fois(self) -> None:
        if not deja_fige and self.path.endswith(".csv.gz"):
            deja_fige.append(self.path)
            time.sleep(20)
            return
        envoyer(self)

    monkeypatch.setattr(ServeurSilencieux, "do_GET", figer_la_premiere_fois)
    env = {**environnement_extraction(tmp_path, port, "94"), "DELAI_FIGE": "2"}
    debut = time.monotonic()
    resultat = bash("pipeline/extraction.sh", env=env)
    assert resultat.returncode == 0, resultat.stderr
    assert deja_fige
    assert time.monotonic() - debut < 15


def test_extraction_reutilise_les_fichiers_valides(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = environnement_extraction(tmp_path, port, "94")
    assert bash("pipeline/extraction.sh", env=env).returncode == 0

    # Deuxième passage : rien n'est retéléchargé…
    assert bash("pipeline/extraction.sh", env=env).returncode == 0
    assert {ligne["statut"] for ligne in lire_manifeste(tmp_path)} == {"cache"}

    # … sauf si on le demande.
    assert bash("pipeline/extraction.sh", "--force", env=env).returncode == 0
    assert {ligne["statut"] for ligne in lire_manifeste(tmp_path)} == {"telecharge"}


def test_extraction_echoue_si_un_fichier_manque(tmp_path: Path, serveur) -> None:
    _, port = serveur
    # Le département 77 n'existe pas sur le faux serveur (erreur 404).
    resultat = bash("pipeline/extraction.sh", env=environnement_extraction(tmp_path, port, "94,77"))
    assert resultat.returncode == 1
    assert "Extraction incomplète" in resultat.stderr


def test_extraction_ignore_une_annee_que_la_source_ne_publie_plus(tmp_path: Path, serveur) -> None:
    """data.gouv.fr ne garde que cinq années : la plus ancienne finit par disparaître."""
    _, port = serveur
    env = {**environnement_extraction(tmp_path, port, "94"), "ANNEES": "2020,2025"}
    resultat = bash("pipeline/extraction.sh", env=env)
    assert resultat.returncode == 0, resultat.stderr
    assert "ignorées : 2020" in resultat.stderr
    assert (tmp_path / "data" / "raw" / "dvf" / "dvf_2025_94.csv.gz").exists()


def test_extraction_echoue_si_aucune_annee_n_est_publiee(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = {**environnement_extraction(tmp_path, port, "94"), "ANNEES": "2019,2020"}
    resultat = bash("pipeline/extraction.sh", env=env)
    assert resultat.returncode == 1
    assert "Aucune des années demandées" in resultat.stderr


def test_extraction_echoue_si_la_source_est_injoignable(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = environnement_extraction(tmp_path, port, "94")
    env["URL_DVF"] = "file:///hors-service"
    resultat = bash("pipeline/extraction.sh", env=env)
    assert resultat.returncode == 1
    assert "Extraction incomplète" in resultat.stderr


def test_extraction_rejette_un_fichier_sans_les_colonnes_attendues(tmp_path: Path, serveur) -> None:
    _, port = serveur
    resultat = bash("pipeline/extraction.sh", env=environnement_extraction(tmp_path, port, "93"))
    assert resultat.returncode == 1
    assert "Colonne absente" in resultat.stderr
    assert not (tmp_path / "data" / "raw" / "dvf" / "dvf_2025_93.csv.gz").exists()


def test_extraction_reussit_meme_si_les_contours_sont_indisponibles(
    tmp_path: Path, serveur
) -> None:
    """Les ventes sont indispensables, les contours non : un repli existe."""
    _, port = serveur
    env = environnement_extraction(tmp_path, port, "94")
    env["URL_API_GEO"] = "file:///api-en-panne"

    resultat = bash("pipeline/extraction.sh", env=env)
    assert resultat.returncode == 0, resultat.stderr
    assert "Contours 94 : indisponibles" in resultat.stderr
    assert {ligne["type"] for ligne in lire_manifeste(tmp_path)} == {"dvf"}
    assert not (tmp_path / "data" / "raw" / "contours" / "contours_94.geojson").exists()


# --- Orchestrateur ----------------------------------------------------------------


def test_pipeline_aboutit_quand_l_api_des_contours_est_en_panne(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = {**environnement_extraction(tmp_path, port, "94"), "PYTHON": sys.executable}
    env["URL_API_GEO"] = "file:///api-en-panne"

    resultat = bash("pipeline/run_pipeline.sh", env=env)
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr
    meta = json.loads(
        (tmp_path / "data" / "final" / "metadonnees.json").read_text(encoding="utf-8")
    )
    # Les contours du Val-de-Marne viennent de l'instantané fourni avec le dépôt.
    assert meta["volumes"]["departements_aux_contours_repris"] == ["94"]
    assert meta["volumes"]["zones_sans_contour"] == 0


def test_pipeline_complet_de_bout_en_bout(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = {**environnement_extraction(tmp_path, port, "94"), "PYTHON": sys.executable}

    resultat = bash("pipeline/run_pipeline.sh", env=env)
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr
    assert "Pipeline terminé" in resultat.stdout

    final = tmp_path / "data" / "final"
    assert (final / "prix_zone.parquet").exists()
    assert (final / "metadonnees.json").exists()
    assert (tmp_path / "logs" / "pipeline.log").stat().st_size > 0


def test_pipeline_s_arrete_a_l_extraction_avec_le_code_10(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = {**environnement_extraction(tmp_path, port, "77"), "PYTHON": sys.executable}

    resultat = bash("pipeline/run_pipeline.sh", env=env)
    assert resultat.returncode == 10
    # Les étapes suivantes n'ont pas été lancées.
    assert not (tmp_path / "data" / "clean").exists()
    assert not (tmp_path / "data" / "final").exists()


def test_pipeline_reprise_depuis_une_etape(tmp_path: Path, serveur) -> None:
    _, port = serveur
    env = {**environnement_extraction(tmp_path, port, "94"), "PYTHON": sys.executable}
    assert bash("pipeline/run_pipeline.sh", env=env).returncode == 0

    # Serveur « en panne » : la reprise au nettoyage n'a pas besoin du réseau.
    env["URL_DVF"] = "file:///hors-service"
    resultat = bash("pipeline/run_pipeline.sh", "--depuis", "nettoyage", env=env)
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr
    assert "ignorée" in resultat.stdout

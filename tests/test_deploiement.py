"""Tests du déploiement local : ports, démarrage et arrêt du dashboard."""

from __future__ import annotations

import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.test_scripts import RACINE, fonction_lib

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows est couvert par le workflow de portabilité."
)


def test_un_port_muet_ne_bloque_pas_la_recherche() -> None:
    """Sur certains réseaux (WSL 2 « mirrored »), un port fermé ne répond rien."""
    with socket.socket() as muet:
        muet.bind(("127.0.0.1", 0))
        muet.listen(0)
        port = muet.getsockname()[1]
        # File d'attente saturée : les connexions suivantes restent sans réponse.
        bouchons = [socket.socket() for _ in range(4)]
        for bouchon in bouchons:
            bouchon.setblocking(False)
            bouchon.connect_ex(("127.0.0.1", port))
        debut = time.monotonic()
        resultat = fonction_lib(f"port_est_libre {port}")
        duree = time.monotonic() - debut
        for bouchon in bouchons:
            bouchon.close()
    assert resultat.returncode == 0
    assert duree < 10


def test_attendre_http_respecte_son_delai() -> None:
    debut = time.monotonic()
    resultat = fonction_lib("attendre_http http://127.0.0.1:9/ 3")
    assert resultat.returncode == 1
    assert time.monotonic() - debut < 10


# --- deploy.sh dans une copie jetable du projet -----------------------------------


@pytest.fixture
def copie(tmp_path: Path) -> Path:
    """Copie du projet avec son propre .run et un « docker » toujours en panne.

    Les tests ne touchent ainsi ni au dashboard ni aux conteneurs de la machine.
    """
    projet = tmp_path / "projet avec espace"
    projet.mkdir()
    for dossier in ("app", "pipeline", "scripts", ".streamlit", "data/secours"):
        shutil.copytree(RACINE / dossier, projet / dossier)
    for fichier in ("deploy.sh", "requirements.txt", ".env.example"):
        shutil.copy2(RACINE / fichier, projet / fichier)

    # Environnement virtuel factice : il réutilise le Python des tests, et son
    # empreinte évite de réinstaller les dépendances.
    activation = projet / ".venv" / "bin" / "activate"
    activation.parent.mkdir(parents=True)
    activation.write_text(f'PATH="{Path(sys.executable).parent}:$PATH"\n', encoding="utf-8")
    empreinte = hashlib.sha256((projet / "requirements.txt").read_bytes()).hexdigest()
    (projet / ".venv" / ".requirements.sha256").write_text(empreinte, encoding="utf-8")

    faux_docker = tmp_path / "bin" / "docker"
    faux_docker.parent.mkdir()
    faux_docker.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    faux_docker.chmod(0o755)
    return projet


def lancer_deploy(projet: Path, *arguments: str) -> subprocess.Popen:
    chemin = f"{projet.parent / 'bin'}{os.pathsep}{os.environ['PATH']}"
    with open(projet / "sortie.txt", "w", encoding="utf-8") as sortie:
        return subprocess.Popen(
            ["./deploy.sh", *arguments],
            cwd=projet,
            env={**os.environ, "PATH": chemin, "NO_COLOR": "1"},
            stdout=sortie,
            stderr=subprocess.STDOUT,
            # Groupe de processus à part, comme dans un terminal : un Ctrl+C
            # y est envoyé à tous les programmes à la fois.
            start_new_session=True,
        )


def processus_vivant(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_ctrl_c_arrete_le_dashboard(copie: Path) -> None:
    script = lancer_deploy(copie, "local", "--sans-pipeline", "--port", "18501")
    sortie = copie / "sortie.txt"
    fin = time.monotonic() + 60
    while "Appuyez sur Ctrl+C" not in sortie.read_text(encoding="utf-8"):
        assert script.poll() is None and time.monotonic() < fin, sortie.read_text(encoding="utf-8")
        time.sleep(0.2)
    pid = int((copie / ".run" / "app.pid").read_text())
    assert processus_vivant(pid)

    os.killpg(script.pid, signal.SIGINT)
    try:
        assert script.wait(timeout=20) == 0
        assert not processus_vivant(pid), "Streamlit tourne encore après Ctrl+C"
        assert "Dashboard local arrêté" in sortie.read_text(encoding="utf-8")
    finally:
        if processus_vivant(pid):
            os.kill(pid, signal.SIGKILL)


def simuler_docker_sans_construction(projet: Path) -> None:
    """Un Docker qui répond, mais dont toutes les constructions échouent."""
    (projet.parent / "bin" / "docker").write_text(
        '#!/bin/sh\ncase "$*" in *build*) echo tentative >> "$TEMOIN"; exit 1 ;; esac\n',
        encoding="utf-8",
    )


def test_mode_auto_bascule_en_local_si_l_image_ne_se_construit_pas(
    copie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temoin = copie.parent / "constructions"
    monkeypatch.setenv("TEMOIN", str(temoin))
    simuler_docker_sans_construction(copie)
    script = lancer_deploy(copie, "--detache", "--sans-pipeline", "--port", "18701")
    try:
        assert script.wait(timeout=90) == 0, (copie / "sortie.txt").read_text(encoding="utf-8")
        assert temoin.read_text().count("tentative") == 3
        assert "bascule en mode local" in (copie / "sortie.txt").read_text(encoding="utf-8")
    finally:
        lancer_deploy(copie, "stop").wait(timeout=30)


@pytest.mark.parametrize(
    "docker",
    [
        pytest.param("sleep 300", id="service-muet"),
        pytest.param('echo " OSType: windows"', id="conteneurs-windows"),
        pytest.param('case "$*" in *config*) exit 1 ;; esac', id="compose-trop-ancien"),
    ],
)
def test_docker_inutilisable_le_mode_auto_choisit_local(
    copie: Path, monkeypatch: pytest.MonkeyPatch, docker: str
) -> None:
    monkeypatch.setenv("DELAI_DOCKER", "2")
    (copie.parent / "bin" / "docker").write_text(f"#!/bin/sh\n{docker}\n", encoding="utf-8")
    script = lancer_deploy(copie, "--detache", "--sans-pipeline", "--port", "18801")
    try:
        assert script.wait(timeout=90) == 0, (copie / "sortie.txt").read_text(encoding="utf-8")
        assert "Docker est indisponible" in (copie / "sortie.txt").read_text(encoding="utf-8")
    finally:
        lancer_deploy(copie, "stop").wait(timeout=60)


def test_le_dashboard_est_teste_sans_passer_par_le_proxy(copie: Path, monkeypatch) -> None:
    monkeypatch.setenv("http_proxy", "http://proxy.invalid:3128")
    script = lancer_deploy(copie, "local", "--detache", "--sans-pipeline", "--port", "18901")
    try:
        assert script.wait(timeout=60) == 0, (copie / "sortie.txt").read_text(encoding="utf-8")
    finally:
        lancer_deploy(copie, "stop").wait(timeout=30)


def test_mode_docker_explicite_ne_bascule_pas(copie: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEMOIN", str(copie.parent / "constructions"))
    simuler_docker_sans_construction(copie)
    assert lancer_deploy(copie, "docker").wait(timeout=60) == 1
    assert not (copie / ".run").exists()


def test_stop_epargne_un_programme_qui_a_repris_le_numero(copie: Path) -> None:
    """Après un redémarrage, le numéro noté dans .run peut désigner autre chose."""
    with subprocess.Popen(["sleep", "60"]) as etranger:
        try:
            (copie / ".run").mkdir()
            (copie / ".run" / "app.pid").write_text(str(etranger.pid), encoding="utf-8")
            assert lancer_deploy(copie, "status").wait(timeout=30) == 1
            assert lancer_deploy(copie, "stop").wait(timeout=30) == 0
            assert etranger.poll() is None, "deploy.sh a arrêté un programme étranger"
            assert not (copie / ".run" / "app.pid").exists()
        finally:
            etranger.kill()


def test_mode_detache_status_puis_stop(copie: Path) -> None:
    deploiement = lancer_deploy(copie, "local", "--detache", "--sans-pipeline", "--port", "18601")
    assert deploiement.wait(timeout=60) == 0, (copie / "sortie.txt").read_text(encoding="utf-8")
    pid = int((copie / ".run" / "app.pid").read_text())
    try:
        assert lancer_deploy(copie, "status").wait(timeout=30) == 0
        assert lancer_deploy(copie, "stop").wait(timeout=30) == 0
        assert not processus_vivant(pid)
    finally:
        if processus_vivant(pid):
            os.kill(pid, signal.SIGKILL)

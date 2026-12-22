"""Tests du déploiement local : ports, démarrage et arrêt du dashboard."""

from __future__ import annotations

import socket
import sys
import time

import pytest

from tests.test_scripts import fonction_lib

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

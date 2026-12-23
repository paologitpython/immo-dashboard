"""Tests du serveur du dashboard : site, données, santé et repli sur l'instantané."""

from __future__ import annotations

import gzip
import http.client
import json
import os
import shutil
import socket
import threading
from pathlib import Path

import pytest

from app import serveur
from pipeline import config, contrat


@pytest.fixture(scope="module")
def adresse() -> tuple[str, int]:
    instance = serveur.creer_serveur("127.0.0.1", 0)
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield instance.server_address
    instance.shutdown()
    instance.server_close()


def demander(adresse, chemin: str, methode: str = "GET", **entetes):
    connexion = http.client.HTTPConnection(*adresse, timeout=10)
    connexion.request(methode, chemin, headers=entetes)
    reponse = connexion.getresponse()
    corps = reponse.read()
    connexion.close()
    return reponse, corps


def test_la_page_et_tous_ses_fichiers_sont_servis(adresse) -> None:
    reponse, page = demander(adresse, "/")
    assert reponse.status == 200
    assert "Immobilier Île-de-France" in page.decode("utf-8")
    fichiers = [f for f in serveur.DOSSIER_SITE.rglob("*") if f.is_file()]
    assert any(f.suffix == ".js" for f in fichiers)
    for fichier in fichiers:
        chemin = "/" + fichier.relative_to(serveur.DOSSIER_SITE).as_posix()
        reponse, corps = demander(adresse, chemin)
        assert reponse.status == 200 and corps == fichier.read_bytes(), chemin
        if fichier.suffix == ".js":
            assert reponse.getheader("Content-Type") == "text/javascript"


def test_les_donnees_sont_compressees_et_mises_en_cache(adresse) -> None:
    reponse, corps = demander(adresse, "/donnees.json", **{"Accept-Encoding": "gzip"})
    assert reponse.getheader("Content-Encoding") == "gzip"
    donnees = json.loads(gzip.decompress(corps))
    assert donnees["meta"]["volumes"]["ventes"] > 0
    etiquette = reponse.getheader("ETag")
    reponse, corps = demander(adresse, "/donnees.json", **{"If-None-Match": etiquette})
    assert (reponse.status, corps) == (304, b"")


def test_la_route_de_sante_repond(adresse) -> None:
    # Une requête illisible est refusée proprement, et le serveur continue de répondre.
    with socket.create_connection(adresse, timeout=10) as connexion:
        connexion.sendall(b"n importe quoi\r\n\r\n")
        assert b"400" in connexion.recv(1000)
    assert demander(adresse, "/sante")[1] == b"ok"
    reponse, corps = demander(adresse, "/sante", methode="HEAD")
    assert (reponse.status, corps) == (200, b"")


@pytest.mark.parametrize(
    "chemin", ["/absent", "/../serveur.py", "/%2e%2e/serveur.py", "//etc/passwd", "/assets/"]
)
def test_aucun_autre_fichier_n_est_accessible(adresse, chemin: str) -> None:
    assert demander(adresse, chemin)[0].status == 404


def lire(donnees: serveur.Donnees) -> dict:
    return json.loads(gzip.decompress(donnees.reponse().corps))


def test_les_donnees_du_pipeline_remplacent_l_instantane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    final = tmp_path / "final"
    monkeypatch.setattr(config, "DOSSIER_FINAL", final)
    monkeypatch.setattr(serveur, "DELAI_VERIFICATION", 0)
    donnees = serveur.Donnees()
    assert lire(donnees)["origine"] == "secours"

    # Le pipeline publie pendant que le dashboard tourne : pas de redémarrage.
    shutil.copytree(config.DOSSIER_SECOURS, final)
    assert lire(donnees)["origine"] == "pipeline"

    # Un jeu de données incomplet est refusé.
    (final / "zones.parquet").unlink()
    assert lire(donnees)["origine"] == "secours"


def test_une_erreur_de_lecture_garde_les_donnees_affichees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(serveur, "DELAI_VERIFICATION", 0)
    donnees = serveur.Donnees()
    avant = donnees.reponse()

    def en_panne() -> Path:
        raise OSError("disque illisible")

    monkeypatch.setattr(serveur.export_web, "dossier_source", en_panne)
    assert donnees.reponse() is avant


def test_le_site_ne_contient_pas_de_donnees_figees() -> None:
    # donnees.json est calculé par le serveur : une copie versionnée vieillirait.
    assert not (serveur.DOSSIER_SITE / contrat.FICHIER_METADONNEES).exists()
    assert not (serveur.DOSSIER_SITE / "donnees.json").exists()
    assert os.path.getsize(serveur.DOSSIER_SITE / "index.html") > 0

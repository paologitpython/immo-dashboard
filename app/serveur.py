"""Serveur du dashboard : le site construit, et les données du pipeline.

Lancement : python app/serveur.py [--adresse 127.0.0.1] [--port 8501]
(ou, plus simplement : ./deploy.sh)

Le site (app/site) est construit depuis interface/ et versionné : aucun outil
web n'est nécessaire pour le servir. Les données viennent de data/final si ce
dossier respecte le contrat, sinon de l'instantané data/secours.

Seuls les fichiers chargés en mémoire au démarrage sont servis : une adresse
ne peut jamais atteindre un autre fichier de la machine.
"""

from __future__ import annotations

import argparse
import gzip
import json
import mimetypes
import signal
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from pipeline import contrat, export_web  # noqa: E402

DOSSIER_SITE = Path(__file__).resolve().parent / "site"
DELAI_VERIFICATION = 60  # secondes entre deux recherches de données plus fraîches
# Windows associe parfois « .js » à du texte : le navigateur refuserait les modules.
TYPES = {".js": "text/javascript", ".svg": "image/svg+xml", ".woff2": "font/woff2"}


@dataclass(frozen=True)
class Reponse:
    corps: bytes
    type_mime: str
    cache: str = "no-cache"
    etiquette: str = ""
    compresse: bool = False


def preparer(contenu: bytes, type_mime: str, **options) -> Reponse:
    """Compresse une fois pour toutes ce qui y gagne (les polices le sont déjà)."""
    compresse = gzip.compress(contenu, 6, mtime=0) if type_mime != "font/woff2" else contenu
    if len(compresse) < len(contenu):
        return Reponse(compresse, type_mime, compresse=True, **options)
    return Reponse(contenu, type_mime, **options)


def charger_site(dossier: Path) -> dict[str, Reponse]:
    if not (dossier / "index.html").is_file():
        raise FileNotFoundError(f"Site introuvable : {dossier}. Lancez ./scripts/interface.sh")
    site = {}
    for chemin in dossier.rglob("*"):
        if chemin.is_file():
            type_mime = TYPES.get(chemin.suffix) or mimetypes.guess_type(chemin.name)[0]
            adresse = "/" + chemin.relative_to(dossier).as_posix()
            # Le nom des fichiers de assets/ contient leur empreinte : ils ne changent jamais.
            durable = adresse.startswith("/assets/")
            site[adresse] = preparer(
                chemin.read_bytes(),
                type_mime or "application/octet-stream",
                cache="public, max-age=31536000, immutable" if durable else "no-cache",
            )
    site["/"] = site["/index.html"]
    return site


class Donnees:
    """Les données exportées, relues quand le pipeline en publie de nouvelles."""

    def __init__(self) -> None:
        self._verrou = threading.Lock()
        self._version: tuple[str, int] | None = None
        self._prochaine = 0.0
        self._reponse: Reponse | None = None

    def reponse(self) -> Reponse:
        with self._verrou:
            if self._reponse is None or time.monotonic() >= self._prochaine:
                self._actualiser()
                self._prochaine = time.monotonic() + DELAI_VERIFICATION
            return self._reponse

    def _actualiser(self) -> None:
        try:
            dossier = export_web.dossier_source()
            modifie = (dossier / contrat.FICHIER_METADONNEES).stat().st_mtime_ns
            version = (str(dossier), modifie)
            if version == self._version:
                return
            texte = json.dumps(
                export_web.construire(dossier),
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
        except Exception as erreur:
            # Un pipeline en cours d'écriture ne doit pas faire tomber le dashboard.
            if self._reponse is None:
                raise
            print(f"[ALERTE] Données précédentes conservées : {erreur}", file=sys.stderr)
            return
        self._reponse = preparer(
            texte.encode("utf-8"),
            "application/json; charset=utf-8",
            etiquette=f'"{dossier.name}-{modifie}"',
        )
        self._version = version
        print(f"[INFO] Données chargées depuis {dossier}", flush=True)


def creer_serveur(adresse: str, port: int, dossier: Path = DOSSIER_SITE) -> ThreadingHTTPServer:
    site, donnees = charger_site(dossier), Donnees()
    donnees.reponse()  # une donnée illisible doit arrêter le démarrage, pas la première visite

    class Gestionnaire(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "immo-dashboard"
        sys_version = ""
        timeout = 30

        def do_GET(self) -> None:
            chemin = urlsplit(self.path).path
            if chemin == "/sante":
                self._envoyer(200, Reponse(b"ok", "text/plain; charset=utf-8", cache="no-store"))
            elif chemin == "/donnees.json":
                self._envoyer(200, donnees.reponse())
            elif chemin in site:
                self._envoyer(200, site[chemin])
            else:
                corps = b"Page introuvable."
                self._envoyer(404, Reponse(corps, "text/plain; charset=utf-8"))

        do_HEAD = do_GET

        def _envoyer(self, code: int, reponse: Reponse) -> None:
            if reponse.etiquette and self.headers.get("If-None-Match") == reponse.etiquette:
                self.send_response(304)
                self.send_header("ETag", reponse.etiquette)
                self.end_headers()
                return
            corps, compresse = reponse.corps, reponse.compresse
            if compresse and "gzip" not in self.headers.get("Accept-Encoding", ""):
                corps, compresse = gzip.decompress(corps), False
            self.send_response(code)
            self.send_header("Content-Type", reponse.type_mime)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", reponse.cache)
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("X-Content-Type-Options", "nosniff")
            if reponse.etiquette:
                self.send_header("ETag", reponse.etiquette)
            if compresse:
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(corps)

        def log_message(self, modele: str, *arguments) -> None:
            # Le test de santé, toutes les 30 secondes, noierait le journal.
            # Une requête illisible est refusée avant que son adresse soit connue.
            if not getattr(self, "path", "").startswith("/sante"):
                super().log_message(modele, *arguments)

    class Serveur(ThreadingHTTPServer):
        daemon_threads = True
        # Sous Windows, cette option laisserait deux programmes partager le port.
        allow_reuse_address = sys.platform != "win32"

    return Serveur((adresse, port), Gestionnaire)


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Sert le dashboard immobilier.")
    analyseur.add_argument("--adresse", default="127.0.0.1")
    analyseur.add_argument("--port", type=int, default=8501)
    options = analyseur.parse_args()

    # Dans un conteneur, le premier processus ignore l'arrêt s'il ne le traite pas lui-même.
    def arreter(*_) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, arreter)
    try:
        with creer_serveur(options.adresse, options.port) as serveur:
            print(f"[OK] Dashboard sur http://{options.adresse}:{options.port}", flush=True)
            serveur.serve_forever()
    except KeyboardInterrupt:
        print("[INFO] Dashboard arrêté.", flush=True)
    except OSError as erreur:
        print(f"[ERREUR] {erreur}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

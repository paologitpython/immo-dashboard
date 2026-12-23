"""Sert l'interface construite. Usage : python servir.py <dossier> <adresse> <port>"""

import functools
import http.server
import sys

dossier, adresse, port = sys.argv[1:4]
Serveur = http.server.SimpleHTTPRequestHandler
# Windows associe parfois « .js » à du texte : le navigateur refuserait alors les modules.
Serveur.extensions_map = {**Serveur.extensions_map, ".js": "text/javascript"}
Serveur.log_message = lambda *_: None
gestionnaire = functools.partial(Serveur, directory=dossier)
http.server.ThreadingHTTPServer((adresse, int(port)), gestionnaire).serve_forever()

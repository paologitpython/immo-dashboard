# =============================================================================
# Image du dashboard immo-dashboard (et de son pipeline de données).
#
# La même image sert trois usages :
#   - le dashboard :  docker run -p 8501:8501 immo-dashboard
#   - le pipeline :   docker run immo-dashboard pipeline
#   - Render, qui construit ce fichier et fournit le port par la variable PORT.
#
# L'image de base existe pour processeurs Intel/AMD (amd64) et ARM (arm64) :
# elle se construit telle quelle sous Linux, sous Windows et sur un Mac récent.
# =============================================================================
FROM python:3.12-slim

# - pas de fichiers .pyc ni de cache pip : image plus petite ;
# - sortie Python non tamponnée : les logs apparaissent tout de suite ;
# - pip réessaie : une connexion instable ne doit pas interrompre la
#   construction ;
# - HOME=/tmp : l'utilisateur de l'application n'a pas de dossier personnel.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=20 \
    PIP_RETRIES=10 \
    HOME=/tmp \
    PORT=8501 \
    IMMO_DATA_DIR=/donnees \
    IMMO_LOG_DIR=/donnees/logs

# curl sert à l'étape d'extraction (Bash) et au test de santé.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Un utilisateur sans privilèges : l'application ne tourne jamais en root.
RUN groupadd --gid 10001 immo \
    && useradd --uid 10001 --gid immo --no-create-home --shell /usr/sbin/nologin immo

WORKDIR /app

# Les dépendances d'abord : tant que requirements.txt ne change pas, Docker
# réutilise cette couche et ne réinstalle rien quand seul le code change.
# Les tests livrés avec les bibliothèques (68 Mo) ne servent pas ici.
# pip 25.2 reprend un téléchargement interrompu là où il s'est arrêté.
COPY requirements.txt .
RUN pip install --upgrade "pip>=25.2" \
    && pip install -r requirements.txt \
    && find /usr/local/lib/python3.12/site-packages -type d -name tests -prune -exec rm -rf {} +

# Le code appartient à root et reste en lecture seule pour l'application.
COPY .streamlit ./.streamlit
COPY scripts ./scripts
COPY pipeline ./pipeline
COPY app ./app
COPY data/secours ./data/secours

# Seul /donnees est accessible en écriture (données du pipeline et journaux).
# « chmod a+rX » garantit la lecture du code même si les fichiers ont été
# copiés depuis un système qui ne conserve pas les droits Unix (Windows).
RUN mkdir -p /donnees \
    && chown immo:immo /donnees \
    && chmod -R a+rX /app \
    && chmod 755 scripts/*.sh pipeline/*.sh

USER immo

EXPOSE 8501

# Docker interroge l'application toutes les 30 secondes : un conteneur
# « healthy » répond réellement, il ne se contente pas d'être démarré.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["bash", "scripts/healthcheck.sh"]

ENTRYPOINT ["bash", "scripts/entrypoint.sh"]
CMD ["app"]

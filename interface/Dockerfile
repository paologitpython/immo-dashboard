# Interface 3D : export des données, construction du site, puis simple serveur de fichiers.
# À construire depuis la racine du dépôt : docker build -f interface/Dockerfile .
FROM python:3.12-slim AS donnees
WORKDIR /projet
RUN pip install --no-cache-dir "pandas>=3.1,<4" "pyarrow>=26,<27"
COPY pipeline pipeline
COPY data/secours data/secours
RUN python -m pipeline.export_web donnees.json

FROM node:22-slim AS site
WORKDIR /interface
COPY interface/package.json interface/package-lock.json ./
# npm ignore en silence l'échec d'un paquet facultatif, même quand Vite en a besoin : après chaque
# essai, on vérifie donc que Vite se charge. Une coupure réseau ne fait pas échouer la construction.
RUN for essai in 1 2 3 4; do \
        npm ci --no-audit --no-fund --fetch-retries=5 && node -e "import('vite')" && exit 0; \
        sleep 3; \
    done; exit 1
COPY interface .
COPY --from=donnees /projet/donnees.json public/donnees.json
RUN npm run build

FROM python:3.12-slim
COPY interface/servir.py /servir.py
COPY --from=site /interface/dist /site
USER nobody
EXPOSE 8600
CMD ["python", "/servir.py", "/site", "0.0.0.0", "8600"]

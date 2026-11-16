# Organisation des données

Chaque dossier correspond à une étape du pipeline. Une étape ne lit que le
dossier de l'étape précédente et n'écrit que dans le sien.

| Dossier | Produit par | Contenu | Versionné dans Git |
|---|---|---|---|
| `raw/` | `pipeline/extraction.sh` (Bash) | Fichiers DVF compressés, contours GeoJSON, `manifeste.csv` | non |
| `clean/` | `pipeline/nettoyage.py` | `ventes.parquet`, `qualite_nettoyage.json` | non |
| `final/` | `pipeline/transformation.py` | Indicateurs prêts à afficher | non |
| `secours/` | `scripts/maj_instantane.sh` | Copie d'un `final/` valide | **oui** |

## Pourquoi un instantané de secours ?

Le dashboard lit `final/` quand ce dossier existe et respecte le contrat de
données (`pipeline/contrat.py`). Sinon, il lit `secours/`.

L'application démarre donc toujours : sans réseau, après un pipeline en
échec, ou sur un serveur qui n'exécute pas le pipeline (Render). La page
« Données et méthode » indique laquelle des deux sources est affichée.

L'instantané sert aussi de référentiel géographique de repli : si l'API Géo
ne fournit pas les contours d'un département, la transformation reprend
ceux de `secours/` et calcule quand même des ventes à jour.

## Mettre à jour l'instantané

```bash
./pipeline/run_pipeline.sh
./scripts/maj_instantane.sh
git add data/secours && git commit -m "data(secours): actualise l'instantané"
```

## Source et licence

Demandes de valeurs foncières géolocalisées (DGFiP, Etalab) et API Géo,
sous Licence Ouverte 2.0.

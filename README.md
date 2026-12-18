# PLM-EE Analytics — mini-projet Data Engineer / Data Scientist (automobile)

Projet d'entraînement qui couvre **chaque compétence de l'offre** *Data Engineer / Data Scientist — ALTEN Delivery Center Maroc*,
dans le contexte exact du poste : **données PLM de l'architecture électrique/électronique (EE) d'un constructeur automobile**.

> Scénario : vous êtes consultant·e chez un constructeur. L'équipe architecture EE veut (1) un pipeline fiable
> qui consolide les données PLM, bancs de test et terrain, (2) un dashboard qualité, et (3) un modèle qui prédit
> quelles demandes de modification (ECR) vont être en retard.

## Ce que le projet couvre

| Exigence de l'offre | Où dans le projet |
|---|---|
| Pipelines Data sous **Databricks** (lancement de jobs, analyse des résultats) | `notebooks/00→05`, job `databricks.yml` |
| **PySpark** | `src/plm/transformations.py`, notebooks 01–03 |
| **SQL** | Gold en Spark SQL (notebook 03) + `sql/analyses.sql` (window functions, CTE…) |
| Pipelines **Machine Learning** | `notebooks/04_ml_ecr_delay.py` (scikit-learn + **MLflow**) |
| **Power BI** | `powerbi/GUIDE_POWERBI.md` (modèle en étoile, DAX, 5 pages) |
| **PLM** + architecture **EE** | données générées (ECU, BOM, ECR, DTC, HIL) + `docs/CONCEPTS_PLM_EE.md` |
| Documentation technique | `docs/DOCUMENTATION_TECHNIQUE.md` |
| Formation utilisateurs | `docs/GUIDE_UTILISATEUR.md` |
| Maintenance / qualité | tests `pytest`, contrôles qualité dans le silver |

## Architecture (médaillon)

```
 Générateur Python ──► Volume /raw (CSV sales)
                          │
                    01 BRONZE  : brut, tout en string + métadonnées d'ingestion
                          │
                    02 SILVER  : typage, dédoublonnage, normalisation, contrôles qualité
                          │
                    03 GOLD    : modèle en étoile (dim/fact) + KPI qualité + scorecard fournisseurs
                          │
              ┌───────────┴───────────┐
        04 ML (MLflow)           05 Export
        gold_ml_ecr_risk              │
              └───────────┬───────────┘
                     Power BI
```

## Démarrage rapide — Databricks Free Edition (recommandé, gratuit, rien à installer)

1. Créez un compte sur **Databricks Free Edition** (cherchez « Databricks Free Edition signup »).
2. Mettez ce dossier sur GitHub, puis dans Databricks : **Workspace → Create → Git folder** → URL du repo.
   *(Sans GitHub : Workspace → Import, et importez les dossiers `src/` et `notebooks/` en gardant la même arborescence.)*
3. Ouvrez `notebooks/00_setup_generate_data` → **Run all**. Puis 01, 02, 03, 04, 05 dans l'ordre.
4. Créez le **job** : soit via l'UI (*Jobs & Pipelines → Create job*, 6 tâches notebook chaînées), soit en ligne de commande :
   ```
   databricks bundle deploy
   databricks bundle run plm_pipeline
   ```
5. Analysez le run du job : durée de chaque tâche, logs, **Spark UI** / **Query profile** d'une requête gold.
6. Ouvrez l'expérience MLflow `plm_ecr_delay` : comparez les 2 runs.
7. Construisez le dashboard en suivant `powerbi/GUIDE_POWERBI.md`.

## Démarrage local (optionnel)

```
pip install -r requirements.txt
python src/plm/generate_data.py      # juste les données (aucune dépendance)
pytest -q                            # tests des transformations
python run_local.py                  # pipeline complet
```
PySpark local nécessite Java (8/11/17). Sous **Windows**, l'écriture Parquet demande `winutils.exe` : utilisez plutôt **WSL** ou Databricks.

## Arborescence

```
├── databricks.yml              job Databricks (Asset Bundle)
├── run_local.py                exécute tout le pipeline en local
├── src/plm/
│   ├── generate_data.py        données synthétiques PLM/EE (volontairement sales)
│   ├── io.py                   lecture/écriture Databricks (Delta/UC) ou local (Parquet)
│   └── transformations.py      règles de nettoyage PySpark (testées)
├── notebooks/                  00 setup → 01 bronze → 02 silver → 03 gold → 04 ML → 05 export
├── sql/analyses.sql
├── powerbi/GUIDE_POWERBI.md
├── tests/test_transformations.py
└── docs/                       concepts PLM/EE, doc technique, guide utilisateur
```

# Documentation technique — PLM-EE Analytics

*Modèle de documentation tel qu'on le livre à un client. Complétez-le au fil de vos modifications.*

## 1. Objet
Consolider les données PLM (référentiel ECU, BOM, ECR), de validation (bancs HIL/CEM…) et terrain (DTC)
dans un lakehouse Databricks, exposer des KPI qualité dans Power BI et prédire le retard des ECR.

## 2. Architecture
- **Stockage** : Unity Catalog, catalogue `workspace`, schéma `plm`, tables Delta préfixées par couche (`bronze_`, `silver_`, `gold_`).
- **Fichiers bruts** : volume `/Volumes/workspace/plm/raw` ; exports CSV : `/Volumes/workspace/plm/exports`.
- **Calcul** : serverless (job `plm-ee-pipeline`, 6 tâches séquentielles, planifié 6h00 Africa/Casablanca).
- **ML** : scikit-learn, suivi MLflow (expérience `/Users/<user>/plm_ecr_delay`).
- **Code** : logique réutilisable dans `src/plm/` (testée), orchestration dans `notebooks/`.

## 3. Flux de données

| Étape | Notebook | Entrée | Sortie | Stratégie |
|---|---|---|---|---|
| Génération | 00 | — | 6 CSV | overwrite |
| Bronze | 01 | CSV | `bronze_*` (string + `_ingested_at`, `_source_file`) | overwrite |
| Silver | 02 | `bronze_*` | `silver_*` typées et dédoublonnées | overwrite + contrôles bloquants |
| Gold | 03 | `silver_*` | dims, faits, agrégats | overwrite |
| ML | 04 | `gold_fact_ecr`, `gold_part_quality` | `gold_ml_ecr_risk` + runs MLflow | overwrite |
| Export | 05 | `gold_*` | CSV | overwrite |

## 4. Règles de qualité (silver)

| Table | Règle | Traitement |
|---|---|---|
| parts | `domain` saisi de façon incohérente (`adas`, ` ADAS `) | normalisation vers 6 valeurs canoniques |
| parts | coût avec virgule décimale | `try_cast(regexp_replace(',', '.'))` |
| parts | dates `yyyy-MM-dd` et `dd/MM/yyyy` mélangées | parsing multi-formats |
| parts | doublons d'export | `dropDuplicates(part_number)` |
| parts | fournisseur vide | `UNKNOWN` |
| tests | résultats `PASS/Passed/OK/NOK…` | normalisation `PASS`/`FAIL`, sinon rejet |
| dtc | kilométrage négatif | ligne rejetée |
| dtc | doublons de télémétrie | `dropDuplicates(event_id)` |
| ecr | cible | `is_late = lead_time_days > SLA(priorité)`, seulement si `Closed` |

Contrôles bloquants (le job échoue) : unicité `part_number`, `domain` non nul, coût > 0, dates ECR parsées,
`closed_date ≥ opened_date`, intégrité référentielle tests → parts.

## 5. Dictionnaire des tables gold (extrait)

| Table | Colonne | Description |
|---|---|---|
| `gold_part_quality` | `test_fail_rate` | échecs / tests banc |
| | `dtc_per_1000_vehicles` | véhicules distincts avec DTC × 1000 / parc estimé (somme des volumes projets) |
| | `rank_worst_in_domain` | rang (1 = pire taux d'échec) dans le domaine |
| `gold_fact_ecr` | `sla_days` | Critical 10 j, High 20, Medium 35, Low 60 |
| | `age_days` | âge des ECR ouvertes à la date de référence 2026-12-01 |
| `gold_ml_ecr_risk` | `risk_score` | probabilité de retard (0–1) |
| | `risk_level` | Faible < 0.4 ≤ Moyen < 0.7 ≤ Élevé |

## 6. Modèle ML
- Problème : classification binaire, cible `is_late`.
- Split temporel : entraînement sur ECR ouvertes avant le 2025-07-01, test après.
- Features : priorité, raison, domaine, fournisseur, révision HW, effort, nb réseaux impactés, présence Ethernet, taux d'échec banc, DTC/1000.
- Exclues pour **fuite de données** : `ecr_late_rate`, `ecr_avg_lead_time`.
- Sélection : meilleure AUC entre régression logistique et HistGradientBoosting.

## 7. Exploitation
- **Relancer** : Jobs → `plm-ee-pipeline` → *Run now* ; en cas d'échec, *Repair run* ne relance que les tâches en erreur.
- **Diagnostiquer** : sortie de la cellule en erreur → Spark UI / Query profile (skew, shuffle, spill).
- **Erreurs fréquentes** :
  - `CAST_INVALID_INPUT` → valeur sale non gérée : utiliser `try_cast`.
  - `TABLE_OR_VIEW_NOT_FOUND` → une étape amont n'a pas tourné.
  - `Dossier src/plm introuvable` → le notebook n'est pas dans un Git folder avec `src/`.

## 8. Historique des versions
| Version | Date | Auteur | Changement |
|---|---|---|---|
| 1.0 | | | Version initiale |

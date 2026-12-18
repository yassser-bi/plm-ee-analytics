# Databricks notebook source
# MAGIC %md
# MAGIC # 04 — ML : prédire le retard des demandes de modification (ECR)
# MAGIC **Question métier** : parmi les ECR encore ouvertes, lesquelles risquent de dépasser leur SLA ?
# MAGIC → l'équipe PLM peut prioriser et relancer les fournisseurs à temps.
# MAGIC
# MAGIC - Cible : `is_late` (1 si `lead_time_days > sla_days`), connue uniquement pour les ECR clôturées
# MAGIC - Split **temporel** (train = passé, test = récent) : c'est comme ça que le modèle sera utilisé
# MAGIC - 2 modèles comparés dans **MLflow**, le meilleur score les ECR ouvertes → table `gold_ml_ecr_risk`

# COMMAND ----------

# MAGIC %pip install -q mlflow scikit-learn

# COMMAND ----------

import os, sys

def _add_src_to_path():
    d = os.getcwd()
    for _ in range(5):
        if os.path.isdir(os.path.join(d, "src", "plm")):
            sys.path.insert(0, os.path.join(d, "src"))
            return
        d = os.path.dirname(d)
    raise RuntimeError("Dossier src/plm introuvable")

_add_src_to_path()

import mlflow
import mlflow.sklearn
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from plm import io

spark = io.get_spark()

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Construction du dataset
# MAGIC ⚠️ **Fuite de données (data leakage)** : `gold_part_quality` contient `ecr_late_rate` et
# MAGIC `ecr_avg_lead_time`, calculés à partir de la cible elle-même. On ne les prend **pas** comme features.

# COMMAND ----------

ecr = io.read_table(spark, "gold", "fact_ecr")
pq = io.read_table(spark, "gold", "part_quality").select(
    "part_number", "hw_revision", "test_fail_rate", "dtc_per_1000_vehicles")

df = ecr.join(pq, "part_number", "left").toPandas()   # ~3000 lignes : pandas suffit largement

CAT = ["priority", "reason", "domain", "supplier", "hw_revision"]
NUM = ["effort_days", "nb_networks", "has_ethernet", "test_fail_rate", "dtc_per_1000_vehicles"]
TARGET = "is_late"

df["opened_date"] = pd.to_datetime(df["opened_date"])
closed = df[df["status"] == "Closed"].dropna(subset=[TARGET])
open_ecr = df[df["status"].isin(["Open", "In Review"])]

cutoff = pd.Timestamp("2025-07-01")
train, test = closed[closed.opened_date < cutoff], closed[closed.opened_date >= cutoff]
X_train, y_train = train[CAT + NUM], train[TARGET].astype(int)
X_test, y_test = test[CAT + NUM], test[TARGET].astype(int)
print(f"train={len(train)}  test={len(test)}  à scorer={len(open_ecr)}  taux de retard train={y_train.mean():.1%}")

# COMMAND ----------

# MAGIC %md ## 2. Entraînement + suivi MLflow

# COMMAND ----------

if io.IS_DATABRICKS:
    user = spark.sql("SELECT current_user()").first()[0]
    mlflow.set_experiment(f"/Users/{user}/plm_ecr_delay")
else:
    mlflow.set_experiment("plm_ecr_delay")

def make_pipeline(model, scale: bool):
    """Prétraitement + modèle dans UN objet : le même code sert à l'entraînement et au scoring."""
    num_steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale:  # la régression logistique a besoin de variables à la même échelle, pas les arbres
        num_steps.append(("scaler", StandardScaler()))
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT),
        ("num", Pipeline(num_steps), NUM),
    ])
    return Pipeline([("pre", pre), ("model", model)])

CANDIDATES = {
    "logistic_regression": make_pipeline(LogisticRegression(max_iter=1000, class_weight="balanced"), scale=True),
    "hist_gradient_boosting": make_pipeline(HistGradientBoostingClassifier(max_depth=4, learning_rate=0.08,
                                                                           max_iter=300, random_state=42), scale=False),
}

results = {}
for name, pipe in CANDIDATES.items():
    with mlflow.start_run(run_name=name) as run:
        pipe.fit(X_train, y_train)
        proba = pipe.predict_proba(X_test)[:, 1]
        pred = (proba >= 0.5).astype(int)
        metrics = {
            "auc": roc_auc_score(y_test, proba),
            "f1": f1_score(y_test, pred),
            "precision": precision_score(y_test, pred),
            "recall": recall_score(y_test, pred),
        }
        mlflow.log_params({"model": name, "n_train": len(X_train), "cutoff": str(cutoff.date()),
                           "features": ",".join(CAT + NUM)})
        mlflow.log_metrics(metrics)
        mlflow.sklearn.log_model(pipe, "model", input_example=X_train.head(5))
        results[name] = (metrics, pipe, run.info.run_id)
        print(f"{name:<25} " + "  ".join(f"{k}={v:.3f}" for k, v in metrics.items()))

best_name = max(results, key=lambda k: results[k][0]["auc"])
best_pipe = results[best_name][1]
print(f"\n🏆 Meilleur modèle : {best_name} (run {results[best_name][2]})")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Interprétation : quelles variables comptent ?
# MAGIC Permutation importance = baisse d'AUC quand on mélange une variable. Indispensable pour
# MAGIC expliquer le modèle aux équipes métier.

# COMMAND ----------

from sklearn.inspection import permutation_importance

imp = permutation_importance(best_pipe, X_test, y_test, scoring="roc_auc", n_repeats=5, random_state=42)
importance = (pd.DataFrame({"feature": CAT + NUM, "importance": imp.importances_mean})
              .sort_values("importance", ascending=False))
print(importance.to_string(index=False))

# COMMAND ----------

# MAGIC %md ## 4. Scoring des ECR ouvertes → table gold pour Power BI

# COMMAND ----------

scored = open_ecr[["ecr_id", "part_number", "project_code", "domain", "supplier", "priority",
                   "reason", "opened_date", "due_date", "age_days"]].copy()
scored["risk_score"] = best_pipe.predict_proba(open_ecr[CAT + NUM])[:, 1].round(4)
scored["risk_level"] = pd.cut(scored["risk_score"], [-0.01, 0.4, 0.7, 1.0], labels=["Faible", "Moyen", "Élevé"]).astype(str)
scored["model_name"] = best_name
scored["opened_date"] = scored["opened_date"].dt.date

io.write_table(spark.createDataFrame(scored), "gold", "ml_ecr_risk")
print(scored.sort_values("risk_score", ascending=False).head(10).to_string(index=False))

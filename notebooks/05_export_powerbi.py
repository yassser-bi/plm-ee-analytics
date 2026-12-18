# Databricks notebook source
# MAGIC %md
# MAGIC # 05 — Export Power BI
# MAGIC Deux façons de brancher Power BI :
# MAGIC 1. **Connecteur Azure Databricks** (recommandé, DirectQuery ou Import) → lit directement les tables `gold_*`
# MAGIC 2. **Fichiers CSV** (plan B, sans configuration) → ce notebook les écrit dans le volume `exports`
# MAGIC    (téléchargeables via `Catalog > workspace > plm > Volumes > exports`)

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

from plm import io

spark = io.get_spark()

GOLD_TABLES = ["dim_part", "dim_project", "fact_ecr", "fact_tests_daily", "fact_dtc_monthly",
               "part_quality", "supplier_scorecard", "ml_ecr_risk"]

for t in GOLD_TABLES:
    io.export_csv(io.read_table(spark, "gold", t), t)

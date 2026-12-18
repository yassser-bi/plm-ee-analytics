# Databricks notebook source
# MAGIC %md
# MAGIC # 02 — Silver : nettoyage, typage, qualité
# MAGIC Les règles sont dans `src/plm/transformations.py` (fonctions pures, testées par pytest).
# MAGIC Ici on les applique, puis on **mesure la qualité** avant/après.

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

from pyspark.sql import functions as F
from plm import io
from plm import transformations as T

spark = io.get_spark()

# COMMAND ----------

CLEANERS = {
    "parts": T.clean_parts,
    "projects": T.clean_projects,
    "bom": T.clean_bom,
    "tests": T.clean_tests,
    "dtc": T.clean_dtc,
    "ecr": T.clean_ecr,
}

report = []
for table, clean in CLEANERS.items():
    bronze = io.read_table(spark, "bronze", table).drop("_ingested_at", "_source_file")
    silver = clean(bronze)
    io.write_table(silver, "silver", table)
    n_in, n_out = bronze.count(), io.read_table(spark, "silver", table).count()
    report.append((table, n_in, n_out, n_in - n_out))

print(f"{'table':<10}{'bronze':>9}{'silver':>9}{'rejetés':>9}")
for r in report:
    print(f"{r[0]:<10}{r[1]:>9}{r[2]:>9}{r[3]:>9}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### Contrôles qualité (data quality checks)
# MAGIC En production on ferait échouer le job si une règle critique est violée.

# COMMAND ----------

parts = io.read_table(spark, "silver", "parts")
ecr = io.read_table(spark, "silver", "ecr")
tests = io.read_table(spark, "silver", "tests")

checks = {
    "parts: part_number unique": parts.count() == parts.select("part_number").distinct().count(),
    "parts: domain jamais NULL": parts.filter(F.col("domain").isNull()).count() == 0,
    "parts: coût > 0": parts.filter(~(F.col("unit_cost_eur") > 0)).count() == 0,
    "ecr: dates parsées": ecr.filter(F.col("opened_date").isNull()).count() == 0,
    "ecr: closed >= opened": ecr.filter(F.col("closed_date") < F.col("opened_date")).count() == 0,
    "tests: part_number connu (intégrité référentielle)":
        tests.join(parts, "part_number", "left_anti").count() == 0,
}
for name, ok in checks.items():
    print(("✅" if ok else "❌"), name)

assert all(checks.values()), "Contrôle qualité en échec : voir ci-dessus"

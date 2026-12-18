# Databricks notebook source
# MAGIC %md
# MAGIC # 01 — Bronze : ingestion brute
# MAGIC Règle d'or du bronze : **on ne transforme rien**. Tout est lu en `string`, on ajoute seulement
# MAGIC des métadonnées de traçabilité (date d'ingestion, fichier source). On peut toujours rejouer le silver.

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

spark = io.get_spark()

# COMMAND ----------

SOURCES = {
    "parts": "ecu_parts.csv",
    "projects": "vehicle_projects.csv",
    "bom": "bom.csv",
    "tests": "test_results.csv",
    "dtc": "dtc_events.csv",
    "ecr": "change_requests.csv",
}

for table, file_name in SOURCES.items():
    df = (io.read_raw_csv(spark, file_name)
          .withColumn("_ingested_at", F.current_timestamp())
          .withColumn("_source_file", F.col("_metadata.file_path")))  # input_file_name() n'existe pas en Unity Catalog
    io.write_table(df, "bronze", table)
    print(f"  {table:<10} {df.count():>7} lignes")

# COMMAND ----------

# MAGIC %md
# MAGIC ### Exploration rapide
# MAGIC Combien de valeurs distinctes pour `domain` ? C'est le premier signal d'un problème de qualité.

# COMMAND ----------

spark.sql(f"""
    SELECT domain, COUNT(*) AS n
    FROM {io.table_name('bronze', 'parts')}
    GROUP BY domain ORDER BY n DESC
""").show(truncate=False)

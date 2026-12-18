# Databricks notebook source
# MAGIC %md
# MAGIC # 00 — Setup & génération des données brutes
# MAGIC Crée le schéma `workspace.plm`, les volumes `raw` / `exports`, puis génère les CSV synthétiques
# MAGIC directement dans le volume (pas besoin d'upload).

# COMMAND ----------

import os, sys

def _add_src_to_path():
    d = os.getcwd()
    for _ in range(5):
        if os.path.isdir(os.path.join(d, "src", "plm")):
            sys.path.insert(0, os.path.join(d, "src"))
            return
        d = os.path.dirname(d)
    raise RuntimeError("Dossier src/plm introuvable : lancez depuis la racine du repo ou un Git folder Databricks")

_add_src_to_path()

from plm import io
from plm.generate_data import generate

spark = io.get_spark()
io.setup(spark)
print("Données brutes ->", io.RAW_PATH)

# COMMAND ----------

counts = generate(io.RAW_PATH)
for name, n in counts.items():
    print(f"{name:<18} {n:>7} lignes")

# COMMAND ----------

# MAGIC %md
# MAGIC **À faire** : ouvrez `Catalog > workspace > plm > Volumes > raw` et regardez les fichiers.
# MAGIC Repérez à l'œil les problèmes de qualité (dates en 2 formats, `domain` mal saisi, coûts avec virgule...).

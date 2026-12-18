# Databricks notebook source
# MAGIC %md
# MAGIC # 03 — Gold : modèle en étoile + KPI pour Power BI
# MAGIC On construit volontairement certaines tables en **SQL** et d'autres en **DataFrame API** :
# MAGIC il faut être à l'aise avec les deux.
# MAGIC
# MAGIC | Table | Type | Grain |
# MAGIC |---|---|---|
# MAGIC | `gold_dim_part` | dimension | 1 ligne / ECU |
# MAGIC | `gold_dim_project` | dimension | 1 ligne / projet véhicule |
# MAGIC | `gold_fact_ecr` | fait | 1 ligne / ECR |
# MAGIC | `gold_fact_tests_daily` | fait | part × jour × type de test |
# MAGIC | `gold_fact_dtc_monthly` | fait | part × projet × mois |
# MAGIC | `gold_part_quality` | agrégat | 1 ligne / ECU (score qualité) |
# MAGIC | `gold_supplier_scorecard` | agrégat | 1 ligne / fournisseur |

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

from pyspark.sql import functions as F, Window
from plm import io

spark = io.get_spark()
for t in ["parts", "projects", "bom", "tests", "dtc", "ecr"]:
    io.read_table(spark, "silver", t)  # en local : enregistre les vues temporaires
S = lambda t: io.table_name("silver", t)

# COMMAND ----------

# MAGIC %md ## Dimensions

# COMMAND ----------

dim_part = spark.sql(f"""
    SELECT p.*,
           COUNT(DISTINCT b.project_code) AS nb_projects_using
    FROM {S('parts')} p
    LEFT JOIN {S('bom')} b USING (part_number)
    GROUP BY ALL
""")
io.write_table(dim_part, "gold", "dim_part")

dim_project = spark.sql(f"""
    SELECT pr.*, COUNT(b.part_number) AS nb_ecu, SUM(b.quantity) AS nb_ecu_units
    FROM {S('projects')} pr
    LEFT JOIN {S('bom')} b USING (project_code)
    GROUP BY ALL
""")
io.write_table(dim_project, "gold", "dim_project")

# COMMAND ----------

# MAGIC %md ## Faits

# COMMAND ----------

# --- ECR : SQL avec CTE ---
fact_ecr = spark.sql(f"""
    WITH e AS (
        SELECT e.*, p.domain, p.supplier
        FROM {S('ecr')} e
        LEFT JOIN {S('parts')} p USING (part_number)
    )
    SELECT ecr_id, part_number, project_code, domain, supplier, priority, reason,
           impacted_networks, nb_networks, has_ethernet, effort_days, status,
           opened_date, closed_date, due_date, sla_days, lead_time_days, is_late,
           -- date de référence = date d'extraction des données synthétiques (cf. generate_data.py)
           CASE WHEN status IN ('Open', 'In Review') THEN datediff(DATE'2026-12-01', opened_date) END AS age_days
    FROM e
""")
io.write_table(fact_ecr, "gold", "fact_ecr")

# --- Tests : DataFrame API ---
tests = io.read_table(spark, "silver", "tests")
fact_tests = (tests.groupBy("part_number", "test_date", "test_type")
              .agg(F.count("*").alias("n_tests"), F.sum("is_fail").alias("n_fail"),
                   F.avg("duration_min").alias("avg_duration_min")))
io.write_table(fact_tests, "gold", "fact_tests_daily")

# --- DTC : DataFrame API ---
dtc = io.read_table(spark, "silver", "dtc")
fact_dtc = (dtc.withColumn("month", F.trunc("event_date", "month"))
            .groupBy("part_number", "project_code", "month")
            .agg(F.count("*").alias("n_events"),
                 F.countDistinct("vin").alias("n_vehicles"),
                 F.sum(F.when(F.col("severity") == 3, 1).otherwise(0)).alias("n_critical"),
                 F.avg("mileage_km").alias("avg_mileage_km")))
io.write_table(fact_dtc, "gold", "fact_dtc_monthly")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Agrégats métier
# MAGIC `gold_part_quality` sert aussi de **feature store** simplifié pour le modèle ML (notebook 04).

# COMMAND ----------

part_quality = spark.sql(f"""
    WITH t AS (
        SELECT part_number, COUNT(*) AS tests_total, SUM(is_fail) AS tests_failed
        FROM {S('tests')} GROUP BY part_number
    ),
    d AS (
        SELECT part_number, COUNT(*) AS dtc_events, COUNT(DISTINCT vin) AS dtc_vehicles
        FROM {S('dtc')} GROUP BY part_number
    ),
    fleet AS (  -- parc estimé équipé de la pièce = somme des volumes des projets qui l'utilisent
        SELECT b.part_number, SUM(pr.planned_volume) AS fleet_size
        FROM {S('bom')} b JOIN {S('projects')} pr USING (project_code)
        GROUP BY b.part_number
    ),
    e AS (
        SELECT part_number, COUNT(*) AS ecr_count,
               AVG(lead_time_days) AS ecr_avg_lead_time,
               AVG(is_late) AS ecr_late_rate
        FROM {S('ecr')} GROUP BY part_number
    )
    SELECT p.part_number, p.part_name, p.domain, p.supplier, p.hw_revision,
           COALESCE(t.tests_total, 0) AS tests_total,
           COALESCE(t.tests_failed, 0) AS tests_failed,
           ROUND(t.tests_failed / t.tests_total, 4) AS test_fail_rate,
           COALESCE(d.dtc_events, 0) AS dtc_events,
           f.fleet_size,
           ROUND(1000 * COALESCE(d.dtc_vehicles, 0) / f.fleet_size, 3) AS dtc_per_1000_vehicles,
           COALESCE(e.ecr_count, 0) AS ecr_count,
           ROUND(e.ecr_avg_lead_time, 1) AS ecr_avg_lead_time,
           ROUND(e.ecr_late_rate, 3) AS ecr_late_rate
    FROM {S('parts')} p
    LEFT JOIN t USING (part_number)
    LEFT JOIN d USING (part_number)
    LEFT JOIN fleet f USING (part_number)
    LEFT JOIN e USING (part_number)
""")

# Rang qualité dans chaque domaine (window function)
w = Window.partitionBy("domain").orderBy(F.col("test_fail_rate").desc_nulls_last())
part_quality = part_quality.withColumn("rank_worst_in_domain", F.dense_rank().over(w))
io.write_table(part_quality, "gold", "part_quality")

# COMMAND ----------

pq = io.read_table(spark, "gold", "part_quality")
supplier_scorecard = (pq.groupBy("supplier")
    .agg(F.countDistinct("part_number").alias("nb_parts"),
         (F.sum("tests_failed") / F.sum("tests_total")).alias("test_fail_rate"),
         F.sum("dtc_events").alias("dtc_events"),
         F.avg("dtc_per_1000_vehicles").alias("avg_dtc_per_1000_vehicles"),
         F.avg("ecr_late_rate").alias("ecr_late_rate"))
    .withColumn("rank", F.dense_rank().over(Window.orderBy(F.col("test_fail_rate").desc()))))
io.write_table(supplier_scorecard, "gold", "supplier_scorecard")
supplier_scorecard.orderBy("rank").show(truncate=False)

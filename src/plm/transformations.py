"""
Transformations Bronze -> Silver : fonctions pures (DataFrame in -> DataFrame out),
donc testables unitairement (voir tests/test_transformations.py).

Compatible mode ANSI (activé par défaut sur Databricks serverless) : on utilise
try_cast / try_to_timestamp pour ne pas planter sur une valeur sale.
"""
from pyspark.sql import DataFrame, Column, functions as F

CANONICAL_DOMAINS = ["Body", "ADAS", "Powertrain", "Chassis", "Infotainment", "Connectivity"]
PRIORITY_SLA_DAYS = {"Critical": 10, "High": 20, "Medium": 35, "Low": 60}


# ---------- helpers génériques ----------
def to_double(col_name: str) -> Column:
    """'123,45' ou '123.45' -> 123.45 ; valeur invalide -> NULL (au lieu d'une erreur)."""
    return F.expr(f"try_cast(regexp_replace(trim({col_name}), ',', '.') AS DOUBLE)")


def to_int(col_name: str) -> Column:
    return F.expr(f"try_cast(trim({col_name}) AS INT)")


def parse_date_multi(col_name: str, formats=("yyyy-MM-dd", "dd/MM/yyyy")) -> Column:
    """Essaie plusieurs formats, garde le premier qui marche."""
    return F.coalesce(*[F.to_date(F.try_to_timestamp(F.col(col_name), F.lit(f))) for f in formats])


def standardize_domain(c: Column) -> Column:
    """' adas ' / 'ADAS' / 'adas' -> 'ADAS' ; 'body' -> 'Body' ; inconnu -> NULL."""
    key = F.upper(F.trim(c))
    expr = None
    for d in CANONICAL_DOMAINS:
        expr = (F.when(key == d.upper(), F.lit(d)) if expr is None
                else expr.when(key == d.upper(), F.lit(d)))
    return expr


def normalize_test_result(c: Column) -> Column:
    key = F.upper(F.trim(c))
    return (F.when(key.isin("PASS", "PASSED", "OK"), F.lit("PASS"))
             .when(key.isin("FAIL", "FAILED", "NOK", "KO"), F.lit("FAIL")))


# ---------- tables silver ----------
def clean_parts(df: DataFrame) -> DataFrame:
    return (df
            .withColumn("part_number", F.upper(F.trim("part_number")))
            .withColumn("domain", standardize_domain(F.col("domain")))
            .withColumn("supplier", F.when(F.trim("supplier") == "", None).otherwise(F.trim("supplier")))
            .withColumn("supplier", F.coalesce("supplier", F.lit("UNKNOWN")))
            .withColumn("created_date", parse_date_multi("created_date"))
            .withColumn("unit_cost_eur", to_double("unit_cost_eur"))
            .dropDuplicates(["part_number"])
            .select("part_number", "part_name", "domain", "supplier", "hw_revision",
                    "sw_version", "lifecycle_state", "created_date", "unit_cost_eur"))


def clean_projects(df: DataFrame) -> DataFrame:
    return (df.withColumn("sop_date", parse_date_multi("sop_date"))
              .withColumn("planned_volume", to_int("planned_volume")))


def clean_bom(df: DataFrame) -> DataFrame:
    return (df.withColumn("part_number", F.upper(F.trim("part_number")))
              .withColumn("quantity", to_int("quantity"))
              .dropDuplicates(["project_code", "part_number"]))


def clean_tests(df: DataFrame) -> DataFrame:
    return (df
            .withColumn("part_number", F.upper(F.trim("part_number")))
            .withColumn("test_date", parse_date_multi("test_date"))
            .withColumn("result", normalize_test_result(F.col("result")))
            .withColumn("is_fail", (F.col("result") == "FAIL").cast("int"))
            .withColumn("duration_min", to_int("duration_min"))
            .filter(F.col("result").isNotNull() & F.col("test_date").isNotNull())
            .dropDuplicates(["test_id"]))


def clean_dtc(df: DataFrame) -> DataFrame:
    return (df
            .withColumn("part_number", F.upper(F.trim("part_number")))
            .withColumn("event_ts", F.try_to_timestamp(F.col("event_ts"), F.lit("yyyy-MM-dd HH:mm:ss")))
            .withColumn("event_date", F.to_date("event_ts"))
            .withColumn("mileage_km", to_int("mileage_km"))
            .withColumn("severity", to_int("severity"))
            .filter((F.col("mileage_km") >= 0) & F.col("event_ts").isNotNull())
            .dropDuplicates(["event_id"]))


def clean_ecr(df: DataFrame) -> DataFrame:
    sla = None
    for prio, days in PRIORITY_SLA_DAYS.items():
        sla = (F.when(F.col("priority") == prio, F.lit(days)) if sla is None
               else sla.when(F.col("priority") == prio, F.lit(days)))
    nets = F.split(F.coalesce(F.col("impacted_networks"), F.lit("")), r"\|")
    return (df
            .withColumn("part_number", F.upper(F.trim("part_number")))
            .withColumn("opened_date", parse_date_multi("opened_date"))
            .withColumn("closed_date", parse_date_multi("closed_date"))
            .withColumn("effort_days", to_int("effort_days"))
            .withColumn("nb_networks", F.size(F.filter(nets, lambda x: x != "")))
            .withColumn("has_ethernet", F.array_contains(nets, "Ethernet").cast("int"))
            .withColumn("sla_days", sla)
            .withColumn("due_date", F.date_add("opened_date", F.col("sla_days")))
            .withColumn("lead_time_days", F.datediff("closed_date", "opened_date"))
            .withColumn("is_late",
                        F.when(F.col("status") == "Closed",
                               (F.col("lead_time_days") > F.col("sla_days")).cast("int")))
            .dropDuplicates(["ecr_id"]))

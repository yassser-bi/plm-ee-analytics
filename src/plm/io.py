"""
Couche d'accès aux données : le même code tourne sur Databricks (Unity Catalog + Delta)
et en local (Parquet + vues temporaires).
"""
import os

IS_DATABRICKS = "DATABRICKS_RUNTIME_VERSION" in os.environ

CATALOG = os.getenv("PLM_CATALOG", "workspace")  # "workspace" = catalogue par défaut de Databricks Free Edition
SCHEMA = os.getenv("PLM_SCHEMA", "plm")

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

if IS_DATABRICKS:
    RAW_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
    EXPORT_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/exports"
else:
    RAW_PATH = os.path.join(_PROJECT_ROOT, "data", "raw")
    EXPORT_PATH = os.path.join(_PROJECT_ROOT, "exports")
    LAKEHOUSE_PATH = os.path.join(_PROJECT_ROOT, "lakehouse")


def get_spark():
    from pyspark.sql import SparkSession
    if IS_DATABRICKS:
        return SparkSession.builder.getOrCreate()
    return (SparkSession.builder.master("local[*]").appName("plm-ee-local")
            .config("spark.sql.shuffle.partitions", "4")
            .config("spark.sql.ansi.enabled", "true")   # même comportement strict que Databricks serverless
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate())


def setup(spark):
    """Crée schéma + volumes (Databricks) ou dossiers (local)."""
    if IS_DATABRICKS:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
        spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw")
        spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.exports")
    else:
        for p in (RAW_PATH, EXPORT_PATH, LAKEHOUSE_PATH):
            os.makedirs(p, exist_ok=True)


def table_name(layer: str, name: str) -> str:
    """Nom utilisable dans spark.sql(...). Ex : table_name('silver', 'ecr')."""
    if IS_DATABRICKS:
        return f"{CATALOG}.{SCHEMA}.{layer}_{name}"
    return f"{layer}_{name}"  # vue temporaire en local


def read_raw_csv(spark, file_name: str):
    """Lecture brute : tout en string (le typage se fait en silver)."""
    return (spark.read.option("header", True).option("inferSchema", False)
            .csv(os.path.join(RAW_PATH, file_name) if not IS_DATABRICKS else f"{RAW_PATH}/{file_name}"))


def write_table(df, layer: str, name: str):
    if IS_DATABRICKS:
        (df.write.format("delta").mode("overwrite")
           .option("overwriteSchema", "true").saveAsTable(table_name(layer, name)))
    else:
        path = os.path.join(LAKEHOUSE_PATH, layer, name)
        df.write.mode("overwrite").parquet(path)
        df.sparkSession.read.parquet(path).createOrReplaceTempView(table_name(layer, name))
    print(f"[OK] {layer}.{name} écrit")


def read_table(spark, layer: str, name: str):
    if IS_DATABRICKS:
        return spark.table(table_name(layer, name))
    df = spark.read.parquet(os.path.join(LAKEHOUSE_PATH, layer, name))
    df.createOrReplaceTempView(table_name(layer, name))
    return df


def export_csv(df, name: str):
    """Export d'une petite table gold en CSV (pour Power BI en mode 'import fichier')."""
    os.makedirs(EXPORT_PATH, exist_ok=True) if not IS_DATABRICKS else None
    path = f"{EXPORT_PATH}/{name}.csv"
    df.toPandas().to_csv(path, index=False)
    print(f"[OK] export {path}")

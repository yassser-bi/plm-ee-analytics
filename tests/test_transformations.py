"""Tests unitaires des règles silver.   Lancer :  pytest -q"""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession, functions as F  # noqa: E402
from plm import transformations as T  # noqa: E402


@pytest.fixture(scope="session")
def spark():
    s = (SparkSession.builder.master("local[1]").appName("tests")
         .config("spark.sql.ansi.enabled", "true")
         .config("spark.sql.shuffle.partitions", "1").getOrCreate())
    yield s
    s.stop()


def test_standardize_domain(spark):
    df = spark.createDataFrame([("adas",), (" ADAS ",), ("Body",), ("xyz",)], ["d"])
    out = [r[0] for r in df.select(T.standardize_domain(F.col("d"))).collect()]
    assert out == ["ADAS", "ADAS", "Body", None]


def test_parse_date_multi(spark):
    df = spark.createDataFrame([("2024-03-01",), ("01/03/2024",), ("n'importe quoi",), (None,)], ["d"])
    out = [r[0] for r in df.select(T.parse_date_multi("d")).collect()]
    assert out == [date(2024, 3, 1), date(2024, 3, 1), None, None]


def test_to_double_handles_comma_and_garbage(spark):
    df = spark.createDataFrame([("12,5",), ("7.25",), ("abc",)], ["c"])
    out = [r[0] for r in df.select(T.to_double("c")).collect()]
    assert out == [12.5, 7.25, None]


def test_normalize_test_result(spark):
    df = spark.createDataFrame([("Passed",), ("ok",), ("NOK",), ("fail",), ("???",)], ["r"])
    out = [r[0] for r in df.select(T.normalize_test_result(F.col("r"))).collect()]
    assert out == ["PASS", "PASS", "FAIL", "FAIL", None]


def test_clean_parts_dedup_and_defaults(spark):
    cols = ["part_number", "part_name", "domain", "supplier", "hw_revision", "sw_version",
            "lifecycle_state", "created_date", "unit_cost_eur"]
    rows = [
        ("ecu-1", "BCM", "body", "", "A", "v1.0.0", "Released", "01/02/2024", "10,5"),
        ("ECU-1", "BCM", "Body", "", "A", "v1.0.0", "Released", "2024-02-01", "10.5"),
    ]
    out = T.clean_parts(spark.createDataFrame(rows, cols)).collect()
    assert len(out) == 1
    r = out[0]
    assert (r.part_number, r.domain, r.supplier, r.unit_cost_eur) == ("ECU-1", "Body", "UNKNOWN", 10.5)
    assert r.created_date == date(2024, 2, 1)


def test_clean_ecr_is_late(spark):
    cols = ["ecr_id", "part_number", "project_code", "priority", "reason", "impacted_networks",
            "effort_days", "opened_date", "closed_date", "status"]
    rows = [
        ("E1", "ECU-1", "P", "Critical", "x", "CAN|Ethernet", "3", "2025-01-01", "2025-01-20", "Closed"),  # 19j > 10
        ("E2", "ECU-1", "P", "Low", "x", "LIN", "3", "2025-01-01", "2025-01-20", "Closed"),             # 19j < 60
        ("E3", "ECU-1", "P", "Low", "x", "LIN", "3", "2025-01-01", None, "Open"),
    ]
    out = {r.ecr_id: r for r in T.clean_ecr(spark.createDataFrame(rows, cols)).collect()}
    assert out["E1"].is_late == 1 and out["E1"].nb_networks == 2 and out["E1"].has_ethernet == 1
    assert out["E2"].is_late == 0
    assert out["E3"].is_late is None


def test_clean_dtc_rejects_negative_mileage(spark):
    cols = ["event_id", "vin", "project_code", "part_number", "dtc_code", "event_ts", "mileage_km", "severity"]
    rows = [
        ("1", "V", "P", "ecu-1", "U0100", "2025-01-01 10:00:00", "1000", "1"),
        ("2", "V", "P", "ECU-1", "U0100", "2025-01-01 10:00:00", "-5", "1"),
        ("1", "V", "P", "ECU-1", "U0100", "2025-01-01 10:00:00", "1000", "1"),  # doublon
    ]
    out = T.clean_dtc(spark.createDataFrame(rows, cols)).collect()
    assert [r.event_id for r in out] == ["1"]

"""Integration checks against the local warehouse (skipped when it has not been built)."""
import os
import shutil
import subprocess

import duckdb
import pandas as pd
import pytest
from pymc_marketing.clv import rfm_summary

from pipeline import config as C

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not C.WAREHOUSE.exists(), reason="warehouse not built"),
]


def test_dbt_clv_input_matches_pymc_marketing():
    """The SQL version of frequency / recency / T / monetary value equals the library's own summary."""
    con = duckdb.connect(str(C.WAREHOUSE), read_only=True)
    days = con.execute("select customer_id, purchase_date, cast(revenue as double) as revenue "
                       "from marts.mart_customer_purchase_days").df()
    sql = con.execute("select customer_id, frequency, recency, t, monetary_value "
                      "from marts.mart_clv_input").df()
    con.close()
    ref = rfm_summary(days, "customer_id", "purchase_date", monetary_value_col="revenue",
                      observation_period_end=days["purchase_date"].max())
    m = sql.merge(ref, on="customer_id", suffixes=("_sql", "_lib"))
    assert len(m) == len(sql) == len(ref)
    assert (m["frequency_sql"] == m["frequency_lib"]).all()
    assert (m["recency_sql"] == m["recency_lib"]).all()
    assert (m["t"] == m["T"]).all()
    pd.testing.assert_series_equal(m["monetary_value_sql"], m["monetary_value_lib"],
                                   check_names=False, atol=1e-6)


def test_bad_batch_stops_the_build(tmp_path):
    """A batch that is loaded twice must fail the source tests, so nothing downstream is rebuilt."""
    landing = tmp_path / "landing"
    shutil.copytree(C.LANDING_DIR, landing)
    last = sorted(landing.iterdir())[-1]
    shutil.copytree(last, landing / "batch=9999")  # same rows again -> duplicate source_row
    db = tmp_path / "copy.duckdb"
    shutil.copy(C.WAREHOUSE, db)
    env = {**os.environ, "DBT_PROFILES_DIR": str(C.DBT_DIR), "DUCKDB_PATH": str(db),
           "LANDING_GLOB": f"{landing.as_posix()}/*/invoice_lines.parquet"}
    r = subprocess.run(["dbt", "build", "--exclude", "tag:needs_scores", "--target-path", str(tmp_path / "t")],
                       cwd=C.DBT_DIR, env=env, capture_output=True, text=True)
    assert r.returncode != 0
    assert "source_unique_landing_invoice_lines_source_row" in r.stdout
    assert "SKIP" in r.stdout

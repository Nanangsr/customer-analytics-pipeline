"""Paths and constants shared by every pipeline step."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW_DIR = DATA / "raw"
LANDING_DIR = DATA / "landing"
STATE_FILE = ROOT / "state" / "replay_state.json"
WAREHOUSE = Path(os.environ.get("DUCKDB_PATH", ROOT / "warehouse" / "retail.duckdb"))
DBT_DIR = ROOT / "dbt"
APP_DATA = ROOT / "app" / "data"
REPORTS = ROOT / "reports"

# Official source: UCI Machine Learning Repository, dataset 502, licence CC BY 4.0.
UCI_ZIP_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
XLSX_NAME = "online_retail_II.xlsx"
# sha256 and size of online_retail_II.xlsx (43.5 MB on the UCI page).
XLSX_SHA256 = "bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980"
XLSX_BYTES = 45_622_278
EXPECTED_ROWS = 1_067_371
RAW_PARQUET = RAW_DIR / "online_retail_II.parquet"

# Replay: the first batch loads the first year of history, later runs add a few days each.
FIRST_DAY = "2009-12-01"
INITIAL_CUTOFF = "2010-12-09"  # last day of the first sheet ("Year 2009-2010")
LAST_DAY = "2011-12-09"
DEFAULT_DAYS_PER_RUN = 7

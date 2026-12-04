"""Friendly entry point for the "Pipeline run" button in GitHub Actions (and for local use).

Modes
-----
tambah-hari      add the next N days of invoices (default 7). If the replay already reached
                 the last day (2011-12-09), a new cycle starts from the first year.
sampai-tanggal   replay up to a given date (YYYY-MM-DD). If that date is not later than what is
                 already loaded, the replay restarts from the first year and runs up to it.
mulai-ulang      start a new cycle: only the first year (up to 2010-12-09) is loaded.
uji-saja         no new data: rebuild every model and run every test on what is loaded.

Examples
--------
    python -m pipeline.manual_run --mode tambah-hari --days 30
    python -m pipeline.manual_run --mode sampai-tanggal --until 2011-06-30
    python -m pipeline.manual_run --mode mulai-ulang
    python -m pipeline.manual_run --mode uji-saja
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import date

from pipeline import config as C
from pipeline import replay, run

MODES = ["tambah-hari", "sampai-tanggal", "mulai-ulang", "uji-saja"]


def restart() -> None:
    state = replay.load_state()
    cycle = state.get("cycle", 1) + 1
    shutil.rmtree(C.LANDING_DIR, ignore_errors=True)
    C.WAREHOUSE.unlink(missing_ok=True)
    replay.save_state({"cycle": cycle, "batches": []})
    print(f"Replay restarted: cycle {cycle}, starting from the first year.")


def fail(msg: str) -> None:
    print(f"::error::{msg}")
    sys.exit(msg)


def write_summary(mode: str) -> None:
    """Short result table on the GitHub Actions run page."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    status_file = C.APP_DATA / "pipeline_status.json"
    if not path or not status_file.exists():
        return
    s = json.loads(status_file.read_text())
    dbt = s.get("dbt", {})
    lines = [
        "## Hasil pipeline run",
        "",
        "| | |",
        "| --- | --- |",
        f"| Mode | `{mode}` |",
        f"| Data sampai tanggal | **{s['replay_cutoff']}** |",
        f"| Siklus replay / jumlah batch | {s.get('replay_cycle', 1)} / {s['batches_loaded']} |",
        f"| Batch terakhir | {s['last_batch']['start']} s.d. {s['last_batch']['end']} ({s['last_batch'].get('rows', 0):,} baris) |",
        f"| Tes data lulus | {dbt.get('test_pass', 0)} (gagal: {dbt.get('test_fail', 0) + dbt.get('test_error', 0)}) |",
        f"| Unit test lulus | {dbt.get('unit_test_pass', 0)} |",
        f"| Baris penjualan / pesanan / pelanggan | {s['fct_order_lines']:,} / {s['orders']:,} / {s['customers']:,} |",
        f"| Pelanggan yang pindah negara (SCD2) | {s['customers_with_country_change']} |",
    ]
    with open(path, "a") as f:
        f.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=MODES, default="tambah-hari")
    p.add_argument("--days", default="7", help="for tambah-hari: 1 to 400")
    p.add_argument("--until", default="", help="for sampai-tanggal: YYYY-MM-DD")
    a = p.parse_args(argv)

    current = replay.cutoff(replay.load_state())
    print(f"Mode: {a.mode}. Data loaded so far up to: {current or 'nothing yet'}.")

    if a.mode == "tambah-hari":
        try:
            days = int(str(a.days).strip())
        except ValueError:
            fail(f"'days' must be a whole number, got '{a.days}'.")
        if not 1 <= days <= 400:
            fail("'days' must be between 1 and 400.")
        run.main(["--days", str(days), "--restart-when-done"])

    elif a.mode == "sampai-tanggal":
        try:
            until = date.fromisoformat(a.until.strip()).isoformat()
        except ValueError:
            fail(f"'until' must be a date like 2011-06-30, got '{a.until}'.")
        if not C.FIRST_DAY < until <= C.LAST_DAY:
            fail(f"'until' must be between {C.FIRST_DAY} and {C.LAST_DAY}.")
        if current and until <= current:
            restart()
        if until <= C.INITIAL_CUTOFF:
            print(f"Note: the first batch always holds the first year (up to {C.INITIAL_CUTOFF}).")
        run.main(["--until", until])

    elif a.mode == "mulai-ulang":
        restart()
        run.main(["--days", "7"])

    else:  # uji-saja
        if not current:
            fail("Nothing is loaded yet. Run 'tambah-hari' or 'mulai-ulang' first.")
        run.main(["--no-advance"])

    write_summary(a.mode)


if __name__ == "__main__":
    main()

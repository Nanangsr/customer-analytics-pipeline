"""Run the whole pipeline in order. Used by GitHub Actions and locally.

    python -m pipeline.run                      # add the next batch (7 days) and rebuild
    python -m pipeline.run --days 1             # add one day
    python -m pipeline.run --until 2011-12-09   # backfill everything locally
    python -m pipeline.run --no-advance         # rebuild without new data

Any failing step (checksum, dbt test, freshness error) stops the run with a non-zero exit code,
so nothing downstream (scores, dashboard data) is refreshed from bad data.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

from pipeline import config as C


def dbt(*args: str) -> dict:
    env = {
        **os.environ,
        "DBT_PROFILES_DIR": str(C.DBT_DIR),
        "DUCKDB_PATH": str(C.WAREHOUSE),
        "LANDING_GLOB": (C.LANDING_DIR / "*" / "invoice_lines.parquet").as_posix(),
    }
    print(f"\n$ dbt {' '.join(args)}", flush=True)
    t = time.time()
    r = subprocess.run(["dbt", *args], cwd=C.DBT_DIR, env=env)
    if r.returncode != 0:
        sys.exit(f"dbt {args[0]} failed (exit {r.returncode})")
    summary: dict = {"seconds": round(time.time() - t, 1)}
    path = C.DBT_DIR / "target" / "run_results.json"
    if path.exists() and args[0] == "build":
        for res in json.loads(path.read_text())["results"]:
            kind = res["unique_id"].split(".")[0]
            key = f"{kind}_{res['status']}"
            summary[key] = summary.get(key, 0) + 1
    return summary


def merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = round(out.get(k, 0) + v, 1)
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=C.DEFAULT_DAYS_PER_RUN)
    p.add_argument("--until")
    p.add_argument("--no-advance", action="store_true")
    p.add_argument("--skip-validation", action="store_true", help="skip the slower holdout check")
    p.add_argument("--restart-when-done", action="store_true",
                   help="when the replay has reached the last day, start a new cycle from the first year")
    a = p.parse_args(argv)

    from pipeline import download, export, replay, score_customers, survival, validate_clv

    C.WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    (C.REPORTS / "figures").mkdir(parents=True, exist_ok=True)
    download.main()
    rargs = ["--days", str(a.days)]
    if a.no_advance:
        rargs.append("--no-advance")
    current = replay.load_state()
    if a.restart_when_done and replay.cutoff(current) == C.LAST_DAY:
        cycle = current.get("cycle", 1) + 1
        print(f"Replay complete; starting cycle {cycle} from scratch.")
        shutil.rmtree(C.LANDING_DIR, ignore_errors=True)
        C.WAREHOUSE.unlink(missing_ok=True)
        replay.save_state({"cycle": cycle, "batches": []})
    if a.until:
        # Local backfill: load one batch at a time and build after each, exactly as
        # separate pipeline runs would, so incremental models and the SCD2 snapshot see every step.
        dbt("seed")
        while (replay.cutoff(replay.load_state()) or "") < a.until:
            n = len(replay.load_state()["batches"])
            if len(replay.main(rargs)["batches"]) == n:
                break
            dbt("build", "--exclude", "tag:needs_scores", "--quiet")
        rargs = ["--no-advance"]
    before = len(replay.load_state()["batches"])
    state = replay.main(rargs)
    if not a.no_advance and not a.until and len(state["batches"]) == before:
        print("No new batch: the replay is complete. Nothing to rebuild.")
        return

    dbt("seed")
    if not a.no_advance and not a.until:
        dbt("source", "freshness")  # fails if the newest batch is older than 8 days
    summary = dbt("build", "--exclude", "tag:needs_scores")
    score_customers.main()
    summary = merge(summary, dbt("build", "--select", "tag:needs_scores"))
    survival.main()
    if not a.skip_validation:
        validate_clv.main()
    export.main(summary)


if __name__ == "__main__":
    main()

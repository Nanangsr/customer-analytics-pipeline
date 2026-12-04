"""Step 2: replay historical invoices as if they arrived in batches over time.

state/replay_state.json records every batch (date range and load time). The landing zone is
rebuilt from that state on every run, so it is deterministic and idempotent; only the newest
batch is new. dbt's incremental models then process just the new batch.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta, timezone

import duckdb

from pipeline import config as C


def load_state() -> dict:
    if C.STATE_FILE.exists():
        return json.loads(C.STATE_FILE.read_text())
    return {"cycle": 1, "batches": []}


def save_state(state: dict) -> None:
    C.STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    C.STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")


def cutoff(state: dict) -> str | None:
    return state["batches"][-1]["end"] if state["batches"] else None


def plan_next_batch(state: dict, days: int, now: datetime) -> dict | None:
    last = cutoff(state)
    if last is None:
        start, end = C.FIRST_DAY, C.INITIAL_CUTOFF
    else:
        if last >= C.LAST_DAY:
            return None
        start_d = date.fromisoformat(last) + timedelta(days=1)
        end_d = min(start_d + timedelta(days=days - 1), date.fromisoformat(C.LAST_DAY))
        start, end = start_d.isoformat(), end_d.isoformat()
    return {"batch_id": len(state["batches"]) + 1, "start": start, "end": end,
            "loaded_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}


def write_landing(state: dict) -> int:
    """(Re)write one parquet file per batch from the verified raw file."""
    C.LANDING_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    total = 0
    for b in state["batches"]:
        out = C.LANDING_DIR / f"batch={b['batch_id']:04d}" / "invoice_lines.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        con.execute(
            f"""
            copy (
                select *, {b['batch_id']}::integer as _batch_id, '{b['loaded_at']}'::timestamptz as _loaded_at
                from read_parquet('{C.RAW_PARQUET.as_posix()}')
                where cast(InvoiceDate as date) between '{b['start']}' and '{b['end']}'
            ) to '{out.as_posix()}' (format parquet)
            """
        ).fetchall()
        n = con.execute(f"select count(*) from read_parquet('{out.as_posix()}')").fetchall()[0][0]
        b["rows"] = n
        total += n
    return total


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--days", type=int, default=C.DEFAULT_DAYS_PER_RUN, help="days to add in this run")
    p.add_argument("--until", help="keep adding batches until this date (local backfill)")
    p.add_argument("--no-advance", action="store_true", help="only rebuild landing from state")
    a = p.parse_args(argv)

    state = load_state()
    now = datetime.now(timezone.utc)
    if not a.no_advance:
        while True:
            nxt = plan_next_batch(state, a.days, now)
            if nxt is None:
                print("Replay finished: all invoices up to", C.LAST_DAY, "are loaded.")
                break
            state["batches"].append(nxt)
            print(f"New batch {nxt['batch_id']}: {nxt['start']} .. {nxt['end']}")
            if not a.until or nxt["end"] >= a.until:
                break
    total = write_landing(state)
    save_state(state)
    print(f"Landing zone: {len(state['batches'])} batches, {total:,} rows, cutoff {cutoff(state)}")
    return state


if __name__ == "__main__":
    main()

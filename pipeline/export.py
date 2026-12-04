"""Step 7: export small mart extracts and a pipeline status file for the dashboard.

The Streamlit app reads only app/data/, so it runs on Streamlit Community Cloud without a database.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import duckdb

from pipeline import config as C

EXTRACTS = {
    "daily_sales": "select * from marts.mart_daily_sales order by sales_date",
    "cohort_retention": "select * from marts.mart_cohort_retention order by cohort_month, months_since_first",
    "retention_priority": """
        select customer_id, country, rfm_segment, n_orders, cast(lifetime_revenue as double) as lifetime_revenue,
               p_alive, p_buy, expected_purchases, expected_avg_value, predicted_clv, action
        from marts.mart_retention_priority order by predicted_clv desc""",
    "rfm_segments": """
        select rfm_segment, count(*) as customers, cast(sum(monetary_total) as double) as revenue,
               avg(recency_days) as avg_recency_days, avg(frequency_orders) as avg_orders
        from marts.mart_rfm group by rfm_segment order by revenue desc""",
}


def main(dbt_summary: dict | None = None) -> dict:
    C.APP_DATA.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(C.WAREHOUSE), read_only=True)
    for name, sql in EXTRACTS.items():
        out = (C.APP_DATA / f"{name}.parquet").as_posix()
        con.execute(f"copy ({sql}) to '{out}' (format parquet)").fetchall()
    counts = con.execute("""
        select (select count(*) from marts.fct_order_lines),
               (select count(*) from marts.fct_orders),
               (select count(*) from marts.dim_customers),
               (select max(invoice_date) from marts.fct_order_lines),
               (select count(*) from marts.dim_customers where n_country_versions > 1)
    """).fetchall()[0]
    con.close()
    state = json.loads(C.STATE_FILE.read_text())
    status = {
        "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "replay_cycle": state.get("cycle", 1),
        "replay_cutoff": state["batches"][-1]["end"],
        "batches_loaded": len(state["batches"]),
        "last_batch": state["batches"][-1],
        "fct_order_lines": counts[0],
        "orders": counts[1],
        "customers": counts[2],
        "latest_invoice_date": str(counts[3]),
        "customers_with_country_change": counts[4],
        "dbt": dbt_summary or {},
    }
    for name in ["survival.json", "clv_validation.json", "model_params.json"]:
        src = C.REPORTS / name
        if src.exists():
            (C.APP_DATA / name).write_text(src.read_text())
    (C.APP_DATA / "pipeline_status.json").write_text(json.dumps(status, indent=2) + "\n")
    print(json.dumps(status, indent=2))
    return status


if __name__ == "__main__":
    main()

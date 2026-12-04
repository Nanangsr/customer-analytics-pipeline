"""Step 4: fit Pareto/NBD + Gamma-Gamma on mart_clv_input and write analytics.customer_scores."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import duckdb

from pipeline import config as C
from pipeline.clv_models import fit_spend, fit_transactions, predict, quiet

HORIZON_DAYS = 180


def main() -> dict:
    quiet()
    con = duckdb.connect(str(C.WAREHOUSE))
    summary = con.execute(
        "select customer_id, frequency, recency, t as \"T\", monetary_value, as_of_date "
        "from marts.mart_clv_input order by customer_id"
    ).df()
    as_of = summary["as_of_date"].max().date()
    tx = fit_transactions(summary)
    spend = fit_spend(summary)
    scores = predict(tx, spend, summary, HORIZON_DAYS)
    scores.insert(1, "as_of_date", as_of)
    scores["model"] = "pareto_nbd+gamma_gamma"
    scores["scored_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    con.execute("create schema if not exists analytics")
    con.register("scores_df", scores)
    con.execute("create or replace table analytics.customer_scores as select * from scores_df")
    params = {
        "as_of_date": str(as_of),
        "customers": int(len(scores)),
        "transaction_params": {k: round(float(v), 6) for k, v in tx.fit_summary().items()},
        "spend_params": {k: round(float(v), 6) for k, v in spend.fit_summary().items()},
        "horizon_days": HORIZON_DAYS,
    }
    con.close()
    C.REPORTS.mkdir(parents=True, exist_ok=True)
    (C.REPORTS / "model_params.json").write_text(json.dumps(params, indent=2) + "\n")
    print(f"Scored {len(scores):,} customers as of {as_of}")
    return params


if __name__ == "__main__":
    main()

"""Step 5: time-to-churn analysis on mart_survival_input.

Churn = no purchase for `churn_inactivity_days` (dbt var, 150). Groups use only facts known at
the first order (value tier, UK vs abroad), so the comparison does not peek at later behaviour.
"""
from __future__ import annotations

import json

import duckdb
import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import multivariate_logrank_test, proportional_hazard_test

from pipeline import charts
from pipeline import config as C

TIMELINE = np.arange(0, 721, 15)


def km_table(df: pd.DataFrame, group_col: str) -> tuple[pd.DataFrame, dict]:
    rows, medians = [], {}
    for g, part in df.groupby(group_col, observed=True):
        km = KaplanMeierFitter().fit(part["duration_days"], part["churned"], label=str(g))
        sf = km.survival_function_at_times(TIMELINE)
        ci = km.confidence_interval_survival_function_
        lo = np.interp(TIMELINE, ci.index, ci.iloc[:, 0])
        hi = np.interp(TIMELINE, ci.index, ci.iloc[:, 1])
        rows += [{"group_by": group_col, "group": str(g), "day": int(t), "survival": float(s),
                  "ci_low": float(a), "ci_high": float(b), "n": int(len(part))}
                 for t, s, a, b in zip(TIMELINE, sf.values, lo, hi)]
        med = km.median_survival_time_
        medians[str(g)] = None if np.isinf(med) else float(med)
    return pd.DataFrame(rows), medians


def main() -> dict:
    con = duckdb.connect(str(C.WAREHOUSE), read_only=True)
    df = con.execute("select * from marts.mart_survival_input order by customer_id").df()
    con.close()
    df["churned"] = df["churned"].astype(int)
    df["first_order_value_tier"] = pd.qcut(
        df["first_order_revenue"], 4, labels=["Q1 lowest", "Q2", "Q3", "Q4 highest"])
    df["market"] = np.where(df["is_uk"], "United Kingdom", "Outside UK")

    tables, report = [], {
        "customers": int(len(df)), "churned": int(df["churned"].sum()),
        "censored": int((1 - df["churned"]).sum()), "as_of_date": str(df["as_of_date"].max().date()),
    }
    overall = KaplanMeierFitter().fit(df["duration_days"], df["churned"])
    report["overall_median_days"] = float(overall.median_survival_time_)
    report["overall_survival_at_365"] = float(overall.survival_function_at_times(365).iloc[0])
    for col in ["first_order_value_tier", "market"]:
        t, med = km_table(df, col)
        tables.append(t)
        lr = multivariate_logrank_test(df["duration_days"], df[col], df["churned"])
        report[f"logrank_{col}"] = {"chi2": float(lr.test_statistic), "p_value": float(lr.p_value),
                                    "median_days": med}

    # Cox PH on acquisition-time covariates.
    x = pd.DataFrame({
        "duration_days": df["duration_days"], "churned": df["churned"],
        "log_first_order_value": np.log(df["first_order_revenue"]),
        "log_first_order_products": np.log(df["first_order_products"]),
        "outside_uk": (~df["is_uk"]).astype(int),
        "acquired_in_q4": (df["acquisition_quarter"] == 4).astype(int),
    })
    x = x[x["duration_days"] > 0]
    # A first pass showed acquired_in_q4 breaks proportional hazards (Schoenfeld p < 0.001),
    # so the model is stratified by it: each stratum gets its own baseline hazard.
    unstratified = CoxPHFitter().fit(x, "duration_days", "churned")
    ph_first = proportional_hazard_test(unstratified, x, time_transform="km")
    report["cox_unstratified_schoenfeld_p_values"] = {
        k[0] if isinstance(k, tuple) else k: float(v) for k, v in ph_first.summary["p"].items()}
    cph = CoxPHFitter().fit(x, "duration_days", "churned", strata=["acquired_in_q4"])
    s = cph.summary
    report["cox"] = {
        "n": int(len(x)), "strata": ["acquired_in_q4"], "concordance": float(cph.concordance_index_),
        "coefficients": {
            k: {"hazard_ratio": float(s.loc[k, "exp(coef)"]), "ci_low": float(s.loc[k, "exp(coef) lower 95%"]),
                "ci_high": float(s.loc[k, "exp(coef) upper 95%"]), "p_value": float(s.loc[k, "p"])}
            for k in s.index
        },
    }
    ph = proportional_hazard_test(cph, x, time_transform="km")
    report["cox"]["schoenfeld_p_values"] = {k[0] if isinstance(k, tuple) else k: float(v)
                                            for k, v in ph.summary["p"].items()}

    km = pd.concat(tables, ignore_index=True)
    C.APP_DATA.mkdir(parents=True, exist_ok=True)
    km.to_parquet(C.APP_DATA / "km_curves.parquet", index=False)

    charts.setup()
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    part = km[km["group_by"] == "first_order_value_tier"]
    for i, (g, d) in enumerate(part.groupby("group", sort=True)):
        ax.step(d["day"], d["survival"], where="post", color=charts.SERIES[i], label=g)
        ax.fill_between(d["day"], d["ci_low"], d["ci_high"], step="post", color=charts.SERIES[i], alpha=0.12, lw=0)
    p = report["logrank_first_order_value_tier"]["p_value"]
    ax.set_title("Customers not yet churned, by first-order value")
    ax.set_xlabel("Days since first purchase")
    ax.set_ylabel("Share still active (Kaplan-Meier)")
    ax.set_ylim(0, 1.02)
    ax.legend(title=f"First-order value quartile (log-rank p {'< 0.001' if p < 0.001 else f'= {p:.3f}'})",
              loc="lower left", fontsize=9, title_fontsize=9)
    fig.savefig(C.REPORTS / "figures" / "km_by_first_order_value.png")
    plt.close(fig)

    (C.REPORTS / "survival.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2)[:2500])
    return report


if __name__ == "__main__":
    main()

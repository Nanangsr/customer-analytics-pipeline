"""Step 6: honest holdout check of the customer-value models.

Calibration period: everything up to (cutoff - 183 days). Holdout: the last 183 days.
Every model is compared with simple baselines, so the report says whether the
probabilistic models are worth it, not just how they score.
"""
from __future__ import annotations

import json

import duckdb
import numpy as np
import pandas as pd
from pymc_marketing import clv
from scipy.stats import spearmanr
from sklearn.metrics import brier_score_loss, roc_auc_score

from pipeline import charts
from pipeline import config as C
from pipeline.clv_models import fit_spend, fit_transactions, flat, predict, quiet

HOLDOUT_DAYS = 183


def main() -> dict | None:
    quiet()
    con = duckdb.connect(str(C.WAREHOUSE), read_only=True)
    tx = con.execute(
        "select customer_id, purchase_date, cast(revenue as double) as revenue "
        "from marts.mart_customer_purchase_days"
    ).df()
    con.close()
    cutoff = pd.Timestamp(tx["purchase_date"].max())
    cal_end = cutoff - pd.Timedelta(days=HOLDOUT_DAYS)
    if (cal_end - pd.Timestamp(tx["purchase_date"].min())).days < 180:
        print("Not enough history yet for a holdout check; skipped.")
        return None

    split = clv.rfm_train_test_split(
        tx, "customer_id", "purchase_date", train_period_end=cal_end, test_period_end=cutoff,
        monetary_value_col="revenue",
    )
    h = (cutoff - cal_end).days
    actual_n = split["test_frequency"].to_numpy()
    bought = (actual_n > 0).astype(int)
    actual_rev = (split["test_frequency"] * split["test_monetary_value"]).to_numpy()
    days_since_last = (split["T"] - split["recency"]).to_numpy()

    rows = []
    # Baseline: each customer keeps buying at their own historical repeat rate.
    rate = (split["frequency"] / split["T"].clip(lower=1)).to_numpy()
    rows.append({"model": "Baseline: own past rate", "pred_n": rate * h, "p_buy": None})

    preds = {}
    for kind, label in [("bg_nbd", "BG/NBD"), ("mbg_nbd", "MBG/NBD"), ("pareto_nbd", "Pareto/NBD")]:
        m = fit_transactions(split, kind)
        p_buy = None
        if hasattr(m, "expected_purchase_probability"):
            p_buy = 1 - flat(m.expected_purchase_probability(split, n_purchases=0, future_t=h))
        rows.append({"model": label, "pred_n": flat(m.expected_purchases(split, future_t=h)),
                     "p_alive": flat(m.expected_probability_alive(split)), "p_buy": p_buy})
        preds[kind] = m

    table = []
    for r in rows:
        e = r["pred_n"] - actual_n
        rec = {"model": r["model"], "mae_purchases": float(np.mean(np.abs(e))),
               "rmse_purchases": float(np.sqrt(np.mean(e ** 2))),
               "predicted_total": float(r["pred_n"].sum()), "actual_total": int(actual_n.sum())}
        score = r["p_buy"] if r.get("p_buy") is not None else r.get("p_alive")
        if score is not None:
            rec["auc_bought_again"] = float(roc_auc_score(bought, score))
            rec["auc_score_used"] = "P(buy in holdout)" if r.get("p_buy") is not None else "P(alive)"
        if r.get("p_buy") is not None:
            rec["brier"] = float(brier_score_loss(bought, r["p_buy"]))
        table.append(rec)

    # Value: Pareto/NBD + Gamma-Gamma (undiscounted) vs own past revenue rate.
    spend = fit_spend(split)
    best = predict(preds["pareto_nbd"], spend, split, h, monthly_discount=0.0)
    past_rev = (split["frequency"] * split["monetary_value"]).to_numpy()
    base_rev = past_rev / split["T"].clip(lower=1).to_numpy() * h
    top = np.argsort(-best["predicted_clv"].to_numpy())[: len(split) // 10]
    top_base = np.argsort(-base_rev)[: len(split) // 10]
    value = {
        "mae_revenue_model": float(np.mean(np.abs(best["predicted_clv"] - actual_rev))),
        "mae_revenue_baseline": float(np.mean(np.abs(base_rev - actual_rev))),
        "spearman_model": float(spearmanr(best["predicted_clv"], actual_rev).statistic),
        "spearman_baseline": float(spearmanr(base_rev, actual_rev).statistic),
        "top10pct_revenue_share_model": float(actual_rev[top].sum() / actual_rev.sum()),
        "top10pct_revenue_share_baseline": float(actual_rev[top_base].sum() / actual_rev.sum()),
        "predicted_total_revenue": float(best["predicted_clv"].sum()),
        "actual_total_revenue": float(actual_rev.sum()),
    }
    repeat = split[split["frequency"] > 0]
    report = {
        "calibration_end": str(cal_end.date()), "holdout_end": str(cutoff.date()), "holdout_days": h,
        "customers": int(len(split)), "share_bought_in_holdout": float(bought.mean()),
        "baseline_auc_recency": float(roc_auc_score(bought, -days_since_last)),
        "baseline_auc_frequency": float(roc_auc_score(bought, split["frequency"])),
        "brier_constant_rate": float(brier_score_loss(bought, np.full(len(bought), bought.mean()))),
        "purchase_models": table,
        "value": value,
        "gamma_gamma_check_corr_frequency_monetary": float(
            np.corrcoef(repeat["frequency"], repeat["monetary_value"])[0, 1]),
    }

    # Calibration figure for Pareto/NBD P(buy).
    charts.setup()
    import matplotlib.pyplot as plt

    df = pd.DataFrame({"p": best["p_buy"].to_numpy(), "a": bought})
    df["bin"] = pd.qcut(df["p"], 10, duplicates="drop")
    cal = df.groupby("bin", observed=True).agg(p=("p", "mean"), a=("a", "mean")).reset_index()
    report["calibration_deciles"] = cal[["p", "a"]].round(4).to_dict("records")
    fig, ax = plt.subplots(figsize=(5.2, 4.4))
    ax.plot([0, 1], [0, 1], color=charts.BASELINE, lw=1, ls="--", label="Perfect calibration")
    ax.plot(cal["p"], cal["a"], color=charts.SERIES[0], marker="o", ms=6, label="Pareto/NBD, 10 deciles")
    ax.set_xlabel("Predicted probability of buying in holdout")
    ax.set_ylabel("Share that actually bought")
    ax.set_title(f"Holdout calibration ({report['calibration_end']} to {report['holdout_end']})")
    ax.set_xlim(0, 1), ax.set_ylim(0, 1)
    ax.legend(loc="upper left")
    fig.savefig(C.REPORTS / "figures" / "clv_calibration.png")
    plt.close(fig)

    labels = [t["model"] for t in table if "auc_bought_again" in t]
    aucs = [t["auc_bought_again"] for t in table if "auc_bought_again" in t]
    labels.append("Baseline: days since last purchase")
    aucs.append(report["baseline_auc_recency"])
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    colors = [charts.SERIES[0] if lab == "Pareto/NBD" else charts.BASELINE for lab in labels]
    ax.barh(labels, aucs, color=colors, height=0.55)
    ax.axvline(0.5, color=charts.MUTED, lw=1)
    for y, v in enumerate(aucs):
        ax.text(v + 0.01, y, f"{v:.3f}", va="center", color=charts.TEXT)
    ax.set_xlim(0.3, 0.9)
    ax.set_xlabel("ROC AUC: who buys again in the holdout (0.5 = random)")
    ax.set_title("Ranking customers by chance of buying again")
    ax.grid(axis="y", visible=False)
    fig.savefig(C.REPORTS / "figures" / "clv_model_auc.png")
    plt.close(fig)

    (C.REPORTS / "clv_validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ["calibration_end", "share_bought_in_holdout", "baseline_auc_recency"]}))
    for t in table:
        print(t)
    print(value)
    return report


if __name__ == "__main__":
    main()

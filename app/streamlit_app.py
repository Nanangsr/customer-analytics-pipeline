"""Customer Retention Radar (Streamlit).

Reads only the small files in app/data/, which the daily GitHub Actions run refreshes and
commits. No database or secrets are needed, so it runs free on Streamlit Community Cloud.
"""
from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parent / "data"
BLUE, ORANGE, AQUA, YELLOW, GREY = "#257de0", "#f47230", "#00b894", "#f2a600", "#9a9a9a"
ACTIONS = ["Keep and reward", "Win back now", "Grow", "Low priority"]
ACTION_COLORS = [BLUE, ORANGE, AQUA, GREY]
ACTION_HELP = {
    "Keep and reward": "High predicted value, likely to buy again: loyalty perks, early access.",
    "Win back now": "High predicted value but under 50% chance of buying in 6 months: personal outreach first.",
    "Grow": "Likely to buy, lower value: cross-sell and bundles.",
    "Low priority": "Low value and unlikely to buy: cheap automated campaigns only.",
}

st.set_page_config(page_title="Customer Retention Radar", page_icon="🧭", layout="wide")


@st.cache_data
def load():
    read = lambda n: pd.read_parquet(DATA / f"{n}.parquet")  # noqa: E731
    js = lambda n: json.loads((DATA / f"{n}.json").read_text()) if (DATA / f"{n}.json").exists() else {}  # noqa: E731
    return (read("daily_sales"), read("cohort_retention"), read("retention_priority"), read("rfm_segments"),
            read("km_curves"), js("pipeline_status"), js("survival"), js("clv_validation"))


daily, cohorts, prio, rfm, km, status, surv, valid = load()

HERO = (
    "<style>.hero{border-left:4px solid #257de0;padding:4px 0 4px 16px;margin:0 0 8px}"
    ".hero .k{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:#666}"
    ".hero .t{font-size:30px;font-weight:700;line-height:1.2}.hero .s{color:#555;max-width:760px}</style>"
    '<div class="hero"><div class="k">Customer analytics pipeline · dbt + DuckDB + GitHub Actions</div>'
    '<div class="t">Which customers should the retention budget go to?</div>'
    '<div class="s">Online Retail II transactions are replayed in daily batches, modelled in SQL with dbt, '
    "tested on every run, then scored with Pareto/NBD + Gamma-Gamma (value) and survival analysis (churn).</div></div>"
)
st.markdown(HERO, unsafe_allow_html=True)

dbt = status.get("dbt", {})
tests = dbt.get("test_pass", 0) + dbt.get("unit_test_pass", 0)
c = st.columns(5)
c[0].metric("Data replayed up to", status.get("replay_cutoff", "-"))
c[1].metric("Batches loaded", status.get("batches_loaded", "-"), help=f"Replay cycle {status.get('replay_cycle', 1)}")
c[2].metric("dbt tests passed", tests, help="Data tests + unit tests in the last pipeline run")
c[3].metric("Customers", f"{status.get('customers', 0):,}")
run_at = pd.to_datetime(status.get("exported_at"), utc=True) if status.get("exported_at") else None
c[4].metric("Last pipeline run", run_at.tz_convert("Asia/Jakarta").strftime("%d %b %H:%M WIB") if run_at is not None else "-")

tab_prio, tab_surv, tab_coh, tab_sales, tab_check = st.tabs(
    ["Retention priority", "Churn survival", "Cohorts", "Sales", "Model check"])

with tab_prio:
    st.subheader("Value × risk matrix")
    st.caption("Each dot is a customer. Value = predicted 6-month customer value (£, Gamma-Gamma × Pareto/NBD). "
               "Risk = chance of at least one purchase in the next 180 days. Lines mark the median value and 50%.")
    summary = (prio.groupby("action").agg(customers=("customer_id", "size"), predicted_value=("predicted_clv", "sum"),
                                          avg_p_buy=("p_buy", "mean")).reindex(ACTIONS).reset_index())
    left, right = st.columns([3, 2])
    med = float(prio["predicted_clv"].median())
    pts = prio.assign(value=prio["predicted_clv"].clip(lower=1))
    scatter = alt.Chart(pts).mark_circle(size=22, opacity=0.55).encode(
        x=alt.X("p_buy:Q", title="P(buys in next 180 days)", scale=alt.Scale(domain=[0, 1])),
        y=alt.Y("value:Q", title="Predicted 6-month value (£, log)", scale=alt.Scale(type="log")),
        color=alt.Color("action:N", scale=alt.Scale(domain=ACTIONS, range=ACTION_COLORS), legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("customer_id:Q", title="Customer"), "country:N", "rfm_segment:N",
                 alt.Tooltip("p_buy:Q", format=".0%", title="P(buy 180d)"),
                 alt.Tooltip("predicted_clv:Q", format=",.0f", title="Predicted value £"),
                 alt.Tooltip("lifetime_revenue:Q", format=",.0f", title="Revenue so far £"), "action:N"],
    )
    rules = (alt.Chart(pd.DataFrame({"x": [0.5]})).mark_rule(color=GREY, strokeDash=[4, 4]).encode(x="x:Q")
             + alt.Chart(pd.DataFrame({"y": [med]})).mark_rule(color=GREY, strokeDash=[4, 4]).encode(y="y:Q"))
    left.altair_chart((scatter + rules).properties(height=430), width="stretch")
    show = summary.assign(predicted_value=summary["predicted_value"].map("£{:,.0f}".format),
                          avg_p_buy=summary["avg_p_buy"].map("{:.0%}".format),
                          what_to_do=summary["action"].map(ACTION_HELP))
    right.dataframe(show, hide_index=True, width="stretch",
                    column_config={"action": "Action", "customers": "Customers", "predicted_value": "Predicted 6-month value",
                                   "avg_p_buy": "Avg P(buy)", "what_to_do": st.column_config.TextColumn("What to do", width="large")})
    pick = st.selectbox("Customer list for", ACTIONS, index=1)
    lst = prio[prio["action"] == pick].sort_values("predicted_clv", ascending=False).head(200)
    st.dataframe(lst[["customer_id", "country", "rfm_segment", "n_orders", "lifetime_revenue", "p_buy", "predicted_clv"]],
                 hide_index=True, width="stretch",
                 column_config={"p_buy": st.column_config.ProgressColumn("P(buy 180d)", min_value=0, max_value=1, format="%.2f"),
                                "lifetime_revenue": st.column_config.NumberColumn("Revenue so far £", format="%.0f"),
                                "predicted_clv": st.column_config.NumberColumn("Predicted value £", format="%.0f")})

with tab_surv:
    st.subheader("How long do customers keep buying?")
    st.caption(f"Churn = no purchase for 150 days, so nobody can churn before day 150; the drop at day 150 is the "
               f"one-time buyers. Kaplan-Meier curves with 95% bands. Groups use only the first order, so they are "
               f"known on day one. Data up to {surv.get('as_of_date', '-')}.")
    group = st.radio("Group customers by", ["first_order_value_tier", "market"], horizontal=True,
                     format_func={"first_order_value_tier": "First-order value quartile", "market": "UK vs outside UK"}.get)
    d = km[km["group_by"] == group]
    groups = sorted(d["group"].unique())
    pal = [BLUE, ORANGE, AQUA, YELLOW][: len(groups)]
    base = alt.Chart(d).encode(x=alt.X("day:Q", title="Days since first purchase"),
                               color=alt.Color("group:N", scale=alt.Scale(domain=groups, range=pal), legend=alt.Legend(title=None, orient="top")))
    band = base.mark_area(opacity=0.12, interpolate="step-after").encode(y=alt.Y("ci_low:Q", title="Share still active", scale=alt.Scale(domain=[0, 1])), y2="ci_high:Q")
    line = base.mark_line(interpolate="step-after", strokeWidth=2).encode(
        y="survival:Q", tooltip=["group:N", "day:Q", alt.Tooltip("survival:Q", format=".1%"), "n:Q"])
    st.altair_chart((band + line).properties(height=380), width="stretch")
    lr = surv.get(f"logrank_{group}", {})
    a, b = st.columns(2)
    a.markdown(f"**Log-rank test:** χ² = {lr.get('chi2', 0):.1f}, p = {lr.get('p_value', 1):.2g}")
    meds = {k: (f"{v:.0f} days" if v else "not reached") for k, v in lr.get("median_days", {}).items()}
    a.markdown("**Median time to churn:** " + ", ".join(f"{k}: {v}" for k, v in meds.items()))
    cox = surv.get("cox", {})
    rows = [{"covariate": k, "hazard ratio": v["hazard_ratio"], "95% CI": f"{v['ci_low']:.2f}–{v['ci_high']:.2f}", "p": v["p_value"]}
            for k, v in cox.get("coefficients", {}).items()]
    b.markdown(f"**Cox model** (stratified by Q4 acquisition, concordance {cox.get('concordance', 0):.2f})")
    b.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                column_config={"hazard ratio": st.column_config.NumberColumn(format="%.2f"), "p": st.column_config.NumberColumn(format="%.2g")})
    b.caption("Hazard ratio < 1 means slower churn. Per log-unit of first-order value.")

with tab_coh:
    st.subheader("Monthly cohort retention")
    st.caption("Share of each acquisition month that bought again N months later. The Dec 2009 cohort includes "
               "customers who existed before the data starts, so it looks stronger than a true new-customer cohort.")
    h = cohorts.assign(cohort=pd.to_datetime(cohorts["cohort_month"]).dt.strftime("%Y-%m"))
    h = h[h["months_since_first"] > 0]
    heat = alt.Chart(h).mark_rect(stroke="white", strokeWidth=1).encode(
        x=alt.X("months_since_first:O", title="Months since first purchase"),
        y=alt.Y("cohort:O", title="Cohort"),
        color=alt.Color("retention_rate:Q", title="Retention", scale=alt.Scale(scheme="blues", domain=[0, 0.6], clamp=True)),
        tooltip=["cohort:O", "months_since_first:O", alt.Tooltip("retention_rate:Q", format=".1%"), "active_customers:Q", "cohort_size:Q"])
    st.altair_chart(heat.properties(height=560), width="stretch")

with tab_sales:
    st.subheader("Weekly revenue")
    w = daily.assign(week=pd.to_datetime(daily["sales_date"]).dt.to_period("W").dt.start_time).groupby("week", as_index=False).agg(
        revenue=("revenue", "sum"), orders=("orders", "sum"), new_customers=("new_customers", "sum"))
    w["revenue"] = w["revenue"].astype(float)
    st.altair_chart(alt.Chart(w).mark_line(color=BLUE, strokeWidth=2).encode(
        x=alt.X("week:T", title=None), y=alt.Y("revenue:Q", title="Revenue (£)"),
        tooltip=[alt.Tooltip("week:T", title="Week of"), alt.Tooltip("revenue:Q", format=",.0f"), "orders:Q", "new_customers:Q"]
    ).properties(height=320), width="stretch")
    st.subheader("RFM segments")
    st.dataframe(rfm, hide_index=True, width="stretch",
                 column_config={"revenue": st.column_config.NumberColumn("Revenue £", format="%.0f"),
                                "avg_recency_days": st.column_config.NumberColumn("Avg days since last order", format="%.0f"),
                                "avg_orders": st.column_config.NumberColumn("Avg orders", format="%.1f")})

with tab_check:
    st.subheader("Does the model beat simple rules?")
    if not valid:
        st.info("The holdout check runs once at least a year of data has been replayed.")
    else:
        st.caption(f"Calibrated up to {valid['calibration_end']}, checked on the next {valid['holdout_days']} days "
                   f"({valid['customers']:,} customers, {valid['share_bought_in_holdout']:.0%} of them bought again).")
        t = pd.DataFrame(valid["purchase_models"])
        st.dataframe(t.drop(columns=["actual_total"]), hide_index=True, width="stretch", column_config={
            "model": "Model", "mae_purchases": st.column_config.NumberColumn("MAE purchases", format="%.3f"),
            "rmse_purchases": st.column_config.NumberColumn("RMSE purchases", format="%.3f"),
            "predicted_total": st.column_config.NumberColumn(f"Predicted total (actual {int(t['actual_total'].iloc[0]):,})", format="%.0f"),
            "auc_bought_again": st.column_config.NumberColumn("AUC buys again", format="%.3f"),
            "auc_score_used": "Score used", "brier": st.column_config.NumberColumn("Brier", format="%.3f")})
        v = valid["value"]
        st.markdown(
            f"- Ranking who buys again: Pareto/NBD AUC **{t.loc[t.model == 'Pareto/NBD', 'auc_bought_again'].iloc[0]:.3f}** "
            f"vs **{valid['baseline_auc_recency']:.3f}** for simply sorting by days since last purchase.\n"
            f"- Revenue per customer: model MAE £{v['mae_revenue_model']:,.0f} vs £{v['mae_revenue_baseline']:,.0f} for each customer's "
            f"own past rate (Spearman {v['spearman_model']:.2f} vs {v['spearman_baseline']:.2f}).\n"
            f"- Total holdout revenue: predicted £{v['predicted_total_revenue']:,.0f} vs actual £{v['actual_total_revenue']:,.0f}. "
            "The models have no seasonality, and the holdout contains the autumn peak.")

st.caption("Data: Online Retail II, UCI Machine Learning Repository (CC BY 4.0). Code: MIT.")

"""Model choices for customer value, shared by scoring and validation.

Transaction model: Pareto/NBD (Schmittlein, Morrison & Colombo 1987), fitted by MAP with
pymc-marketing defaults. BG/NBD was the first plan, but it assumes nobody drops out before
their first repeat purchase, so every one-time buyer gets P(alive) = 1. On this data that
makes its activity ranking worse than random (see reports/clv_validation.json).
Spend model: Gamma-Gamma (Fader, Hardie & Lee 2005) on repeat customers.
"""
from __future__ import annotations

import logging
import warnings

import numpy as np
import pandas as pd
from pymc_marketing import clv

SEED = 42
RFM_COLS = ["customer_id", "frequency", "recency", "T"]


def quiet() -> None:
    warnings.filterwarnings("ignore")
    logging.getLogger("pymc").setLevel(logging.ERROR)
    logging.getLogger("pymc_marketing").setLevel(logging.ERROR)


def fit_transactions(summary: pd.DataFrame, kind: str = "pareto_nbd"):
    model = {
        "pareto_nbd": clv.ParetoNBDModel,
        "bg_nbd": clv.BetaGeoModel,
        "mbg_nbd": clv.ModifiedBetaGeoModel,
    }[kind]()
    model.fit(summary[RFM_COLS], method="map", progressbar=False, random_seed=SEED)
    return model


def fit_spend(summary: pd.DataFrame):
    repeat = summary[summary["frequency"] > 0]
    model = clv.GammaGammaModel()
    model.fit(repeat[["customer_id", "frequency", "monetary_value"]], method="map",
              progressbar=False, random_seed=SEED)
    return model


def flat(arr) -> np.ndarray:
    return np.asarray(arr).reshape(-1)


def predict(tx_model, spend_model, summary: pd.DataFrame, horizon_days: int,
            monthly_discount: float = 0.01) -> pd.DataFrame:
    """Per-customer predictions over the next `horizon_days`."""
    out = pd.DataFrame({"customer_id": summary["customer_id"].to_numpy()})
    out["p_alive"] = flat(tx_model.expected_probability_alive(summary))
    out["expected_purchases"] = flat(tx_model.expected_purchases(summary, future_t=horizon_days))
    if hasattr(tx_model, "expected_purchase_probability"):
        p0 = tx_model.expected_purchase_probability(summary, n_purchases=0, future_t=horizon_days)
        out["p_buy"] = 1 - flat(p0)
    out["expected_avg_value"] = flat(spend_model.expected_customer_spend(summary))
    months = max(1, round(horizon_days / 30))
    out["predicted_clv"] = flat(spend_model.expected_customer_lifetime_value(
        tx_model, summary, future_t=months, discount_rate=monthly_discount, time_unit="D"))
    return out

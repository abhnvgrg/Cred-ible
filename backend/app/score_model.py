from __future__ import annotations

"""
Logic Score model
=================
Predicts the 300-900 credit score for New-to-Credit borrowers, using only
signals the app can observe itself.

Identifiers, sensitive attributes and columns that restate the answer (lender,
offer, decision, bureau fields) are never inputs. The training data is
synthetic, so holdout metrics describe fit to that data, not real-world risk.

The dataset's loan_decision column is not modelled: it judges loan requests
averaging about 38 lakh rupees, far above the limits this app recommends.
"""

from datetime import datetime, timezone
from functools import lru_cache
import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

from .schemas import BorrowerSignalInput, ModelAssessment
from .score_bands import clamp_score

logger = logging.getLogger(__name__)

ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts"
SCORE_MODEL_PATH = ARTIFACT_DIR / "logic_score_model.joblib"
SCORE_METRICS_PATH = ARTIFACT_DIR / "logic_score_metrics.json"

FEATURE_COLUMNS = [
    "monthly_income_inr",
    "bank_balance_avg_3m_inr",
    "savings_rate_pct",
    "upi_monthly_txn_count",
    "upi_monthly_txn_value_inr",
    "mobile_bill_ontime_pct",
    "utility_bill_ontime_pct",
    "rent_ontime_pct",
    "gst_compliance_score",
    "emi_to_income_ratio",
]
_SOURCE_COLUMNS = [column for column in FEATURE_COLUMNS if column != "emi_to_income_ratio"]
REQUIRED_COLUMNS = [
    *_SOURCE_COLUMNS,
    "existing_emi_burden_inr",
    "is_new_to_credit",
    "credit_score",
]
MIN_TRAINING_ROWS = 100
RANDOM_STATE = 42
# Statements often lack some signals, so the model also trains with gaps.
MISSING_VALUE_RATE = 0.15


def dataset_is_supported(df: pd.DataFrame) -> bool:
    return set(REQUIRED_COLUMNS).issubset(df.columns)


def _training_features(df: pd.DataFrame) -> pd.DataFrame:
    features = df[_SOURCE_COLUMNS].apply(pd.to_numeric, errors="coerce").astype(float)
    for column in ("rent_ontime_pct", "gst_compliance_score"):
        # The dataset writes -1 for "not applicable".
        features[column] = features[column].where(features[column] >= 0)
    income = features["monthly_income_inr"].clip(lower=1)
    features["emi_to_income_ratio"] = (
        pd.to_numeric(df["existing_emi_burden_inr"], errors="coerce") / income
    )
    return features[FEATURE_COLUMNS]


def _with_gaps(features: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_STATE)
    return features.mask(rng.random(features.shape) < MISSING_VALUE_RATE)


def train_score_model(df: pd.DataFrame) -> dict[str, float]:
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing score-model columns: {', '.join(missing)}.")

    rows = df[pd.to_numeric(df["is_new_to_credit"], errors="coerce") == 1]
    rows = rows.dropna(subset=["credit_score"])
    if len(rows) < MIN_TRAINING_ROWS:
        raise ValueError(
            f"Score model needs at least {MIN_TRAINING_ROWS} New-to-Credit rows, found {len(rows)}."
        )

    features = _training_features(rows)
    scores = rows["credit_score"].astype(float)

    x_train, x_test, score_train, score_test = train_test_split(
        features, scores, test_size=0.25, random_state=RANDOM_STATE
    )
    regressor = HistGradientBoostingRegressor(random_state=RANDOM_STATE)
    regressor.fit(_with_gaps(x_train), score_train)
    predicted_scores = regressor.predict(x_test)
    metrics = {
        "training_rows": float(len(rows)),
        "score_holdout_r2": float(r2_score(score_test, predicted_scores)),
        "score_holdout_mae": float(mean_absolute_error(score_test, predicted_scores)),
    }

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "regressor": regressor,
            "feature_columns": FEATURE_COLUMNS,
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        },
        SCORE_MODEL_PATH,
        compress=3,
    )
    SCORE_METRICS_PATH.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics


@lru_cache(maxsize=1)
def _load_artifact(path: str, modified_ns: int) -> dict[str, Any]:
    return joblib.load(path)


def _mean_known(*values: float | None) -> float | None:
    known = [value for value in values if value is not None]
    return sum(known) / len(known) if known else None


def _percent(value: float | None) -> float | None:
    return None if value is None else value * 100


def features_from_payload(payload: BorrowerSignalInput) -> dict[str, float | None]:
    upi, utilities, financials = payload.upi, payload.utilities, payload.financials
    gst = payload.gst if payload.gst and payload.gst.is_applicable else None
    return {
        "monthly_income_inr": payload.employment.monthly_income_inr,
        "bank_balance_avg_3m_inr": financials.bank_balance_avg_3m_inr if financials else None,
        "savings_rate_pct": financials.savings_rate_pct if financials else None,
        "upi_monthly_txn_count": upi.transaction_frequency_per_month,
        "upi_monthly_txn_value_inr": (
            upi.transaction_frequency_per_month * upi.average_transaction_value_inr
        ),
        "mobile_bill_ontime_pct": _percent(payload.mobile.consistency_score),
        "utility_bill_ontime_pct": _percent(
            _mean_known(utilities.electricity_on_time_ratio, utilities.water_on_time_ratio)
        ),
        "rent_ontime_pct": _percent(payload.rent.on_time_payment_ratio if payload.rent else None),
        "gst_compliance_score": _percent(gst.filing_consistency_score if gst else None),
        "emi_to_income_ratio": financials.emi_to_income_ratio if financials else None,
    }


def assess(payload: BorrowerSignalInput) -> ModelAssessment | None:
    """Return the model's view, or None so scoring continues on the agents alone."""
    try:
        modified_ns = SCORE_MODEL_PATH.stat().st_mtime_ns
        artifact = _load_artifact(str(SCORE_MODEL_PATH), modified_ns)
        row = pd.DataFrame([features_from_payload(payload)], dtype=float)[artifact["feature_columns"]]
        return ModelAssessment(
            score=clamp_score(float(artifact["regressor"].predict(row)[0])),
            trained_at_utc=artifact["trained_at_utc"],
        )
    except FileNotFoundError:
        return None
    except Exception:
        logger.exception("Logic Score model could not be used; scoring with agents only.")
        return None

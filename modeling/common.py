"""Shared data contract and estimators for retrospective math analysis."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/audit/analysis_dataset.csv"
OUTPUT = ROOT / "output/modeling"
SEED = 42
TRAIN_YEARS = (2019, 2022, 2023)
CONFIRM_YEAR = 2024
TEST_YEAR = 2025
TARGET = "weighted_math_rate"
NEED_FEATURES = ("low_income_pct", "disability_pct", "english_learner_pct")
NUMERIC_FEATURES = NEED_FEATURES + (
    "total_enrollment",
    "aid_per_pupil_prior_year",
    "spending_per_pupil_prior_year",
)
CATEGORICAL_FEATURES = ("reported_test_grade_pattern",)
ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def load_dataset() -> pd.DataFrame:
    frame = pd.read_csv(SOURCE, dtype={"district_code": str})
    required = {"district_code", "school_year", "inclusive_eligible", TARGET, *ALL_FEATURES}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Analysis dataset missing columns: {sorted(missing)}")
    if frame.duplicated(["district_code", "school_year"]).any():
        raise ValueError("Analysis dataset has duplicate district-year keys")
    frame = frame.loc[frame["inclusive_eligible"] == True].copy()
    if not frame["type_verified"].all() or not frame["is_verified_regular_operating"].all():
        raise ValueError("Primary cohort contains an unverified or non-regular district")
    if frame[TARGET].isna().any():
        raise ValueError("Primary cohort has a missing target")
    if set(frame["school_year"]) != {*TRAIN_YEARS, CONFIRM_YEAR, TEST_YEAR}:
        raise ValueError("Unexpected model years")
    return frame.sort_values(["school_year", "district_code"]).reset_index(drop=True)


def preprocessor(features: tuple[str, ...] = ALL_FEATURES) -> ColumnTransformer:
    numeric = [name for name in features if name in NUMERIC_FEATURES]
    categorical = [name for name in features if name in CATEGORICAL_FEATURES]
    steps: list[tuple[str, object, list[str]]] = []
    if numeric:
        steps.append((
            "numeric",
            Pipeline([
                ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
                ("scaler", StandardScaler()),
            ]),
            numeric,
        ))
    if categorical:
        steps.append((
            "grade_pattern",
            OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            categorical,
        ))
    return ColumnTransformer(steps, sparse_threshold=0)


def metric_dict(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float | int]:
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if len(actual) == 0 or len(actual) != len(predicted):
        raise ValueError("Metric arrays must be nonempty and aligned")
    residual = actual - predicted
    rmse = float(np.sqrt(np.mean(np.square(residual))))
    mae = float(np.mean(np.abs(residual)))
    denom = float(np.sum(np.square(actual - actual.mean())))
    r2 = float(1 - np.sum(np.square(residual)) / denom) if denom else float("nan")
    return {"n": len(actual), "rmse": rmse, "mae": mae, "r2": r2,
            "mean_error": float(np.mean(predicted - actual))}

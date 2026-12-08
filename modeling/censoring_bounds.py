"""Bound the held-out 2025 target where NJDOE reports a rate as <10%."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from modeling.common import OUTPUT, TARGET, metric_dict
from scripts.loaders.common import connect


def main() -> None:
    predictions = pd.read_csv(OUTPUT / "test_predictions.csv", dtype={"district_code": str})
    if predictions["school_year"].nunique() != 1 or predictions["school_year"].iloc[0] != 2025:
        raise ValueError("Censoring bounds apply only to the held-out 2025 year")
    with connect() as conn, conn.cursor() as cursor:
        cursor.execute("""
            SELECT district_code, grade, parsed_rate::float AS parsed_rate,
                   valid_scores, suppression_reason
            FROM assessment_math_grade
            WHERE school_year = 2025 AND subgroup = 'All Students'
              AND district_code = ANY(%s)
        """, (predictions["district_code"].tolist(),))
        cells = pd.DataFrame(cursor.fetchall(), columns=[column.name for column in cursor.description])

    cells["valid_scores"] = pd.to_numeric(cells["valid_scores"], errors="coerce")
    observed = cells["parsed_rate"].notna() & cells["valid_scores"].gt(0)
    censored = cells["suppression_reason"].eq("<10%") & cells["valid_scores"].gt(0)
    cells["observed_numerator"] = np.where(observed, cells["parsed_rate"] * cells["valid_scores"], 0.0)
    cells["observed_scores"] = np.where(observed, cells["valid_scores"], 0.0)
    cells["censored_scores"] = np.where(censored, cells["valid_scores"], 0.0)
    cells["censored_cells"] = censored.astype(int)
    totals = cells.groupby("district_code", as_index=False)[
        ["observed_numerator", "observed_scores", "censored_scores", "censored_cells"]
    ].sum()
    bounded = predictions.merge(totals, on="district_code", validate="one_to_one")
    if len(bounded) != len(predictions):
        raise ValueError("2025 assessment rows do not cover the test cohort")
    reconstructed = bounded["observed_numerator"] / bounded["observed_scores"]
    if not np.allclose(reconstructed, bounded[TARGET], atol=1e-9):
        raise ValueError("Observed grade cells do not reproduce the saved 2025 target")

    denominator = bounded["observed_scores"] + bounded["censored_scores"]
    scenarios = {"lower_0": 0.0, "midpoint_5": 5.0, "upper_9_9": 9.9}
    results = []
    for label, rate in scenarios.items():
        column = f"target_{label}"
        bounded[column] = (bounded["observed_numerator"] + rate * bounded["censored_scores"]) / denominator
        results.append({"scenario": label, "assumed_censored_rate": rate,
                        **metric_dict(bounded[column], bounded["random_forest"])})
    bounded[["district_code", TARGET, "censored_cells", "censored_scores",
             "target_lower_0", "target_midpoint_5", "target_upper_9_9"]].to_csv(
                 OUTPUT / "censoring_bounds_2025.csv", index=False)
    affected = bounded["censored_cells"].gt(0)
    summary = {
        "scope": "fixed 2025 test cohort; forest predictions unchanged",
        "districts": len(bounded),
        "districts_with_censored_cells": int(affected.sum()),
        "censored_cells_with_valid_scores": int(bounded["censored_cells"].sum()),
        "observed_target_rmse": metric_dict(bounded[TARGET], bounded["random_forest"])["rmse"],
        "scenarios": results,
        "limitations": [
            "Only <10% cells with published valid-score counts are bounded.",
            "Fewer than 10 testers and blank cells have no usable denominator and remain excluded.",
            "Training-year * combines suppression reasons, so these bounds apply only to 2025.",
            "This changes the target on a fixed cohort; it is not a retrained-model comparison."
        ],
    }
    (OUTPUT / "censoring_bounds_2025.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

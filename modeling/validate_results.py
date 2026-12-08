"""Check saved model evidence independently of the training code."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/modeling"


def main() -> None:
    source = pd.read_csv(ROOT / "data/audit/analysis_dataset.csv", dtype={"district_code": str})
    predictions = pd.read_csv(OUT / "test_predictions.csv", dtype={"district_code": str})
    metrics = pd.read_csv(OUT / "model_metrics.csv")
    clusters = pd.read_csv(OUT / "peer_group_assignments.csv", dtype={"district_code": str})
    selected = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    eligible = source[(source.school_year == 2025) & (source.inclusive_eligible == True)]
    problems = []
    if len(predictions) != len(eligible) or predictions.district_code.duplicated().any():
        problems.append("2025 prediction keys do not match eligible cohort size")
    if set(predictions.district_code) != set(eligible.district_code):
        problems.append("2025 prediction district keys do not match the frozen cohort")
    if not set(predictions.school_year) == {2025}:
        problems.append("Test predictions contain a year other than 2025")
    model_names = ("training_mean", "student_need_only", "ridge", "decision_tree", "random_forest")
    for name in model_names:
        row = metrics[(metrics.split == "test") & (metrics.model == name)]
        if len(row) != 1 or predictions[name].isna().any():
            problems.append(f"Missing or duplicate metric/prediction for {name}")
            continue
        error = predictions[name].to_numpy() - predictions.weighted_math_rate.to_numpy()
        recalculated = {"rmse": np.sqrt(np.mean(error ** 2)), "mae": np.mean(np.abs(error)),
                        "mean_error": np.mean(error)}
        for metric, value in recalculated.items():
            if not np.isclose(row.iloc[0][metric], value, atol=1e-8):
                problems.append(f"Saved {name} {metric} does not reproduce")
    test_clusters = clusters[clusters.school_year == 2025]
    if set(test_clusters.district_code) != set(predictions.district_code):
        problems.append("Peer assignments do not cover the 2025 modeled cohort")
    peer_columns = [name for name in clusters if name.startswith("peer_feature_")]
    if not peer_columns or clusters[peer_columns].isna().any().any():
        problems.append("Saved peer feature vectors are missing or contain nulls")
    if test_clusters.cluster.value_counts().min() < 20:
        problems.append("A peer cluster is too small for this dashboard")
    if selected["primary_model_selected_by_grouped_cv"] not in model_names:
        problems.append("Selected model missing from evidence")
    for name in ("model_comparison_2025.png", "observed_vs_estimated_2025.png",
                 "error_by_low_income_2025.png", "peer_group_profiles.png"):
        if not (OUT / name).exists() or (OUT / name).stat().st_size < 1000:
            problems.append(f"Figure missing or empty: {name}")
    result = {"validation_passed": not problems, "problems": problems,
              "test_districts": len(predictions), "selected_model": selected["primary_model_selected_by_grouped_cv"],
              "test_cluster_sizes": test_clusters.cluster.value_counts().sort_index().to_dict()}
    (OUT / "validation.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

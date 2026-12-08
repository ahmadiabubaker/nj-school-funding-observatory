"""Fit district context models and peer groups from the frozen analysis export.

Run from the project root: .venv/Scripts/python.exe -m modeling.run_models
This is a retrospective analysis. The 2025 outcomes are not model inputs or
hyperparameter-selection data.
"""

from __future__ import annotations

import json
from itertools import combinations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.linear_model import Ridge
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.model_selection import GroupKFold, ParameterGrid
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor

from modeling.common import (
    ALL_FEATURES, CONFIRM_YEAR, NEED_FEATURES, OUTPUT, ROOT, SEED,
    TARGET, TEST_YEAR, TRAIN_YEARS, load_dataset, metric_dict, preprocessor,
)


def candidate_models() -> dict[str, list[tuple[dict, object]]]:
    return {
        "ridge": [(p, Ridge(**p)) for p in ParameterGrid({"alpha": [1.0, 10.0, 100.0]})],
        "decision_tree": [
            (p, DecisionTreeRegressor(random_state=SEED, **p))
            for p in ParameterGrid({"max_depth": [3, 5, 8], "min_samples_leaf": [10, 25]})
        ],
        "random_forest": [
            (p, RandomForestRegressor(n_estimators=150, n_jobs=-1, random_state=SEED, **p))
            for p in ParameterGrid({"max_depth": [5, None], "min_samples_leaf": [5, 15]})
        ],
    }


def make_pipeline(estimator: object, features=ALL_FEATURES) -> Pipeline:
    return Pipeline([("prep", preprocessor(tuple(features))), ("model", clone(estimator))])


def fit_and_predict(estimator: object, fit: pd.DataFrame, score: pd.DataFrame,
                    features=ALL_FEATURES) -> tuple[Pipeline, np.ndarray]:
    pipeline = make_pipeline(estimator, features)
    pipeline.fit(fit[list(features)], fit[TARGET])
    return pipeline, pipeline.predict(score[list(features)])


def group_cv(train: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rows = []
    selected = {}
    splitter = GroupKFold(n_splits=4, shuffle=True, random_state=SEED)
    folds = list(splitter.split(train, train[TARGET], groups=train["district_code"]))
    for name, candidates in candidate_models().items():
        for params, estimator in candidates:
            fold_rmse = []
            for fit_index, hold_index in folds:
                fit = train.iloc[fit_index]
                hold = train.iloc[hold_index]
                _, predicted = fit_and_predict(estimator, fit, hold)
                fold_rmse.append(metric_dict(hold[TARGET], predicted)["rmse"])
            rows.append({"model": name, "parameters": json.dumps(params, sort_keys=True),
                         "cv_rmse_mean": float(np.mean(fold_rmse)),
                         "cv_rmse_sd": float(np.std(fold_rmse, ddof=1)),
                         "fold_rmse": json.dumps([round(v, 5) for v in fold_rmse])})
        best = min((row for row in rows if row["model"] == name), key=lambda row: row["cv_rmse_mean"])
        selected[name] = json.loads(best["parameters"])
    return pd.DataFrame(rows).sort_values(["model", "cv_rmse_mean"]), selected


def estimator_for(name: str, params: dict):
    if name == "ridge":
        return Ridge(**params)
    if name == "decision_tree":
        return DecisionTreeRegressor(random_state=SEED, **params)
    if name == "random_forest":
        return RandomForestRegressor(n_estimators=150, n_jobs=-1, random_state=SEED, **params)
    raise ValueError(name)


def paired_cluster_bootstrap(frame: pd.DataFrame, model_name: str,
                             baseline: str, repeats: int = 1000) -> dict:
    """Resample district identities; keep all rows of a sampled district together."""
    groups = frame["district_code"].unique()
    index = {key: np.flatnonzero(frame["district_code"].to_numpy() == key) for key in groups}
    actual = frame[TARGET].to_numpy(dtype=float)
    model = frame[model_name].to_numpy(dtype=float)
    base = frame[baseline].to_numpy(dtype=float)
    rng = np.random.default_rng(SEED)
    differences = np.empty(repeats)
    for i in range(repeats):
        chosen = rng.choice(groups, size=len(groups), replace=True)
        positions = np.concatenate([index[key] for key in chosen])
        differences[i] = (metric_dict(actual[positions], model[positions])["rmse"]
                          - metric_dict(actual[positions], base[positions])["rmse"])
    return {"model": model_name, "baseline": baseline,
            "rmse_difference": metric_dict(actual, model)["rmse"] - metric_dict(actual, base)["rmse"],
            "ci_low": float(np.quantile(differences, .025)),
            "ci_high": float(np.quantile(differences, .975)),
            "bootstrap_districts": len(groups), "bootstrap_repeats": repeats}


def reference_predictions(fit: pd.DataFrame, score: pd.DataFrame) -> pd.DataFrame:
    # This grade-pattern reference is trained on development years only.
    grade_mean = fit.groupby("reported_test_grade_pattern")[TARGET].mean()
    default = float(fit[TARGET].mean())
    lag = (fit.sort_values("school_year")
           .drop_duplicates("district_code", keep="last")
           .set_index("district_code")[TARGET])
    result = pd.DataFrame(index=score.index)
    result["grade_pattern_reference"] = score["reported_test_grade_pattern"].map(grade_mean).fillna(default)
    result["lagged_outcome_reference"] = score["district_code"].map(lag)
    return result


def error_slices(train: pd.DataFrame, test: pd.DataFrame, primary: str) -> pd.DataFrame:
    result = test.copy()
    poverty_edges = np.unique(np.quantile(train["low_income_pct"].dropna(), np.linspace(0, 1, 6)))
    size_edges = np.unique(np.quantile(train["total_enrollment"].dropna(), np.linspace(0, 1, 4)))
    poverty_edges[0], poverty_edges[-1] = -np.inf, np.inf
    size_edges[0], size_edges[-1] = -np.inf, np.inf
    result["poverty_group"] = pd.cut(result["low_income_pct"], poverty_edges,
                                      labels=[f"Q{i+1}" for i in range(len(poverty_edges)-1)])
    result["size_group"] = pd.cut(result["total_enrollment"], size_edges,
                                   labels=[f"T{i+1}" for i in range(len(size_edges)-1)])
    result["coverage_group"] = pd.cut(result["observed_grade_share"],
                                       [-.01, .5, .999999, 1.000001],
                                       labels=["half", "partial_above_half", "all_reported"])
    rows = []
    for grouping in ("poverty_group", "size_group", "coverage_group"):
        for label, part in result.groupby(grouping, observed=True):
            if part.empty:
                continue
            metrics = metric_dict(part[TARGET], part[primary])
            rows.append({"grouping": grouping, "group": str(label), **metrics,
                         "mean_error": float((part[primary] - part[TARGET]).mean()),
                         "mean_low_income_pct": float(part["low_income_pct"].mean())})
    return pd.DataFrame(rows)


def fit_clusters(train: pd.DataFrame, all_data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    features = [*NEED_FEATURES, "total_enrollment", "reported_test_grade_pattern"]
    numeric = [*NEED_FEATURES, "log_enrollment"]
    def numeric_frame(frame: pd.DataFrame) -> pd.DataFrame:
        result = frame[list(NEED_FEATURES)].copy()
        result["log_enrollment"] = np.log1p(frame["total_enrollment"].clip(lower=0))
        return result
    source = numeric_frame(train)
    lower = source.quantile(.01)
    upper = source.quantile(.99)
    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    one_hot = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    def transform(frame: pd.DataFrame, fit: bool = False) -> np.ndarray:
        clipped = numeric_frame(frame).clip(lower=lower, upper=upper, axis=1)
        if fit:
            scaled = scaler.fit_transform(imputer.fit_transform(clipped[numeric]))
            pattern = one_hot.fit_transform(frame[["reported_test_grade_pattern"]])
        else:
            scaled = scaler.transform(imputer.transform(clipped[numeric]))
            pattern = one_hot.transform(frame[["reported_test_grade_pattern"]])
        return np.column_stack([scaled, pattern])
    matrix = transform(train, fit=True)
    criteria = []
    for k in range(2, 7):
        models = [KMeans(n_clusters=k, n_init=20, random_state=SEED + offset).fit(matrix)
                  for offset in range(4)]
        labels = models[0].labels_
        silhouette = float(silhouette_score(matrix, labels, sample_size=min(1000, len(matrix)), random_state=SEED))
        stability = float(np.mean([adjusted_rand_score(models[0].labels_, m.labels_) for m in models[1:]]))
        minimum_share = float(np.bincount(labels).min() / len(labels))
        criteria.append({"k": k, "silhouette": silhouette,
                         "seed_stability_ari": stability, "smallest_cluster_share": minimum_share})
    scores = pd.DataFrame(criteria)
    eligible = scores[scores["smallest_cluster_share"] >= .05]
    if eligible.empty:
        raise ValueError("K-means made only tiny outlier groups; peer groups need another method")
    chosen_k = int(eligible.sort_values("silhouette", ascending=False).iloc[0]["k"])
    final = KMeans(n_clusters=chosen_k, n_init=30, random_state=SEED).fit(matrix)
    assigned = all_data[["district_code", "school_year", *features]].copy()
    all_vectors = transform(all_data)
    assigned["cluster"] = final.predict(all_vectors)
    # Save the same transformed feature space used by K-means so the app can
    # rank nearby districts within a broad cluster using more than enrollment.
    for index in range(all_vectors.shape[1]):
        assigned[f"peer_feature_{index:02d}"] = all_vectors[:, index]
    profiles = (assigned.groupby("cluster")
                .agg(district_years=("district_code", "size"),
                     districts=("district_code", "nunique"),
                     mean_low_income_pct=("low_income_pct", "mean"),
                     mean_disability_pct=("disability_pct", "mean"),
                     mean_english_learner_pct=("english_learner_pct", "mean"),
                     median_enrollment=("total_enrollment", "median"))
                .reset_index())
    patterns = assigned.groupby(["cluster", "reported_test_grade_pattern"]).size().reset_index(name="n")
    dominant = patterns.sort_values(["cluster", "n"], ascending=[True, False]).drop_duplicates("cluster")
    profiles = profiles.merge(dominant[["cluster", "reported_test_grade_pattern"]], on="cluster")
    scores["selected"] = scores["k"].eq(chosen_k)
    return assigned, profiles, scores


def make_figures(metrics: pd.DataFrame, predictions: pd.DataFrame,
                 slices: pd.DataFrame, primary: str, clusters: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 5))
    view = metrics[metrics["split"] == "test"].sort_values("rmse")
    names = {"lagged_outcome_reference": "Prior outcome reference*",
             "random_forest": "Random forest", "decision_tree": "Decision tree",
             "ridge": "Ridge", "student_need_only": "Need-only baseline",
             "grade_pattern_reference": "Grade-pattern reference", "training_mean": "Training mean"}
    colors = ["#657883" if name == "lagged_outcome_reference" else
              "#196c55" if name == primary else "#3d6b8a" for name in view["model"]]
    ax.barh(view["model"].map(names), view["rmse"], color=colors)
    ax.invert_yaxis()
    ax.set_xlabel("2025 RMSE (percentage points; lower is better)")
    ax.set_title("Retrospective math-rate model comparison")
    fig.text(.5, .015, "*Uses the prior district math outcome and covers 450 districts; context models cover 452.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(OUTPUT / "model_comparison_2025.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.scatter(predictions[TARGET], predictions[primary], s=16, alpha=.55, color="#3d6b8a")
    ax.plot([0, 100], [0, 100], linestyle="--", color="black", linewidth=1)
    ax.set(xlim=(0, 100), ylim=(0, 100), xlabel="Observed math rate (%)",
           ylabel="Model estimate (%)", title="2025 held-out districts: random forest")
    fig.tight_layout()
    fig.savefig(OUTPUT / "observed_vs_estimated_2025.png", dpi=180)
    plt.close(fig)

    poverty = slices[slices["grouping"] == "poverty_group"]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(poverty["group"], poverty["mae"], color="#648c7a")
    ax.set(xlabel="Development-defined low-income quintile", ylabel="2025 MAE (percentage points)",
           title="Random forest error by student need")
    fig.tight_layout()
    fig.savefig(OUTPUT / "error_by_low_income_2025.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.scatter(clusters["median_enrollment"], clusters["mean_low_income_pct"],
               s=clusters["districts"] * 3, color="#9175a5", alpha=.75)
    for row in clusters.itertuples():
        ax.annotate(str(row.cluster), (row.median_enrollment, row.mean_low_income_pct))
    ax.set(xlabel="Median enrollment", ylabel="Mean low-income share (%)",
           title="K-means peer-group profiles (cluster labels are arbitrary)")
    fig.tight_layout()
    fig.savefig(OUTPUT / "peer_group_profiles.png", dpi=180)
    plt.close(fig)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    data = load_dataset()
    train = data[data.school_year.isin(TRAIN_YEARS)].copy()
    confirm = data[data.school_year == CONFIRM_YEAR].copy()
    test = data[data.school_year == TEST_YEAR].copy()
    if train["district_code"].nunique() < 100 or len(test) < 100:
        raise ValueError("Unexpectedly small cohort")
    cv, selected = group_cv(train)
    cv.to_csv(OUTPUT / "grouped_cv.csv", index=False)
    (OUTPUT / "selected_parameters.json").write_text(json.dumps(selected, indent=2, sort_keys=True))
    primary = min(selected, key=lambda name: cv.loc[(cv.model == name) &
                   (cv.parameters == json.dumps(selected[name], sort_keys=True)), "cv_rmse_mean"].iloc[0])

    metrics = []
    fitted = {}
    for split_name, fit, score in (("confirmation", train, confirm),
                                   ("test", pd.concat([train, confirm]), test)):
        preds = score[["district_code", "school_year", TARGET, "low_income_pct",
                       "total_enrollment", "observed_grade_share"]].copy()
        preds["training_mean"] = float(fit[TARGET].mean())
        _, preds["student_need_only"] = fit_and_predict(Ridge(alpha=10.0), fit, score, NEED_FEATURES)
        for name, params in selected.items():
            pipeline, values = fit_and_predict(estimator_for(name, params), fit, score)
            preds[name] = values
            if split_name == "test":
                fitted[name] = pipeline
        refs = reference_predictions(fit, score)
        for column in refs:
            preds[column] = refs[column]
        for model in ("training_mean", "student_need_only", *selected, *refs.columns):
            valid = preds[model].notna()
            metrics.append({"split": split_name, "model": model,
                            **metric_dict(preds.loc[valid, TARGET], preds.loc[valid, model])})
        if split_name == "test":
            test_preds = preds
            preds.to_csv(OUTPUT / "test_predictions.csv", index=False)
        else:
            preds.to_csv(OUTPUT / "confirmation_predictions.csv", index=False)

    metric_frame = pd.DataFrame(metrics)
    metric_frame.to_csv(OUTPUT / "model_metrics.csv", index=False)
    intervals = [paired_cluster_bootstrap(test_preds, name, baseline)
                 for name in selected for baseline in ("training_mean", "student_need_only")]
    pd.DataFrame(intervals).to_csv(OUTPUT / "paired_rmse_intervals.csv", index=False)
    slices = error_slices(train, test_preds, primary)
    slices.to_csv(OUTPUT / "error_slices.csv", index=False)

    importance = []
    for name in ("decision_tree", "random_forest"):
        pipeline = fitted[name]
        for feature, value in zip(pipeline.named_steps["prep"].get_feature_names_out(),
                                  pipeline.named_steps["model"].feature_importances_):
            importance.append({"model": name, "feature": feature,
                               "impurity_importance": float(value)})
    pd.DataFrame(importance).sort_values(["model", "impurity_importance"],
                                         ascending=[True, False]).to_csv(OUTPUT / "tree_feature_importance.csv", index=False)

    assigned, profiles, cluster_scores = fit_clusters(train, data)
    assigned.to_csv(OUTPUT / "peer_group_assignments.csv", index=False)
    profiles.to_csv(OUTPUT / "peer_group_profiles.csv", index=False)
    cluster_scores.to_csv(OUTPUT / "kmeans_selection.csv", index=False)

    sensitivities = []
    chosen_estimator = estimator_for(primary, selected[primary])
    for label, criterion in (
        ("drop_2019", data.school_year.ne(2019)),
        ("complete_observed_grades", data.complete_grade_district),
        ("all_six_reported_grades", data.grades_reported.eq(6)),
    ):
        subset = data[criterion]
        fit = subset[subset.school_year.isin((*TRAIN_YEARS, CONFIRM_YEAR))]
        score = subset[subset.school_year == TEST_YEAR]
        if fit.empty or score.empty:
            continue
        _, values = fit_and_predict(chosen_estimator, fit, score)
        sensitivities.append({"analysis": label, "model": primary,
                              "train_n": len(fit), **metric_dict(score[TARGET], values),
                              "mean_target_test": float(score[TARGET].mean()),
                              "mean_low_income_test": float(score.low_income_pct.mean())})
    pd.DataFrame(sensitivities).to_csv(OUTPUT / "sensitivity_results.csv", index=False)
    make_figures(metric_frame, test_preds, slices, primary, profiles)

    summary = {
        "analysis_type": "retrospective, associational; not a school-quality ranking",
        "seed": SEED, "training_years": TRAIN_YEARS, "confirmation_year": CONFIRM_YEAR,
        "held_out_test_year": TEST_YEAR, "train_n": len(train), "confirmation_n": len(confirm),
        "test_n": len(test), "primary_model_selected_by_grouped_cv": primary,
        "selected_parameters": selected,
        "metrics": metric_frame.to_dict(orient="records"),
        "selected_k": int(cluster_scores.loc[cluster_scores.selected, "k"].iloc[0]),
        "limitations": ["same-year SPR need and grade-pattern features make this retrospective",
                        "reported grade rates are suppressed and the grade mix differs by district",
                        "aid and spending are associations, not causal effects"],
    }
    (OUTPUT / "results.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    print(metric_frame.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"Selected by grouped development CV: {primary}; k={summary['selected_k']}")


if __name__ == "__main__":
    main()

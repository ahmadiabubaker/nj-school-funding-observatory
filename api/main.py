"""Serve validated analysis snapshots without loading workbooks on requests."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "output/modeling"
DATA = ROOT / "data/audit/analysis_dataset.csv"
WEB = ROOT / "web"
CODE = re.compile(r"^\d{2}-\d{4}$")
BASE_FY2026_EAR = 14972.0  # FY2026 EAR Table 1 recommendation, not enacted aid.


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise RuntimeError(f"Missing analysis snapshot {path}; run the model pipeline first")
    return pd.read_csv(path, dtype={"district_code": str})


data = read_csv(DATA)
names = read_csv(MODEL / "district_directory.csv")
predictions = read_csv(MODEL / "test_predictions.csv")
clusters = read_csv(MODEL / "peer_group_assignments.csv")
peer_feature_columns = [column for column in clusters if column.startswith("peer_feature_")]
if not peer_feature_columns:
    raise RuntimeError("Peer feature vectors are missing; regenerate modeling snapshots")
profiles = read_csv(MODEL / "peer_group_profiles.csv")
metrics = read_csv(MODEL / "model_metrics.csv")
selected = json.loads((MODEL / "results.json").read_text(encoding="utf-8"))
if data.duplicated(["district_code", "school_year"]).any():
    raise RuntimeError("The district-year snapshot has duplicate keys")

latest = data[(data.school_year == 2025) & (data.inclusive_eligible == True)].copy()
latest = latest.merge(names, on="district_code", how="left", validate="one_to_one")
latest = latest.merge(clusters.loc[clusters.school_year == 2025, ["district_code", "cluster"]],
                      on="district_code", how="left", validate="one_to_one")
latest = latest.merge(predictions[["district_code", "random_forest"]],
                      on="district_code", how="left", validate="one_to_one")


def records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.to_json(orient="records"))


def get_code(value: str) -> str:
    if not CODE.fullmatch(value):
        raise HTTPException(status_code=400, detail="District code must have format CC-DDDD")
    return value


app = FastAPI(title="New Jersey School Funding Observatory", version="0.1.0")
origins = [s.strip() for s in os.getenv("CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",") if s.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=["GET"], allow_headers=["Accept", "Content-Type"])


@app.get("/health")
def health():
    return {"status": "ok", "districts_2025": len(latest),
            "analysis_version": "2026-12-05", "data_mode": "read-only snapshot"}


@app.get("/api/summary")
def summary():
    return {"districts_2025": len(latest), "analysis_district_years": len(data),
            "eligible_district_years": int(data.inclusive_eligible.sum()),
            "selected_model": selected["primary_model_selected_by_grouped_cv"],
            "selected_k": selected["selected_k"],
            "source_note": "NJDOE public files; reported outcomes are descriptive and retrospective"}


@app.get("/api/districts")
def districts(q: str = Query("", max_length=80), limit: int = Query(50, ge=1, le=500)):
    view = latest
    if q.strip():
        needle = re.escape(q.strip())
        view = view[view.district_code.str.contains(needle, case=False) |
                    view.district_name.fillna("").str.contains(needle, case=False, regex=True) |
                    view.county_name.fillna("").str.contains(needle, case=False, regex=True)]
    columns = ["district_code", "district_name", "county_name", "weighted_math_rate",
               "low_income_pct", "aid_per_pupil_prior_year", "spending_per_pupil_prior_year",
               "cluster"]
    view = view.sort_values(["district_name", "district_code"])
    return {"total": len(view), "items": records(view.head(limit)[columns])}


@app.get("/api/districts/{district_code}")
def district_profile(district_code: str):
    code = get_code(district_code)
    rows = data[data.district_code == code].sort_values("school_year")
    if rows.empty:
        raise HTTPException(status_code=404, detail="District not in the analysis snapshot")
    name = names[names.district_code == code]
    current = latest[latest.district_code == code]
    pred = predictions[predictions.district_code == code]
    history_columns = ["school_year", "weighted_math_rate", "low_income_pct",
                       "disability_pct", "english_learner_pct", "total_enrollment",
                       "aid_per_pupil_prior_year", "spending_per_pupil_prior_year",
                       "observed_grade_share", "inclusive_eligible"]
    return {"district_code": code,
            "district_name": name.district_name.iloc[0] if not name.empty else code,
            "county_name": name.county_name.iloc[0] if not name.empty else None,
            "history": records(rows[history_columns]),
            "latest_eligible": not current.empty,
            "cluster": int(current.cluster.iloc[0]) if not current.empty and pd.notna(current.cluster.iloc[0]) else None,
            "model_estimate_2025": float(pred.random_forest.iloc[0]) if not pred.empty else None,
            "interpretation": "A model gap is a prompt for investigation, not a school-quality rank or funding effect."}


@app.get("/api/peers/{district_code}")
def peers(district_code: str):
    code = get_code(district_code)
    own = latest[latest.district_code == code]
    if own.empty:
        raise HTTPException(status_code=404, detail="District not in the 2025 eligible cohort")
    cluster = int(own.cluster.iloc[0])
    vectors = clusters[clusters.school_year == 2025].set_index("district_code")
    own_vector = vectors.loc[code, peer_feature_columns]
    members = latest[(latest.cluster == cluster) & (latest.district_code != code)].copy()
    member_vectors = vectors.loc[members.district_code, peer_feature_columns]
    members["peer_distance"] = ((member_vectors.to_numpy(dtype=float)
                                  - own_vector.to_numpy(dtype=float)) ** 2).sum(axis=1) ** .5
    members = members.nsmallest(12, "peer_distance")
    profile = profiles[profiles.cluster == cluster]
    return {"cluster": cluster, "cluster_profile": records(profile)[0],
            "note": "Nearest districts in the same K-means group use standardized student need, enrollment, and reported-grade pattern; math results were excluded.",
            "members": records(members[["district_code", "district_name", "county_name", "weighted_math_rate",
                                         "low_income_pct", "total_enrollment"]])}


@app.get("/api/models")
def model_results():
    return {"metrics": records(metrics), "selected_model": selected["primary_model_selected_by_grouped_cv"],
            "train_years": selected["training_years"], "confirmation_year": selected["confirmation_year"],
            "test_year": selected["held_out_test_year"],
            "caution": "Retrospective associations. The prior-outcome reference uses more information and is not a model input. Do not rank school quality or infer effects of aid."}


def recommended_risk_weight(low_income_pct: float) -> float:
    if low_income_pct <= 20:
        return .47
    if low_income_pct >= 60:
        return .57
    return .47 + (low_income_pct - 20) / 40 * .10


@app.get("/api/scenario/{district_code}")
def scenario(district_code: str, at_risk_weight: float | None = Query(None, ge=.47, le=.57)):
    code = get_code(district_code)
    row = latest[latest.district_code == code]
    if row.empty:
        raise HTTPException(status_code=404, detail="District not in the 2025 eligible cohort")
    low_income = row.low_income_pct.iloc[0]
    enrollment = row.total_enrollment.iloc[0]
    if pd.isna(low_income) or pd.isna(enrollment):
        raise HTTPException(status_code=422, detail="Need share or enrollment missing for this district")
    proxy_students = float(enrollment * low_income / 100)
    baseline_weight = recommended_risk_weight(float(low_income))
    if at_risk_weight is None:
        at_risk_weight = baseline_weight
    baseline_component = BASE_FY2026_EAR * baseline_weight * proxy_students
    chosen_component = BASE_FY2026_EAR * at_risk_weight * proxy_students
    return {"district_code": code, "base_amount_fy2026_ear": BASE_FY2026_EAR,
            "observed_enrollment_2025": float(enrollment), "spr_low_income_pct_2025": float(low_income),
            "proxy_at_risk_students": round(proxy_students, 1),
            "recommended_weight_from_proxy_share": round(baseline_weight, 4),
            "chosen_weight": at_risk_weight,
            "baseline_component": round(baseline_component),
            "scenario_component": round(chosen_component),
            "difference": round(chosen_component - baseline_component),
            "warning": "Illustrative at-risk component sensitivity using FY2026 EAR recommended parameters and 2024-25 SPR proxies. This is not an official adequacy budget, equalization aid, an aid forecast, or a causal effect. Formula-defined resident/at-risk counts and local fair share are not available here."}


@app.get("/")
def index():
    return FileResponse(WEB / "index.html", media_type="text/html")


@app.get("/app.css")
def stylesheet():
    return FileResponse(WEB / "app.css", media_type="text/css")


@app.get("/app.js")
def javascript():
    return FileResponse(WEB / "app.js", media_type="application/javascript")

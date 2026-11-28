"""Task 4 -- reproducible exploratory figures.

All dollar figures are NOMINAL. A real, cited, validated CPI-U series was
not available to this phase in the time held (docs/decisions.md's "still to
freeze" list already carries "fix CPI base year" as a separate open item)
-- per instruction, better to report nominal and say so than fabricate a
deflator. Every axis/caption below says "nominal dollars" explicitly.

Run:
    .venv/Scripts/python.exe analysis/eda.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scripts.loaders.common import connect

ROOT = Path(__file__).resolve().parent.parent
FIG_DIR = ROOT / "output" / "figures"


def fetch_all(conn, sql, params=None):
    return conn.execute(sql, params or ()).fetchall()


def fig_coverage_by_year(conn):
    """Source/target coverage by year: total districts with enrollment,
    verified regular-operating with any math data, and the inclusive-cohort
    eligible count."""
    rows = fetch_all(conn, """
        SELECT e.school_year,
            COUNT(DISTINCT e.district_code) AS total_enrollment_districts,
            COUNT(DISTINCT v.district_code) FILTER (WHERE v.is_verified_regular_operating) AS verified_reg_op_with_math
        FROM enrollment e
        LEFT JOIN v_cohort_eligibility v
            ON v.district_code = e.district_code AND v.school_year = e.school_year
        GROUP BY e.school_year ORDER BY e.school_year
    """)
    years = [r[0] for r in rows]
    total = [r[1] for r in rows]
    verified = [r[2] for r in rows]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(years, total, marker="o", label="Districts with enrollment (any type)")
    ax.plot(years, verified, marker="o", label="Verified regular-operating with math data")
    ax.set_xlabel("School year (ending calendar year)")
    ax.set_ylabel("District count")
    ax.set_title("Source and target coverage by year")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    path = FIG_DIR / "coverage_by_year.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_aid_trends(conn):
    """Mean aid per pupil over time, nominal dollars, districts with an
    aid record only (has_aid_record excludes the no-record NULLs, matching
    v_peer_summary's convention -- never zero-filled)."""
    rows = fetch_all(conn, """
        SELECT school_year, AVG(aid_per_pupil) AS mean_aid, COUNT(*) AS n
        FROM v_aid_per_pupil WHERE has_aid_record GROUP BY school_year ORDER BY school_year
    """)
    years = [r[0] for r in rows]
    mean_aid = [float(r[1]) for r in rows]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(years, mean_aid, marker="o", color="darkgreen")
    ax.set_xlabel("School year (fiscal year = school year)")
    ax.set_ylabel("Mean state aid per pupil, NOMINAL dollars")
    ax.set_title("Statewide mean aid per pupil over time (nominal dollars, no CPI adjustment)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    path = FIG_DIR / "aid_per_pupil_trend_nominal.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_outcome_vs_low_income(conn):
    """Weighted math rate vs. low-income share, points colored by whether
    the district-year is in the inclusive cohort -- shows selection
    visually, not just in a table."""
    rows = fetch_all(conn, """
        SELECT dem.low_income_pct, v.weighted_math_rate,
            (v.is_verified_regular_operating AND v.observed_grade_share >= 0.50 AND v.total_valid_scores >= 100) AS included
        FROM v_cohort_eligibility v
        JOIN district_demographic dem
            ON dem.district_code = v.district_code AND dem.school_year = v.school_year
        WHERE v.school_year = 2023 AND v.weighted_math_rate IS NOT NULL AND dem.low_income_pct IS NOT NULL
    """)
    inc_x = [r[0] for r in rows if r[2]]
    inc_y = [r[1] for r in rows if r[2]]
    exc_x = [r[0] for r in rows if not r[2]]
    exc_y = [r[1] for r in rows if not r[2]]

    fig, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(exc_x, exc_y, alpha=0.5, s=20, color="tab:red", marker="x",
               label=f"Excluded from inclusive cohort (n={len(exc_x)})")
    ax.scatter(inc_x, inc_y, alpha=0.5, s=20, color="tab:blue", marker="o",
               label=f"Inclusive cohort (n={len(inc_x)})")
    ax.set_xlabel("Low-income share (%), 2023")
    ax.set_ylabel("Observed-grade valid-score-weighted math rate (%), 2023")
    ax.set_title("2023 math outcome vs. low-income share, by cohort inclusion\n"
                 "(development year -- not 2024/2025)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    path = FIG_DIR / "outcome_vs_low_income_2023.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_group_comparison(conn):
    """District-group comparison: distribution of weighted math rate by
    verified district_type, 2023, for every type with at least one
    observed value -- shows regular_operating vs charter vs county_vocational
    vs special_services side by side."""
    rows = fetch_all(conn, """
        SELECT v.district_type, v.weighted_math_rate
        FROM v_cohort_eligibility v
        WHERE v.school_year = 2023 AND v.type_verified AND v.weighted_math_rate IS NOT NULL
    """)
    by_type: dict[str, list[float]] = {}
    for dtype, rate in rows:
        by_type.setdefault(dtype, []).append(float(rate))
    by_type = {k: v for k, v in by_type.items() if len(v) >= 3}  # drop groups too small to plot meaningfully
    labels = sorted(by_type, key=lambda k: -len(by_type[k]))
    data = [by_type[k] for k in labels]
    labels_with_n = [f"{k}\n(n={len(by_type[k])})" for k in labels]

    fig, ax = plt.subplots(figsize=(8, 6))
    ax.boxplot(data, tick_labels=labels_with_n)
    ax.set_ylabel("Observed-grade valid-score-weighted math rate (%), 2023")
    ax.set_title("Math outcome distribution by officially verified district type, 2023")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    path = FIG_DIR / "outcome_by_district_type_2023.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main() -> int:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        paths = [
            fig_coverage_by_year(conn),
            fig_aid_trends(conn),
            fig_outcome_vs_low_income(conn),
            fig_group_comparison(conn),
        ]
        for p in paths:
            print(f"wrote {p.relative_to(ROOT)}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())

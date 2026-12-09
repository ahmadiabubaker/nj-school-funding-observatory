"""Summarize published aid and audited spending for a fixed district panel."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scripts.loaders.common import connect

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "data" / "audit"
FIGURES = ROOT / "output" / "figures"
FIRST_YEAR = 2017
LAST_YEAR = 2024

PANEL_SQL = """
WITH panel AS (
    SELECT d.district_code
    FROM district d
    JOIN v_aid_per_pupil a_start
      ON a_start.district_code = d.district_code
     AND a_start.school_year = %(first_year)s AND a_start.has_aid_record
    JOIN v_aid_per_pupil a_end
      ON a_end.district_code = d.district_code
     AND a_end.school_year = %(last_year)s AND a_end.has_aid_record
    JOIN spending s_start
      ON s_start.district_code = d.district_code
     AND s_start.fiscal_year = %(first_year)s
    JOIN spending s_end
      ON s_end.district_code = d.district_code
     AND s_end.fiscal_year = %(last_year)s
    WHERE d.type_verified AND d.district_type = 'regular_operating'
)
SELECT p.district_code, aid.school_year AS fiscal_year,
       aid.aid_per_pupil, spending.per_pupil_amount AS spending_per_pupil
FROM panel p
JOIN v_aid_per_pupil aid
  ON aid.district_code = p.district_code
 AND aid.school_year BETWEEN %(first_year)s AND %(last_year)s
 AND aid.has_aid_record
JOIN spending
  ON spending.district_code = p.district_code
 AND spending.fiscal_year = aid.school_year
ORDER BY p.district_code, aid.school_year
"""


def load_panel() -> pd.DataFrame:
    with connect() as conn, conn.cursor() as cursor:
        cursor.execute(PANEL_SQL, {"first_year": FIRST_YEAR, "last_year": LAST_YEAR})
        frame = pd.DataFrame(cursor.fetchall(), columns=[column.name for column in cursor.description])
    if frame.empty or frame.duplicated(["district_code", "fiscal_year"]).any():
        raise ValueError("Funding panel is empty or has duplicate district-year keys")
    years = set(range(FIRST_YEAR, LAST_YEAR + 1))
    counts = frame.groupby("district_code")["fiscal_year"].agg(lambda values: set(values) == years)
    if not counts.all():
        raise ValueError("The fixed funding panel is missing an intermediate year")
    for column in ("aid_per_pupil", "spending_per_pupil"):
        frame[column] = frame[column].astype(float)
    return frame


def paired_result(frame: pd.DataFrame, column: str) -> dict:
    wide = frame.pivot(index="district_code", columns="fiscal_year", values=column)
    change = wide[LAST_YEAR] - wide[FIRST_YEAR]
    return {
        "mean_start": float(wide[FIRST_YEAR].mean()),
        "mean_end": float(wide[LAST_YEAR].mean()),
        "median_paired_change": float(change.median()),
        "paired_change_q25": float(change.quantile(.25)),
        "paired_change_q75": float(change.quantile(.75)),
        "districts_increased": int(change.gt(0).sum()),
        "districts_decreased": int(change.lt(0).sum()),
    }


def main() -> None:
    AUDIT.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    frame = load_panel()
    n_districts = frame["district_code"].nunique()
    summary = (frame.groupby("fiscal_year")
               .agg(districts=("district_code", "nunique"),
                    mean_aid_per_pupil=("aid_per_pupil", "mean"),
                    median_aid_per_pupil=("aid_per_pupil", "median"),
                    mean_spending_per_pupil=("spending_per_pupil", "mean"),
                    median_spending_per_pupil=("spending_per_pupil", "median"))
               .reset_index())
    if not summary["districts"].eq(n_districts).all():
        raise ValueError("Funding-year summaries use different district counts")
    summary.to_csv(AUDIT / "funding_panel_summary.csv", index=False, float_format="%.2f")
    result = {
        "population": "NJDOE-verified regular operating districts with aid and spending in every fiscal year 2017-2024",
        "districts": n_districts,
        "first_fiscal_year": FIRST_YEAR,
        "last_fiscal_year": LAST_YEAR,
        "aid_per_pupil": paired_result(frame, "aid_per_pupil"),
        "audited_spending_per_pupil": paired_result(frame, "spending_per_pupil"),
        "interpretation_limits": [
            "All dollar amounts are nominal; no inflation adjustment was applied.",
            "Aid is divided by fall enrollment; spending uses NJDOE's published Daily Enrollment Plus Sent Pupils denominator.",
            "Aid uses the available publication edition for each year, including FY17 original and FY24 GBM.",
            "These are descriptive changes, not effects of funding on outcomes.",
        ],
    }
    (AUDIT / "funding_paired_change.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.3), sharex=True)
    years = summary["fiscal_year"].to_numpy()
    for ax, mean_column, median_column, title, color in [
        (axes[0], "mean_aid_per_pupil", "median_aid_per_pupil", "Published state aid per pupil", "#235f85"),
        (axes[1], "mean_spending_per_pupil", "median_spending_per_pupil", "Audited spending per pupil", "#326d43"),
    ]:
        ax.plot(years, summary[mean_column], marker="o", color=color, label="Mean")
        ax.plot(years, summary[median_column], marker="s", linestyle="--", color=color,
                alpha=.7, label="Median")
        ax.set_ylabel("Nominal dollars per pupil", fontsize=9)
        ax.set_title(title, fontsize=10)
        ax.tick_params(labelsize=8)
        ax.grid(alpha=.25)
        ax.legend(loc="upper left", frameon=False, fontsize=8)
        ax.set_xticks(years)
        ax.set_xlabel("Fiscal year", fontsize=9)
    fig.suptitle(f"Funding measures for the same {n_districts} regular districts, FY2017-FY2024",
                 fontsize=12)
    fig.text(.5, .015, "Aid and spending use different enrollment denominators; compare each series over time.",
             ha="center", fontsize=8)
    fig.tight_layout(rect=(0, .055, 1, .92))
    path = FIGURES / "funding_matched_panel_nominal.png"
    fig.savefig(path, dpi=180)
    plt.close(fig)
    print(json.dumps(result, indent=2))
    print(f"Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

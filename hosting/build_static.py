"""Build a read-only GitHub Pages copy of the local dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from shutil import copy2

from fastapi import HTTPException

from api import main as api

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DEST = ROOT / "site"


def main() -> None:
    DEST.mkdir(exist_ok=True)
    (DEST / "data").mkdir(exist_ok=True)

    for filename in ("app.css", "app.js", "static_api.js"):
        copy2(WEB / filename, DEST / filename)

    html = (WEB / "index.html").read_text(encoding="utf-8")
    script = '<script src="static_api.js" defer></script>\n  <script src="app.js" defer></script>'
    if html.count('<script src="app.js" defer></script>') != 1:
        raise ValueError("The dashboard script tag changed; review the static build")
    html = html.replace('<script src="app.js" defer></script>', script)
    (DEST / "index.html").write_text(html, encoding="utf-8")
    (DEST / ".nojekyll").touch()

    district_codes = sorted(api.data.district_code.unique())
    eligible_codes = sorted(api.latest.district_code.unique())
    if len(eligible_codes) != 452:
        raise ValueError(f"Expected the frozen 2025 cohort of 452, found {len(eligible_codes)}")
    scenarios = {}
    for code in eligible_codes:
        try:
            scenarios[code] = api.scenario(code, None)
        except HTTPException as error:
            if error.status_code != 422:
                raise
    snapshot = {
        "summary": api.summary(),
        "models": api.model_results(),
        "districts": api.districts(q="", limit=500),
        "profiles": {code: api.district_profile(code) for code in district_codes},
        "peers": {code: api.peers(code) for code in eligible_codes},
        "scenarios": scenarios,
    }
    if snapshot["districts"]["total"] != len(eligible_codes):
        raise ValueError("Search index does not match the eligible district cohort")
    target = DEST / "data" / "snapshot.json"
    target.write_text(json.dumps(snapshot, ensure_ascii=False, allow_nan=False,
                                 separators=(",", ":")), encoding="utf-8")
    print(f"Built {DEST.relative_to(ROOT)}: {len(eligible_codes)} searchable districts, "
          f"{len(district_codes)} profiles, {target.stat().st_size:,} snapshot bytes")


if __name__ == "__main__":
    main()

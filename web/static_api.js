"use strict";

// The hosted copy reads the same saved results as the local API.
let snapshotPromise;
function snapshot() {
  if (!snapshotPromise) {
    snapshotPromise = fetch("data/snapshot.json").then(response => {
      if (!response.ok) throw new Error(`Could not load site data (${response.status})`);
      return response.json();
    });
  }
  return snapshotPromise;
}

function roundLikePython(value) {
  const lower = Math.floor(value);
  const fraction = value - lower;
  if (Math.abs(fraction - 0.5) < 1e-9) return lower % 2 === 0 ? lower : lower + 1;
  return Math.round(value);
}

function riskWeight(lowIncome) {
  if (lowIncome <= 20) return 0.47;
  if (lowIncome >= 60) return 0.57;
  return 0.47 + (lowIncome - 20) / 40 * 0.10;
}

window.njfoStaticGet = async function (path) {
  const data = await snapshot();
  const url = new URL(path, window.location.origin);
  const pathname = url.pathname;
  if (pathname === "/api/summary") return data.summary;
  if (pathname === "/api/models") return data.models;
  if (pathname === "/api/districts") {
    const query = (url.searchParams.get("q") || "").trim().toLowerCase();
    const limit = Math.min(500, Math.max(1, Number(url.searchParams.get("limit")) || 50));
    const items = data.districts.items.filter(row => !query ||
      [row.district_code, row.district_name, row.county_name].some(value =>
        String(value || "").toLowerCase().includes(query)));
    return { total: items.length, items: items.slice(0, limit) };
  }
  const match = pathname.match(/^\/api\/(districts|peers|scenario)\/(\d{2}-\d{4})$/);
  if (!match) throw new Error("Unknown dashboard request");
  const [, kind, code] = match;
  if (kind === "districts") {
    if (!data.profiles[code]) throw new Error("District not in the analysis snapshot");
    return data.profiles[code];
  }
  if (kind === "peers") {
    if (!data.peers[code]) throw new Error("District not in the 2025 eligible cohort");
    return data.peers[code];
  }
  const baseline = data.scenarios[code];
  if (!baseline) throw new Error(data.peers[code] ? "Need share or enrollment missing for this district" : "District not in the 2025 eligible cohort");
  const selected = url.searchParams.get("at_risk_weight");
  if (selected === null) return baseline;
  const weight = Number(selected);
  if (!Number.isFinite(weight) || weight < 0.47 || weight > 0.57) {
    throw new Error("At-risk weight must be between 0.47 and 0.57");
  }
  const proxy = baseline.observed_enrollment_2025 * baseline.spr_low_income_pct_2025 / 100;
  const base = baseline.base_amount_fy2026_ear;
  const baselineAmount = base * riskWeight(baseline.spr_low_income_pct_2025) * proxy;
  const chosenAmount = base * weight * proxy;
  return { ...baseline, chosen_weight: weight,
    scenario_component: roundLikePython(chosenAmount),
    difference: roundLikePython(chosenAmount - baselineAmount) };
};

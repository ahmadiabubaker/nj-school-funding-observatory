const $ = (selector) => document.querySelector(selector);
const escaped = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const number = (value, digits = 0) => value == null || Number.isNaN(Number(value)) ? "—" : Number(value).toLocaleString(undefined, {maximumFractionDigits: digits, minimumFractionDigits: digits});
const dollars = (value) => value == null ? "—" : "$" + number(value);
const label = (name) => ({training_mean:"Training mean",student_need_only:"Student need only",ridge:"Ridge regression",decision_tree:"Decision tree",random_forest:"Random forest",grade_pattern_reference:"Grade pattern reference",lagged_outcome_reference:"Prior outcome reference"})[name] || name;
let activeCode = new URLSearchParams(location.search).get("district") || "01-0010";

async function get(path) {
  if (window.njfoStaticGet) return window.njfoStaticGet(path);
  const response = await fetch(path);
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || `Request failed (${response.status})`);
  return response.json();
}

function trendSvg(history) {
  const rows = history.filter(d => d.weighted_math_rate != null);
  if (!rows.length) return "<p>No observed math rate is available.</p>";
  const width = 600, height = 260, left = 45, right = 18, top = 16, bottom = 32;
  const x = (year) => left + (year - 2019) / 6 * (width - left - right);
  const y = (rate) => height - bottom - rate / 100 * (height - top - bottom);
  const path = rows.map((row, i) => `${i ? "L" : "M"}${x(row.school_year)},${y(row.weighted_math_rate)}`).join(" ");
  const grid = [0,25,50,75,100].map(v => `<line x1="${left}" y1="${y(v)}" x2="${width-right}" y2="${y(v)}" stroke="#e1e8e6"/><text x="${left-8}" y="${y(v)+4}" text-anchor="end" font-size="11" fill="#6a7a80">${v}</text>`).join("");
  const years = [2019,2022,2023,2024,2025].map(v => `<text x="${x(v)}" y="${height-8}" text-anchor="middle" font-size="11" fill="#6a7a80">${v}</text>`).join("");
  const points = rows.map(row => `<circle cx="${x(row.school_year)}" cy="${y(row.weighted_math_rate)}" r="6" fill="#177761"><title>${row.school_year}: ${number(row.weighted_math_rate,1)}%</title></circle>`).join("");
  return `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Reported math rate by school year"><g>${grid}</g><path d="${path}" fill="none" stroke="#177761" stroke-width="3" stroke-linejoin="round"/>${points}${years}</svg>`;
}

function renderProfile(profile) {
  const current = profile.history.find(row => row.school_year === 2025);
  $("#district-header").innerHTML = `<div><p class="eyebrow">District profile · ${escaped(profile.county_name || "New Jersey")}</p><h2>${escaped(profile.district_name)}</h2><p>${escaped(profile.district_code)} · ${profile.latest_eligible ? "Verified regular operating district" : "Outside the 2025 modeled cohort"}</p></div><span class="section-tag">Reported data, not a quality ranking</span>`;
  const values = [
    ["2025 observed math rate", current?.weighted_math_rate == null ? "—" : number(current.weighted_math_rate,1)+"%", "Observed grades only"],
    ["2025 low-income share", current?.low_income_pct == null ? "—" : number(current.low_income_pct,1)+"%", "SPR measure"],
    ["2025 enrollment", number(current?.total_enrollment), "Fall district count"],
    ["Context model estimate", profile.model_estimate_2025 == null ? "—" : number(profile.model_estimate_2025,1)+"%", "Retrospective forest model"],
  ];
  $("#district-metrics").innerHTML = values.map(([title,value,note]) => `<div class="metric"><span>${escaped(title)}</span><strong>${escaped(value)}</strong><em>${escaped(note)}</em></div>`).join("");
  $("#trend-chart").innerHTML = trendSvg(profile.history);
  $("#resource-table").innerHTML = [
    ["Prior-year state aid per pupil", dollars(current?.aid_per_pupil_prior_year)],
    ["Prior-year audited spending per pupil", dollars(current?.spending_per_pupil_prior_year)],
    ["Students with disabilities", current?.disability_pct == null ? "—" : number(current.disability_pct,1)+"%"],
    ["English learners", current?.english_learner_pct == null ? "—" : number(current.english_learner_pct,1)+"%"],
    ["2025 observed-grade coverage", current?.observed_grade_share == null ? "—" : number(current.observed_grade_share*100,0)+"%"],
  ].map(([key,value]) => `<div class="resource-row"><span>${escaped(key)}</span><strong>${escaped(value)}</strong></div>`).join("");
}

async function renderPeers(code) {
  try {
    const data = await get(`/api/peers/${encodeURIComponent(code)}`);
    $("#peer-list").innerHTML = `<p class="note">Group ${data.cluster + 1}: ${number(data.cluster_profile.districts)} distinct districts across the study years. Median enrollment ${number(data.cluster_profile.median_enrollment)}; mean low-income share ${number(data.cluster_profile.mean_low_income_pct,1)}%.</p>` + data.members.slice(0,8).map(row => `<div class="peer"><a href="?district=${encodeURIComponent(row.district_code)}" data-code="${escaped(row.district_code)}">${escaped(row.district_name || row.district_code)}</a><span>${number(row.weighted_math_rate,1)}%</span></div>`).join("");
  } catch (error) { $("#peer-list").textContent = error.message; }
}

async function renderScenario(code, weight) {
  try {
    const suffix = weight == null ? "" : `?at_risk_weight=${weight}`;
    const data = await get(`/api/scenario/${encodeURIComponent(code)}${suffix}`);
    if (code !== activeCode) return null;
    $("#scenario-result").innerHTML = `<div class="resource-row"><span>FY2026 EAR elementary base</span><strong>${dollars(data.base_amount_fy2026_ear)}</strong></div><div class="resource-row"><span>SPR proxy at-risk students</span><strong>${number(data.proxy_at_risk_students,1)}</strong></div><div class="resource-row"><span>Weight from proxy share</span><strong>${number(data.recommended_weight_from_proxy_share,4)}</strong></div><div class="resource-row"><span>Baseline component</span><strong>${dollars(data.baseline_component)}</strong></div><div class="resource-row"><span>Chosen component</span><strong>${dollars(data.scenario_component)}</strong></div><p class="scenario-value ${data.difference >= 0 ? "positive" : "negative"}">${data.difference >= 0 ? "+" : "−"}${dollars(Math.abs(data.difference))}</p><p class="scenario-callout">${escaped(data.warning)}</p>`;
    return data;
  } catch (error) { if (code === activeCode) $("#scenario-result").textContent = error.message; return null; }
}

async function scenarioShell(code) {
  $("#scenario").innerHTML = `<label for="weight">Illustrative at-risk weight: <strong id="weight-value">loading</strong></label><div class="slider-row"><span>0.47</span><input id="weight" type="range" min="0.47" max="0.57" value="0.52" step="0.0001" disabled><span>0.57</span></div><div id="scenario-result" aria-live="polite"></div>`;
  $("#weight").addEventListener("input", e => { $("#weight-value").textContent = Number(e.target.value).toFixed(3); renderScenario(code,e.target.value); });
  const baseline = await renderScenario(code,null);
  if (!baseline || code !== activeCode) return;
  $("#weight").value = baseline.recommended_weight_from_proxy_share;
  $("#weight").disabled = false;
  $("#weight-value").textContent = Number(baseline.recommended_weight_from_proxy_share).toFixed(4);
}

async function selectDistrict(code) {
  activeCode = code;
  const profile = await get(`/api/districts/${encodeURIComponent(code)}`);
  renderProfile(profile);
  renderPeers(code);
  scenarioShell(code);
  history.replaceState(null,"",`?district=${encodeURIComponent(code)}`);
}

async function search() {
  const q = $("#district-search").value.trim();
  const result = await get(`/api/districts?q=${encodeURIComponent(q)}&limit=30`);
  $("#search-results").innerHTML = result.items.length ? result.items.map(item => `<button class="result" data-code="${escaped(item.district_code)}" type="button">${escaped(item.district_name || item.district_code)}<small>${escaped(item.county_name || "New Jersey")} · ${escaped(item.district_code)}</small></button>`).join("") : "<p>No matching modeled district. Try a different name or code.</p>";
}

async function renderModelTable() {
  const result = await get("/api/models");
  const test = result.metrics.filter(row => row.split === "test");
  $("#model-results").innerHTML = `<div class="table-scroll"><table><thead><tr><th>Model or reference</th><th>Districts</th><th>RMSE ↓</th><th>MAE ↓</th><th>R²</th></tr></thead><tbody>${test.map(row => `<tr class="${row.model === result.selected_model ? "selected-row" : ""}"><td>${escaped(label(row.model))}${row.model === result.selected_model ? " · selected" : ""}</td><td class="number">${number(row.n)}</td><td class="number">${number(row.rmse,2)}</td><td class="number">${number(row.mae,2)}</td><td class="number">${number(row.r2,3)}</td></tr>`).join("")}</tbody></table></div><p class="note">Errors are percentage points. The prior-outcome reference covers fewer districts and uses the last available math result; it is a different information setting.</p>`;
}

async function init() {
  try {
    const summary = await get("/api/summary");
    $("#stats").innerHTML = [[number(summary.districts_2025),"Eligible 2025 districts"],[number(summary.analysis_district_years),"District-year records"],[number(summary.eligible_district_years),"Eligible observations across five years"]].map(([value,title]) => `<div class="stat"><b>${value}</b><span>${title}</span></div>`).join("");
    await Promise.all([search(), renderModelTable(), selectDistrict(activeCode)]);
    $("#search-button").addEventListener("click", search);
    $("#district-search").addEventListener("keydown", e => { if (e.key === "Enter") search(); });
    $("#search-results").addEventListener("click", e => { const button = e.target.closest("[data-code]"); if (button) selectDistrict(button.dataset.code); });
    $("#peer-list").addEventListener("click", e => { const link = e.target.closest("[data-code]"); if (link) {e.preventDefault(); selectDistrict(link.dataset.code);} });
  } catch (error) {
    $("#district-header").textContent = `Could not load the local data: ${error.message}`;
  }
}
init();

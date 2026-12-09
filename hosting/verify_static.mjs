import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { runInNewContext } from "node:vm";

const json = await readFile("site/data/snapshot.json", "utf8");
const script = await readFile("site/static_api.js", "utf8");
const window = { location: { origin: "https://example.github.io" } };
const fetch = async () => ({ ok: true, json: async () => JSON.parse(json) });
runInNewContext(script, { window, fetch, URL, Number, Math, Error });
const get = window.njfoStaticGet;

const summary = await get("/api/summary");
assert.equal(summary.districts_2025, 452);
const search = await get("/api/districts?q=absecon&limit=30");
assert(search.items.some(row => row.district_code === "01-0010"));
const profile = await get("/api/districts/01-0010");
assert(profile.history.length > 1);
const peers = await get("/api/peers/01-0010");
assert(peers.members.length > 0);
const baseline = await get("/api/scenario/01-0010");
assert.equal(baseline.difference, 0);
const changed = await get("/api/scenario/01-0010?at_risk_weight=0.57");
assert.notEqual(changed.difference, 0);
await assert.rejects(get("/api/scenario/01-0010?at_risk_weight=0.80"));
assert.equal((await get("/api/models")).selected_model, "random_forest");
console.log("Static dashboard checks passed: summary, search, profile, peers, models, scenario.");

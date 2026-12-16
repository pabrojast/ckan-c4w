import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

const server = await createServer({root: new URL("../", import.meta.url).pathname,
  server: {middlewareMode: true, watch: null}, appType: "custom"});
after(() => server.close());
const {annualPoints, gridCell, indexArea} = await server.ssrLoadModule("/src/data/annual-area.ts");
const {filterRecords} = await server.ssrLoadModule("/src/data/filter.ts");

const source = {countries: ["Canada", "CAN"], years: [2020], grain: "month"};
const sites = {lon: [-79, -75, -79, null], lat: [45, 45, 45, 45], country: ["CAN", "Canada", "US", "CAN"]};
const rows = {site: [0, 1, 1, 1, 2, 3, 0], period: [202001, 202001, 202002, 202003, 202001, 202001, 202101],
  samples: [1000, 1, 2, 3, 100, 200, 300]};
const cells = [-79, -75].map(lon => gridCell(lon, 45));

test("area median uses all published site-period values at equal weight", () => {
  const index = indexArea(source, sites, {...rows, value: [2, 3, 9, 10, 100, 100, 100]});
  assert.deepEqual(annualPoints(index, cells), [[2020, 1006, 6]]);
  assert.deepEqual(annualPoints(index, cells.slice(1)), [[2020, 6, 9]]);
  assert.deepEqual(annualPoints(index, []), []);
});
test("reported results retain counts and never get a numeric median", () => {
  const index = indexArea({...source, countries: null}, sites, {...rows, result: rows.site.map(() => "<1")});
  assert.deepEqual(annualPoints(index, cells), [[2020, 1106, null]]);
});
test("grid IDs match the map at the edges and exclude unlocated records", () => {
  assert.equal(gridCell(-180, -90), 0);
  assert.equal(gridCell(180, 90), 16199);
  assert.equal(gridCell(-79.999, -32.001), gridCell(-79, -33));
  assert.equal(gridCell(null, 45), null);
  assert.equal(gridCell(0, -91), null);
});

test("a dashboard opened from the map intersects the area, country and period until the area is cleared", () => {
  const state = {country: "CAN", periodFrom: 202001, periodTo: 202012, selectedSite: null,
    dims: {}, bounds: null, explorerSites: new Set([0, 2])};
  assert.deepEqual(filterRecords(rows, sites, state, true), [0]);
  assert.deepEqual(filterRecords(rows, sites, {...state, explorerSites: null}, false), [0, 5]);
});

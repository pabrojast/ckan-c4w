import { coarsen } from "./periods";
import { median } from "./filter";
import type { Grain, ObservationSeries, Sites } from "./types";

export type AnnualPoint = [year: number, samples: number, median: number | null];
export type AnnualSource = {
  sitesUrl: string; seriesUrl: string; countries: string[] | null; grain: Grain; years: number[];
};
export type AreaRequest = {id: number; sources: AnnualSource[]; cells: number[]};
export type AreaReply = {id: number; points?: Record<string, AnnualPoint[]>};
type Bucket = {samples: number; values: number[]};
type CellYears = Map<number, Map<number, Bucket>>;

// Same 2-degree grid (including the polar and antimeridian edges) as data/explore.py.
export function gridCell(lon: number | null, lat: number | null): number | null {
  if (lon === null || lat === null || !(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) return null;
  return Math.min(89, Math.floor((lat + 90) / 2)) * 180 + Math.min(179, Math.floor((lon + 180) / 2));
}

function yearBucket(years: Map<number, Bucket>, year: number): Bucket {
  let bucket = years.get(year);
  if (!bucket) {
    bucket = {samples: 0, values: []};
    years.set(year, bucket);
  }
  return bucket;
}

export function indexArea(source: AnnualSource, sites: Sites, series: ObservationSeries): CellYears {
  const countries = source.countries && new Set(source.countries);
  const years = new Set(source.years);
  const siteCells = sites.lon.map((lon, i) => countries && !countries.has(sites.country[i] ?? "")
    ? null : gridCell(lon, sites.lat[i]));
  const indexed: CellYears = new Map();
  for (let i = 0; i < series.site.length; i++) {
    const cell = siteCells[series.site[i]];
    const year = coarsen(series.period[i], source.grain, "year");
    if (cell == null || !years.has(year)) continue;
    let byYear = indexed.get(cell);
    if (!byYear) {
      byYear = new Map();
      indexed.set(cell, byYear);
    }
    const bucket = yearBucket(byYear, year);
    bucket.samples += series.samples[i];
    if ("value" in series) bucket.values.push(series.value[i]);
  }
  return indexed;
}

export function annualPoints(indexed: CellYears, cells: number[]): AnnualPoint[] {
  const years = new Map<number, Bucket>();
  for (const cell of cells) {
    for (const [year, source] of indexed.get(cell) || []) {
      const target = yearBucket(years, year);
      target.samples += source.samples;
      for (const value of source.values) target.values.push(value);
    }
  }
  return Array.from(years, ([year, {samples, values}]): AnnualPoint =>
    [year, samples, values.length ? median(values.sort((a, b) => a - b)) : null]
  ).sort((a, b) => a[0] - b[0]);
}

import { AttributionControl, Map as WorldMap, Marker, NavigationControl, Popup } from "maplibre-gl";
import places from "./map/places-110m.json";
import { Chart } from "./charts/register";
import type { Meta, Sites } from "./data/types";
import type { Store } from "./state";

export function applyExplorerLink(meta: Meta, sites: Sites, store: Store): void {
  const search = new URLSearchParams(location.search);
  const parameter = meta.parameters.findIndex(p => p.key === search.get("measure"));
  if (parameter >= 0) store.setParam(parameter);
  const region = search.get("region");
  const areas = new Set(search.getAll("area").filter(raw => meta.countries.some(c => c.id === raw)));
  if (region && areas.size) {
    const selected = meta.countries.filter(c => areas.has(c.id) || c.id === region);
    sites.country = sites.country.map(raw => raw !== null && areas.has(raw) ? region : raw);
    meta.countries = [...meta.countries.filter(c => !selected.includes(c)),
      { id: region, count: selected.reduce((n, c) => n + c.count, 0) }];
    store.set({country: region});
  }
  const current = store.get();
  const factor = {day: 10000, month: 100, year: 1}[meta.dataset.grain];
  const lo = Number(search.get("from")), hi = Number(search.get("to"));
  const from = lo > 0 ? Math.max(current.periodFrom, lo * factor + (factor === 10000 ? 101 : factor === 100 ? 1 : 0)) : current.periodFrom;
  const to = hi > 0 ? Math.min(current.periodTo, hi * factor + (factor === 10000 ? 1231 : factor === 100 ? 12 : 0)) : current.periodTo;
  if (from <= to) store.set({periodFrom: from, periodTo: to});
}

type Cell = [number, number, number];
function observationMap(el: HTMLElement, locale: string): void {
  const cells: Cell[] = JSON.parse(el.dataset.cells!);
  const features = cells.map(([lon, lat, n]) => ({
    type: "Feature" as const, geometry: { type: "Point" as const, coordinates: [lon, lat] }, properties: { n },
  })).sort((a, b) => b.properties.n - a.properties.n);
  const xs = cells.map(c => c[0]), ys = cells.map(c => c[1]);
  const west = Math.min(...xs), east = Math.max(...xs), south = Math.min(...ys), north = Math.max(...ys);
  const map = new WorldMap({
    container: el, center: [12, 18], zoom: 0.65, minZoom: 0, maxZoom: 7,
    renderWorldCopies: false, cooperativeGestures: true, attributionControl: false,
    bounds: [[west - 2, Math.max(-84, south - 2)], [east + 2, Math.min(84, north + 2)]],
    fitBoundsOptions: {padding: 35, maxZoom: 5},
    style: {version: 8, sources: {
      land: {type: "geojson", data: el.dataset.land!, attribution: "Natural Earth"},
      cells: {type: "geojson", data: {type: "FeatureCollection", features}},
    }, layers: [
      {id: "water", type: "background", paint: {"background-color": "#dceff2"}},
      {id: "land", type: "fill", source: "land", paint: {"fill-color": "#fafaf3", "fill-outline-color": "#b6c8c2"}},
      {id: "observations", type: "circle", source: "cells", paint: {
        "circle-color": "#067569", "circle-opacity": 0.76, "circle-stroke-color": "#fcffff", "circle-stroke-width": 1,
        "circle-radius": ["interpolate", ["linear"], ["ln", ["+", 1, ["get", "n"]]], 0, 3, 5, 5, 10, 9, 16, 16],
      }},
    ]},
  });
  map.addControl(new NavigationControl({showCompass: false}), "top-right");
  map.addControl(new AttributionControl({compact: true}));
  // Self-hosted landmarks also give inland selections a geographic reference.
  const labels: Marker[] = [];
  function labelPlaces(): void {
    labels.splice(0).forEach(marker => marker.remove());
    if (map.getZoom() < 2) return;
    const occupied: {x: number; y: number}[] = [];
    for (const [name, lon, lat] of places as [string, number, number][]) {
      if (!map.getBounds().contains([lon, lat])) continue;
      const pos = map.project([lon, lat]);
      if (occupied.some(p => Math.abs(pos.x - p.x) < 105 && Math.abs(pos.y - p.y) < 33)) continue;
      const span = document.createElement("span");
      span.className = "ex-place";
      span.textContent = name;
      span.setAttribute("aria-hidden", "true");
      labels.push(new Marker({element: span, anchor: "bottom-left", offset: [3, -3]})
        .setLngLat([lon, lat]).addTo(map));
      occupied.push(pos);
      if (labels.length === 16) break;
    }
  }
  map.on("moveend", labelPlaces);
  map.on("load", () => { labelPlaces(); el.dataset.ready = "true"; });
  map.on("click", "observations", event => {
    const feature = event.features?.[0];
    if (!feature || feature.geometry.type !== "Point") return;
    const [lon, lat] = feature.geometry.coordinates;
    new Popup().setLngLat([lon, lat]).setText(
      el.dataset.count + " · " + Number(feature.properties.n).toLocaleString(locale) + " (" + lat + "°, " + lon + "°)",
    ).addTo(map);
  });
  map.on("mouseenter", "observations", () => {map.getCanvas().style.cursor = "pointer";});
  map.on("mouseleave", "observations", () => {map.getCanvas().style.cursor = "";});
  new ResizeObserver(() => map.resize()).observe(el);
}

type Line = {title: string; key: string; unit: string; reported: boolean; points: [number, number, number | null][]};
const colors = ["#006e67", "#b34c16", "#5749a3", "#00679b", "#9b3979", "#51551a"];
function comparison(el: HTMLElement): void {
  const lines: Line[] = JSON.parse(el.dataset.lines!);
  const numeric = lines.filter(l => !l.reported);
  if (!numeric.length) return;
  const wrap = el.querySelector<HTMLElement>(".ex-chart")!;
  wrap.hidden = false;
  const observed = numeric.flatMap(line => line.points.map(p => p[0]));
  const first = Math.min(...observed), last = Math.max(...observed);
  const years = Array.from({length: last - first + 1}, (_, i) => i + first);
  const chart = new Chart(wrap.querySelector("canvas")!, {
    type: "line", data: {labels: years, datasets: numeric.map((line, index) => {
      const byYear = new Map(line.points.map(([year,,v]) => [year, v]));
      return {label: line.title, data: years.map(year => byYear.get(year) ?? null), hidden: index >= 4,
        spanGaps: false, borderColor: colors[index % colors.length], backgroundColor: colors[index % colors.length],
        borderDash: index % 2 ? [6, 3] : [], pointRadius: 3, borderWidth: 2};
    })}, options: {responsive: true, maintainAspectRatio: false, animation: false,
      scales: {x: {ticks: {maxTicksLimit: 12}}, y: {title: {display: true, text: numeric[0].unit}}}},
  });
  const legend = document.createElement("div");
  legend.className = "ex-legend";
  numeric.forEach((line, i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = line.title;
    button.style.borderInlineStartColor = colors[i % colors.length];
    button.setAttribute("aria-pressed", String(chart.isDatasetVisible(i)));
    button.onclick = () => {
      chart.setDatasetVisibility(i, !chart.isDatasetVisible(i));
      button.setAttribute("aria-pressed", String(chart.isDatasetVisible(i)));
      chart.update();
    };
    legend.append(button);
  });
  wrap.after(legend);
}

export function mountExplorer(root: HTMLElement): void {
  const map = root.querySelector<HTMLElement>("[data-ex-map]");
  if (map) {
    try { observationMap(map, root.dataset.lang || "en"); }
    catch { map.textContent = map.dataset.error || ""; map.classList.add("ex-map-error"); }
  }
  root.querySelectorAll<HTMLElement>("[data-lines]").forEach(comparison);
  const share = root.querySelector<HTMLButtonElement>("[data-share]")!;
  if (navigator.clipboard) {
    share.hidden = false;
    share.onclick = async () => {
      try { await navigator.clipboard.writeText(location.href); share.textContent = share.dataset.copied!; }
      catch { window.prompt(share.textContent || "", location.href); }
    };
  }
  const form = root.querySelector("form")!;
  form.addEventListener("formdata", e => {
    for (const [key, value] of Array.from(e.formData.entries())) if (!value) e.formData.delete(key);
  });
}

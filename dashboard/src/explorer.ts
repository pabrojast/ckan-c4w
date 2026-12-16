import { AttributionControl, LngLat, Map as WorldMap, Marker, NavigationControl } from "maplibre-gl";
import { createI18n } from "./i18n";
import { el as element } from "./ui/dom";
import { searchSelect } from "./ui/search-select";
import places from "./map/places-110m.json";
import { mountAnnual, type MapArea } from "./annual-comparison";
import { gridCell } from "./data/annual-area";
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

  // The fragment carries the exact grid selection without sending a long list
  // of cell IDs through the server. A new screen size can change the viewport.
  const raw = new URLSearchParams(location.hash.slice(1)).get("cells");
  if (raw && /^\d{1,5}(,\d{1,5})*$/.test(raw)) {
    const cells = new Set(raw.split(",").map(Number));
    const explorerSites = new Set<number>();
    sites.lon.forEach((lon, i) => {
      const cell = gridCell(lon, sites.lat[i]);
      if (cell !== null && cells.has(cell)) explorerSites.add(i);
    });
    if (explorerSites.size) store.set({explorerSites});
  }
}

type CellSource = [slug: string, samples: number, measure: string];
type Cell = [lon: number, lat: number, measurements: number, sources: CellSource[], parameters: number[]];
type MapBounds = [[number, number], [number, number]];
const overviewOptions = {padding: 24, maxZoom: 5};
const maxZoom = 7;

function dashboardLink(base: string, cells: number[], measure: string): string {
  const url = new URL(base);
  if (measure) url.searchParams.set("measure", measure);
  url.hash = "cells=" + cells.join(",");
  return url.href;
}

// With a single world MapLibre normally zooms in to fill the longer axis.
// Allow margins instead, including zooms below zero on small screens.
function worldZoom(el: HTMLElement): number {
  const size = Math.min(el.clientWidth, el.clientHeight) - 2 * overviewOptions.padding;
  return Math.log2(Math.max(128, size) / 512);
}

function mountResultOrder(root: HTMLElement) {
  const list = root.querySelector<HTMLElement>("[data-result-list]")!;
  const select = root.querySelector<HTMLSelectElement>("select[name=sort]");
  const rows = Array.from(list.querySelectorAll<HTMLElement>("article"), node => ({
    node, slug: node.id.slice("dataset-".length), count: Number(node.dataset.measurements), rank: Number(node.dataset.nameRank),
  }));
  let area: Map<string, number> | null = null;

  function render() {
    if (!select) return;
    const count = (row: typeof rows[number]) => area ? area.get(row.slug) ?? 0 : row.count;
    rows.sort((a, b) => (select.value === "name" ? 0 : count(b) - count(a)) || a.rank - b.rank);
    rows.forEach(({node}, index) => {
      if (list.children[index] !== node) list.insertBefore(node, list.children[index]);
    });
  }
  function setOrder(url: URL) {
    if (select?.value === "name") url.searchParams.set("sort", "name");
    else url.searchParams.delete("sort");
    return url;
  }
  function updateChipLinks() {
    for (const link of root.querySelectorAll<HTMLAnchorElement>(".ex-chips a")) link.href = setOrder(new URL(link.href)).href;
  }
  select?.addEventListener("change", () => {
    render();
    history.replaceState(history.state, "", setOrder(new URL(location.href)));
    updateChipLinks();
  });
  if (select) window.addEventListener("popstate", () => {
    select.value = new URL(location.href).searchParams.get("sort") === "name" ? "name" : "";
    render();
    updateChipLinks();
  });
  return (counts: Map<string, number> | null) => { area = counts; render(); };
}

function filterMapResults(root: HTMLElement, map: WorldMap, cells: Cell[], bounds: MapBounds,
  locale: string, onVisibleCells: (visible: Set<number> | null, samples: Map<string, number>) => void): void {
  const heading = root.querySelector<HTMLElement>("[data-area-heading]")!;
  const fullHeading = heading.textContent!;
  const total = root.querySelector<HTMLElement>("[data-result-count]")!;
  const bar = root.querySelector<HTMLElement>("[data-map-bar]")!;
  const mapCount = bar.querySelector<HTMLElement>("[data-map-count]")!;
  const empty = root.querySelector<HTMLElement>("[data-map-empty]")!;
  const resetButtons = root.querySelectorAll<HTMLButtonElement>("[data-map-reset]");
  const rows = Array.from(root.querySelectorAll<HTMLElement>(".ex-results article"), article => {
    const dashboard = article.querySelector<HTMLAnchorElement>("[data-dashboard]");
    return {article, slug: article.id.slice("dataset-".length), dashboard, base: dashboard?.href,
      local: article.querySelector<HTMLElement>("[data-area-measurements]")};
  });
  const format = new Intl.NumberFormat(locale);
  let active = false;
  let pending = false;
  let overviewZoom = map.getZoom();
  let overviewBounds = map.getBounds();
  let lastView = new URL(location.href).searchParams.get("view");

  function render(visible: Set<number> | null): void {
    const samples = new Map<string, number>();
    const focus = new Map<string, {cells: number[]; measure: string; largest: number}>();
    for (const id of visible || []) {
      const [lon, lat, , sources] = cells[id];
      for (const [slug, count, measure] of sources) {
        samples.set(slug, (samples.get(slug) || 0) + count);
        const target = focus.get(slug) ?? {cells: [], measure, largest: 0};
        target.cells.push(gridCell(lon, lat)!);
        if (count > target.largest) {
          target.largest = count;
          target.measure = measure;
        }
        focus.set(slug, target);
      }
    }
    for (const {article, slug, local, dashboard, base} of rows) {
      article.hidden = active && !samples.has(slug);
      const target = focus.get(slug);
      if (dashboard && base) dashboard.href = target ? dashboardLink(base, target.cells, target.measure) : base;
      if (local) {
        local.hidden = !active;
        if (samples.has(slug)) local.querySelector("strong")!.textContent = format.format(samples.get(slug)!);
      }
    }
    const count = format.format(active ? samples.size : rows.length);
    if (mapCount.textContent !== count) mapCount.textContent = total.textContent = count;
    heading.textContent = active ? heading.dataset.areaHeading! : fullHeading;
    bar.hidden = !active;
    resetButtons.forEach(button => { button.hidden = !active; });
    empty.hidden = !active || samples.size > 0;
    onVisibleCells(visible, samples);

    const {lng, lat} = map.getCenter();
    const camera = [lng, lat, map.getZoom()];
    if (map.getBearing() || map.getPitch()) camera.push(map.getBearing(), map.getPitch());
    const view = active ? camera.map(n => Number(n.toFixed(6))).join(",") : null;
    const url = new URL(location.href);
    if (view !== url.searchParams.get("view")) {
      if (view) url.searchParams.set("view", view);
      else url.searchParams.delete("view");
      history.replaceState(history.state, "", url);
    }
    lastView = view;
  }

  function fitOverview(): void {
    map.jumpTo({...map.cameraForBounds(bounds, overviewOptions), bearing: 0, pitch: 0});
    overviewZoom = map.getZoom();
    overviewBounds = map.getBounds();
  }
  function reset(): void {
    active = pending = false;
    fitOverview();
    render(null);
  }
  resetButtons.forEach(button => button.addEventListener("click", () => {
    const focusTarget = bar.contains(button) ? map.getCanvas() : root.querySelector<HTMLElement>("#dataset-results")!;
    reset();
    focusTarget.focus({preventScroll: true});
  }));
  map.on("resize", () => {
    map.setMinZoom(worldZoom(map.getContainer()));
    if (!active) fitOverview();
  });
  map.on("moveend", event => {
    if (event.originalEvent) active = true;
    if (active) pending = true;
  });
  // Wait until tiles for the settled camera are drawn. A circle crossing a tile boundary can appear twice.
  map.on("idle", () => {
    if (!pending) return;
    pending = false;
    const visible = new Set(map.queryRenderedFeatures({layers: ["observations"]}).map(f => Number(f.properties.cell)));
    const area = map.getBounds();
    const coversOverview = area.getWest() <= overviewBounds.getWest() + 0.001
      && area.getEast() >= overviewBounds.getEast() - 0.001
      && area.getSouth() <= overviewBounds.getSouth() + 0.001
      && area.getNorth() >= overviewBounds.getNorth() - 0.001
      && !map.getBearing() && !map.getPitch();
    if (map.getZoom() <= overviewZoom + 0.01 && (coversOverview || visible.size === cells.length)) active = false;
    render(active ? visible : null);
  });

  function restore(view: string | null): void {
    const parts = view?.split(",") || [];
    const [lng, lat, zoom, bearing = 0, pitch = 0] = parts.map(Number);
    if ((parts.length === 3 || parts.length === 5) && parts.every(p => p.trim() && Number.isFinite(Number(p)))
      && Math.abs(lng) <= 180 && Math.abs(lat) <= 85.052 && zoom >= -2 && zoom <= map.getMaxZoom()
      && Math.abs(bearing) <= 180 && pitch >= 0 && pitch <= map.getMaxPitch()) {
      active = pending = true;
      map.jumpTo({center: [lng, lat], zoom, bearing, pitch});
    } else reset();
  }
  if (lastView !== null) restore(lastView);
  window.addEventListener("popstate", () => {
    const view = new URL(location.href).searchParams.get("view");
    if (view !== lastView) restore(view);
  });
}

function cellDetails(mapElement: HTMLElement, cell: Cell, names: string[], locale: string) {
  const [lon, lat, count, sources, parameters] = cell;
  const panel = element("div", {class: "ex-cell"});
  const number = new Intl.NumberFormat(locale);
  const total = element("strong", {class: "ex-cell-total"}, `${mapElement.dataset.measurementLabel} · ${number.format(count)}`);
  panel.append(element("p", {}, `${mapElement.dataset.center} · ${number.format(lat)}°, ${number.format(lon)}°`));
  const labels = parameters.map(i => names[i]).sort((a, b) => a.localeCompare(b, locale));
  if (labels.length <= 2) {
    panel.append(element("p", {}, `${mapElement.dataset.parameters} · ${labels.join(", ")}`));
  } else {
    const details = element("details");
    details.append(element("summary", {}, `${mapElement.dataset.parameters} (${labels.length}) · ${labels.slice(0, 2).join(", ")}…`),
      element("p", {}, labels.slice(2).join(", ")));
    panel.append(details);
  }
  const list = element("ul");
  panel.append(element("strong", {}, `${mapElement.dataset.sources} (${sources.length})`), list);
  for (const [slug, samples, measure] of sources) {
    const article = document.getElementById("dataset-" + slug);
    if (!article) continue;
    const item = element("li");
    const title = article.querySelector("h3")!.textContent!.trim();
    const link = element("a", {href: "#" + article.id}, title);
    item.append(link, element("span", {}, `${mapElement.dataset.measurementLabel} · ${number.format(samples)}`));
    const dashboard = article.querySelector<HTMLAnchorElement>("[data-dashboard]");
    if (dashboard) {
      const href = dashboardLink(dashboard.href, [gridCell(lon, lat)!], measure);
      item.append(element("a", {href}, dashboard.textContent!.trim()));
    }
    list.append(item);
  }
  return {total, panel};
}
function observationMap(root: HTMLElement, el: HTMLElement, locale: string,
  orderResults: (counts: Map<string, number> | null) => void, onArea?: (area: MapArea | null) => void): void {
  const cells: Cell[] = JSON.parse(el.dataset.cells!);
  const names: string[] = JSON.parse(el.dataset.names || "[]");
  const features = cells.map(([lon, lat, n], cell) => ({
    type: "Feature" as const, id: cell, geometry: { type: "Point" as const, coordinates: [lon, lat] }, properties: { n, cell },
  })).sort((a, b) => b.properties.n - a.properties.n);
  const xs = cells.map(c => c[0]), ys = cells.map(c => c[1]);
  const west = Math.min(...xs), east = Math.max(...xs), south = Math.min(...ys), north = Math.max(...ys);
  const bounds: MapBounds = [[Math.max(-180, west - 2), Math.max(-85, south - 2)],
    [Math.min(180, east + 2), Math.min(85, north + 2)]];
  const map = new WorldMap({
    container: el, minZoom: worldZoom(el), maxZoom,
    transformConstrain(center, zoom) {
      const lng = Math.max(-180, Math.min(180, center.lng));
      const lat = Math.max(-85.051, Math.min(85.051, center.lat));
      return {center: new LngLat(lng, lat), zoom: Math.min(maxZoom, Math.max(worldZoom(el), zoom))};
    },
    renderWorldCopies: false, cooperativeGestures: true, attributionControl: false,
    bounds, fitBoundsOptions: overviewOptions,
    style: {version: 8, sources: {
      land: {type: "geojson", data: el.dataset.land!, attribution: "Natural Earth"},
      cells: {type: "geojson", data: {type: "FeatureCollection", features}},
    }, layers: [
      {id: "water", type: "background", paint: {"background-color": "#dceff2"}},
      {id: "land", type: "fill", source: "land", paint: {"fill-color": "#fafaf3", "fill-outline-color": "#b6c8c2"}},
      {id: "observations", type: "circle", source: "cells", paint: {
        "circle-color": "#067569", "circle-opacity": 0.76, "circle-stroke-color": ["case", ["boolean", ["feature-state", "selected"], false], "#163d54", "#fcffff"],
        "circle-stroke-width": ["case", ["boolean", ["feature-state", "selected"], false], 3, 1],
        "circle-radius": ["interpolate", ["linear"], ["zoom"],
          0, ["interpolate", ["linear"], ["ln", ["+", 1, ["get", "n"]]], 0, 2, 5, 3, 10, 5, 16, 8],
          3, ["interpolate", ["linear"], ["ln", ["+", 1, ["get", "n"]]], 0, 3, 5, 5, 10, 9, 16, 16]],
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
  const sheet = element("section", {class: "ex-cell-sheet", "aria-label": el.dataset.sources!, tabindex: "-1"});
  sheet.hidden = true;
  el.after(sheet);
  let selected: number | null = null;
  function clearSelection(): void {
    if (selected !== null) map.removeFeatureState({source: "cells", id: selected}, "selected");
    selected = null;
    sheet.hidden = true;
    sheet.replaceChildren();
  }
  function dismissSheet(): void {
    clearSelection();
    map.getCanvas().focus({preventScroll: true});
  }
  sheet.addEventListener("keydown", event => { if (event.key === "Escape") dismissSheet(); });
  function positionSheet(): void {
    if (selected === null) return;
    const [lon, lat] = cells[selected];
    sheet.classList.toggle("ex-cell-sheet--right", map.project([lon, lat]).x < el.clientWidth / 2);
  }
  function showCell(index: number): void {
    clearSelection();
    selected = index;
    const cell = cells[index];
    map.setFeatureState({source: "cells", id: index}, {selected: true});
    const {total, panel} = cellDetails(el, cell, names, locale);
    const close = element("button", {type: "button", "aria-label": el.dataset.close!, title: el.dataset.close!}, "×");
    close.onclick = dismissSheet;
    sheet.replaceChildren(close, total, panel);
    sheet.hidden = false;
    positionSheet();
    sheet.focus({preventScroll: true});
    sheet.scrollIntoView({block: "nearest"});
  }
  map.on("click", event => {
    const feature = map.queryRenderedFeatures(event.point, {layers: ["observations"]})[0];
    if (feature) showCell(feature.properties.cell);
    else clearSelection();
  });
  map.on("moveend", positionSheet);
  map.on("mouseenter", "observations", () => {map.getCanvas().style.cursor = "pointer";});
  map.on("mouseleave", "observations", () => {map.getCanvas().style.cursor = "";});
  filterMapResults(root, map, cells, bounds, locale, (visible, samples) => {
    orderResults(visible ? samples : null);
    onArea?.(visible ? {cells: Array.from(visible, i => gridCell(cells[i][0], cells[i][1])!), slugs: new Set(samples.keys())} : null);
    if (selected !== null && (!visible || !visible.has(selected))) {
      clearSelection();
    }
  });
  new ResizeObserver(() => map.resize()).observe(el);
}

export function mountExplorer(root: HTMLElement): void {
  const i18n = createI18n(root.dataset.lang);
  const panel = root.querySelector<HTMLDetailsElement>(".ex-filter-panel")!;
  function openFilters() { panel.open = true; }
  if (location.hash === "#explorer-filters") openFilters();
  root.querySelector('a[href="#explorer-filters"]')?.addEventListener("click", openFilters);
  const country = root.querySelector<HTMLSelectElement>("select[name=country]")!;
  const parameter = root.querySelector<HTMLSelectElement>("select[name=parameter]")!;
  const options = Array.from(parameter.options, option => ({
    option, countries: JSON.parse(option.dataset.countries || "[]") as string[],
  }));
  searchSelect(country, i18n);
  const picker = searchSelect(parameter, i18n);
  const notice = root.querySelector<HTMLElement>("[data-reset-notice]")!;
  function updateParameters(): void {
    const selected = parameter.value;
    picker.clear(true);
    picker.clearOptions();
    for (const {option, countries} of options) {
      const available = !option.value || !country.value || countries.includes(country.value);
      option.disabled = option.hidden = !available;
      if (available) picker.addOption({value: option.value, text: option.text, $option: option});
    }
    const keep = Object.hasOwn(picker.options, selected);
    picker.setValue(keep ? selected : "", true);
    notice.textContent = selected && !keep ? notice.dataset.resetNotice! : "";
  }
  country.addEventListener("change", updateParameters);
  parameter.addEventListener("change", () => { notice.textContent = ""; });
  updateParameters();
  const locale = root.dataset.lang || "en";
  const annual = root.querySelector<HTMLElement>("[data-annual]");
  const updateAnnual = annual ? mountAnnual(annual, locale) : undefined;
  const orderResults = mountResultOrder(root);
  const map = root.querySelector<HTMLElement>("[data-ex-map]");
  if (map) {
    try { observationMap(root, map, locale, orderResults, updateAnnual); }
    catch { map.textContent = map.dataset.error || ""; map.classList.add("ex-map-error"); }
  }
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

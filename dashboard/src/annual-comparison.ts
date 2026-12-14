import { Chart } from "./charts/register";
import type { AnnualPoint, AnnualSource, AreaReply, AreaRequest } from "./data/annual-area";
import { el } from "./ui/dom";
import { escapeCsv, slug } from "./util/format";

type Line = Omit<AnnualSource, "years"> & {
  title: string; slug: string; key: string; unit: string; reported: boolean; points: AnnualPoint[];
};
export type MapArea = {cells: number[]; slugs: Set<string>};
const colors = ["#006e67", "#b34c16", "#5749a3", "#00679b", "#9b3979", "#51551a"];

function seriesGroup(section: HTMLElement, locale: string, reported: string, samplesLabel: string) {
  const original: Line[] = JSON.parse(section.dataset.lines!);
  const table = section.querySelector("tbody")!;
  const wrap = section.querySelector<HTMLElement>(".ex-chart")!;
  const canvas = wrap.querySelector("canvas")!;
  const legend = section.querySelector<HTMLElement>(".ex-legend")!;
  const choices = new Map<string, boolean>();
  const count = new Intl.NumberFormat(locale);
  const value = new Intl.NumberFormat(locale, {maximumSignificantDigits: 5});
  let chart: Chart<"line" | "bar", (number | null)[], number> | null = null;
  function render(lines: Line[], samples: boolean) {
    chart?.destroy();
    chart = null;
    const rows = document.createDocumentFragment();
    for (const line of lines) {
      for (const [year, n, median] of line.points) {
        const row = el("tr");
        row.append(...[line.title, String(year), count.format(n), median === null ? reported :
          (value.format(median) + " " + line.unit).trim()].map(text => el("td", {}, text)));
        rows.append(row);
      }
    }
    table.replaceChildren(rows);
    section.hidden = !lines.length;
    const plotted = lines.filter(line => samples || !line.reported);
    wrap.hidden = legend.hidden = !plotted.length;
    legend.replaceChildren();
    if (!plotted.length) return;
    const observed = plotted.flatMap(line => line.points.map(p => p[0]));
    const first = Math.min(...observed), last = Math.max(...observed);
    const years = Array.from({length: last - first + 1}, (_, i) => first + i);
    const sets = plotted.map((line, i) => {
      const byYear = new Map(line.points.map(([year, n, v]) => [year, samples ? n : v]));
      const color = colors[original.findIndex(l => l.seriesUrl === line.seriesUrl) % colors.length];
      return {label: line.title, data: years.map(y => byYear.get(y) ?? null),
        hidden: !(choices.get(line.seriesUrl) ?? (i < 4)), spanGaps: false, borderColor: color, backgroundColor: color,
        borderDash: i % 2 ? [6, 3] : [], pointRadius: 3, borderWidth: 2, maxBarThickness: 40};
    });
    chart = new Chart(canvas, {type: samples ? "bar" : "line", data: {labels: years, datasets: sets},
      options: {responsive: true, maintainAspectRatio: false, animation: false, locale,
        scales: {x: {ticks: {maxTicksLimit: 12, maxRotation: 0}}, y: {beginAtZero: samples, ticks: samples ? {precision: 0} : {},
          title: {display: true, text: samples ? samplesLabel : plotted[0].unit}}}}});
    plotted.forEach((line, i) => {
      const button = el("button", {type: "button", "aria-pressed": String(chart!.isDatasetVisible(i))}, line.title);
      button.style.borderInlineStartColor = sets[i].borderColor;
      button.onclick = () => {
        const show = !chart!.isDatasetVisible(i);
        choices.set(line.seriesUrl, show);
        chart!.setDatasetVisibility(i, show);
        button.setAttribute("aria-pressed", String(show));
        chart!.update();
      };
      legend.append(button);
    });
  }
  return {original, render};
}

function downloadAnnual(lines: Line[], area: MapArea | null): void {
  const url = new URL(location.href);
  const selection = url.searchParams.get("parameter") || "";
  // A shared map camera can display a different extent on a smaller screen.
  const centers = area?.cells.map(cell => `(${(cell % 180) * 2 - 179} ${Math.floor(cell / 180) * 2 - 89})`).join("; ") || "";
  const rows = ["dataset,source,parameter,series,source_grain,year,measurements,annual_median,unit,result_type,country,scope,visible_cell_centers_lon_lat,view_url"];
  for (const line of lines) {
    for (const [year, n, v] of line.points) {
      const row = [line.slug, line.title, selection, line.key, line.grain, year, n, v ?? "", line.unit,
        line.reported ? "reported_range_or_limit" : "numeric", url.searchParams.get("country") || "",
        area ? "visible_map_cells" : "all_filtered_data", centers, url.href];
      rows.push(row.map(field => typeof field === "number" ? String(field) :
        escapeCsv(/^\s*[=+@-]/.test(field) ? "'" + field : field)).join(","));
    }
  }
  const file = URL.createObjectURL(new Blob(["\uFEFF" + rows.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"}));
  const link = el("a", {href: file, download: `c4w-${slug(selection)}-${area ? "area" : "annual"}.csv`});
  link.click();
  setTimeout(() => URL.revokeObjectURL(file), 1000);
}

export function mountAnnual(panel: HTMLElement, locale: string): (area: MapArea | null) => void {
  const heading = panel.querySelector<HTMLElement>("[data-area-title]")!;
  const title = heading.textContent!;
  const tools = panel.querySelector<HTMLElement>(".ex-annual-tools")!;
  const metric = panel.querySelector<HTMLSelectElement>("[data-annual-metric]")!;
  const csv = panel.querySelector<HTMLButtonElement>("[data-annual-csv]")!;
  const retry = panel.querySelector<HTMLButtonElement>("[data-annual-retry]")!;
  const status = panel.querySelector<HTMLElement>("[data-annual-status]")!;
  const content = panel.querySelector<HTMLElement>("[data-annual-groups]")!;
  const groups = Array.from(content.querySelectorAll<HTMLElement>("[data-lines]"),
    section => seriesGroup(section, locale, panel.dataset.annualReported!, panel.dataset.annualCount!));
  const lines = groups.flatMap(group => group.original);
  let area: MapArea | null = null;
  let key = "";
  let worker: Worker | null = null;
  let revision = 0;
  let display = lines;

  function show(current: Line[]): void {
    display = current;
    content.hidden = !display.length;
    metric.disabled = csv.disabled = !display.length;
    retry.hidden = true;
    status.textContent = display.length ? "" : panel.dataset.annualEmpty!;
    for (const group of groups) group.render(current.filter(line => line.grain === group.original[0].grain), metric.value === "samples");
  }
  function error(): void {
    status.textContent = panel.dataset.annualError!;
    retry.hidden = false;
  }
  function update(next: MapArea | null, force = false): void {
    const nextKey = next ? next.cells.sort((a, b) => a - b).join(",") : "all";
    if (key === nextKey && !force) return;
    key = nextKey;
    area = next;
    const id = ++revision;
    heading.textContent = area ? heading.dataset.areaTitle! : title;
    const relevant = next ? lines.filter(line => next.slugs.has(line.slug)) : [];
    if (!next || !relevant.length) {
      worker?.postMessage({id, sources: [], cells: []} satisfies AreaRequest);
      show(next ? [] : lines);
      return;
    }
    display = [];
    metric.disabled = csv.disabled = true;
    content.hidden = retry.hidden = true;
    status.textContent = panel.dataset.annualLoading!;
    try {
      if (!worker) {
        worker = new Worker(new URL("./data/annual-worker.ts", import.meta.url), {type: "module"});
        worker.onmessage = ({data}: MessageEvent<AreaReply>) => {
          if (data.id !== revision || !area || !area.cells.length) return;
          if (!data.points) { error(); return; }
          show(lines.flatMap(line => {
            const points = data.points![line.seriesUrl];
            return points?.length ? [{...line, points}] : [];
          }));
        };
        worker.onerror = () => {
          worker?.terminate();
          worker = null;
          if (area?.cells.length) error();
        };
      }
      const sources = relevant.map(({sitesUrl, seriesUrl, countries, grain, points}) =>
        ({sitesUrl, seriesUrl, countries, grain, years: points.map(p => p[0])}));
      worker.postMessage({id, sources, cells: next.cells} satisfies AreaRequest);
    } catch { error(); }
  }
  if (lines.every(line => line.reported)) {
    metric.value = "samples";
    metric.options[0].disabled = true;
  }
  metric.onchange = () => show(display);
  csv.onclick = () => downloadAnnual(display, area);
  retry.onclick = () => update(area, true);
  tools.hidden = false;
  csv.hidden = false;
  update(null);
  return update;
}

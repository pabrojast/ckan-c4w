import type { Grain, ReportedSeries, Sites } from "../data/types";
import { formatPeriod } from "../data/periods";
import type { I18n } from "../i18n";
import { el } from "./dom";
import { formatCount } from "../util/format";

/** Limits and intervals share the filters and export with numeric measurements. */
export function bindReported(root: HTMLElement, sites: Sites, grain: Grain, {t, locale}: I18n) {
  const panel = el("section", {class: "c4w-dash__reported", "data-role": "reported"});
  panel.hidden = true;
  root.querySelector(".c4w-dash__workspace")!.before(panel);
  const table = el("table");
  const caption = table.createCaption();
  const header = table.createTHead().insertRow();
  for (const label of [t("filter.period"), t("filter.site"), t("reported.result"), t("stat.samples")]) {
    header.append(el("th", {scope: "col"}, label));
  }
  const body = table.createTBody();
  const prev = el("button", {type: "button"}, t("reported.previous"));
  const next = el("button", {type: "button"}, t("reported.next"));
  const status = el("span", {"aria-live": "polite"});
  const nav = el("div", {class: "c4w-dash__reported-pages"});
  nav.append(prev, status, next);
  panel.append(el("h3", {}, t("reported.title")), el("p", {}, t("reported.note")), table, nav);

  return (series: ReportedSeries, records: number[], label: string, unit: string) => {
    let start = 0;
    const pageSize = 25;
    function page() {
      body.replaceChildren();
      for (const i of records.slice(start, start + pageSize)) {
        const row = body.insertRow();
        const site = series.site[i];
        for (const value of [formatPeriod(series.period[i], grain, locale), sites.name[site] || sites.id[site],
          [series.result[i], unit].filter(Boolean).join(" "), formatCount(series.samples[i], locale)]) {
          row.insertCell().textContent = value;
        }
      }
      prev.disabled = start === 0;
      next.disabled = start + pageSize >= records.length;
      nav.hidden = records.length <= pageSize;
      status.textContent = t("filter.siteRange", {first: start + 1, last: Math.min(start + pageSize, records.length), total: records.length});
    }
    caption.textContent = records.length ? label : t("chart.empty");
    prev.onclick = () => { start -= pageSize; page(); };
    next.onclick = () => { start += pageSize; page(); };
    page();
  };
}

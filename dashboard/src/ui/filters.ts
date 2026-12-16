import type { Meta, Sites } from "../data/types";
import { inputToPeriod, periodToInput } from "../data/periods";
import type { I18n } from "../i18n";
import type { Store } from "../state";
import { formatCount } from "../util/format";
import { searchSelect } from "./search-select";
import { el, role } from "./dom";

const INPUT_TYPE = { year: "number", month: "month", day: "date" } as const;

/** Construye los selectores y devuelve una función que los resincroniza con el
 *  estado. Se llama en cada render para que los controles reflejen cambios que
 *  vienen del mapa o de los gráficos, no sólo del propio control. */
export function bindFilters(root: HTMLElement, meta: Meta, sites: Sites, store: Store, i18n: I18n): () => void {
  const { locale, t } = i18n;
  const grain = meta.dataset.grain;
  const paramSelect = role<HTMLSelectElement>(root, "parameter");
  const countryField = role(root, "country-field");
  const countrySelect = role<HTMLSelectElement>(root, "country");
  const dimsHost = role(root, "dimensions");
  const fromInput = role<HTMLInputElement>(root, "period-from");
  const toInput = role<HTMLInputElement>(root, "period-to");
  if (store.get().explorerSites) {
    const chip = el("div", {class: "c4w-dash__chip", "data-role": "explorer-area"}, t("filter.explorerArea"));
    const clear = el("button", {type: "button", "aria-label": t("filter.clearArea"), title: t("filter.clearArea")}, "×");
    chip.append(clear);
    dimsHost.before(chip);
    clear.addEventListener("click", () => {
      store.set({explorerSites: null, selectedSite: null, bounds: null});
      paramPicker.focus();
    });
    const unsubscribe = store.subscribe(() => {
      if (store.get().explorerSites) return;
      unsubscribe();
      chip.remove();
      const url = new URL(location.href);
      if (url.hash.startsWith("#cells=")) {
        url.hash = "";
        history.replaceState(history.state, "", url);
      }
    });
  }

  // ---- parámetro: agrupado por familia cuando el dataset la declara -------
  const hasFamilies = meta.parameters.some((p) => p.family);
  const groups = new Map<string, { index: number; label: string }[]>();
  meta.parameters.forEach((p, index) => {
    const family = hasFamilies ? p.family || "—" : "";
    const list = groups.get(family) ?? [];
    list.push({ index, label: p.label });
    groups.set(family, list);
  });
  paramSelect.textContent = "";
  const sortedGroups = [...groups].sort((a, b) => a[0].localeCompare(b[0], locale));
  for (const [family, items] of sortedGroups) {
    const host = hasFamilies ? el("optgroup", { label: family }) : paramSelect;
    for (const item of items.sort((a, b) => a.label.localeCompare(b.label, locale))) {
      const records = meta.parameters[item.index].records;
      host.append(el("option", { value: String(item.index) }, `${item.label} (${formatCount(records, locale)})`));
    }
    if (host !== paramSelect) paramSelect.append(host);
  }

  // ---- país: sólo si el bundle trae países ---------------------------------
  const hasCountries = meta.countries.length > 0;
  countryField.hidden = !hasCountries;
  if (hasCountries) {
    countrySelect.textContent = "";
    countrySelect.append(el("option", { value: "" }, t("filter.all")));
    const sorted = [...meta.countries].sort((a, b) =>
      i18n.countryName(a.id).localeCompare(i18n.countryName(b.id), locale),
    );
    for (const c of sorted) {
      countrySelect.append(
        el("option", { value: c.id }, `${i18n.countryName(c.id)} (${formatCount(c.count, locale)})`),
      );
    }
  }

  // ---- dimensiones categóricas: un select por cada una ---------------------
  const paramPicker = searchSelect(paramSelect, i18n);
  const countryPicker = hasCountries ? searchSelect(countrySelect, i18n) : null;
  const dimPickers = new Map<string, typeof paramPicker>();
  dimsHost.textContent = "";
  for (const dim of meta.dimensions) {
    if (!sites.dims[dim.key]) continue;
    const field = el("div", { class: "c4w-dash__field" });
    const select = el("select", { "data-dimension": dim.key });
    select.append(el("option", { value: "" }, t("filter.all")));
    for (const v of dim.values) {
      select.append(el("option", { value: String(v.id) }, `${v.label} (${formatCount(v.count, locale)})`));
    }
    field.append(el("label", {}, dim.label), select);
    dimsHost.append(field);
    dimPickers.set(dim.key, searchSelect(select, i18n));
    select.addEventListener("change", () => {
      const dims = { ...store.get().dims, [dim.key]: select.value === "" ? null : Number(select.value) };
      store.set({ dims, selectedSite: null, bounds: null });
    });
  }

  // ---- periodo: el tipo del input sigue al grano del dataset ---------------
  fromInput.type = INPUT_TYPE[grain];
  toInput.type = INPUT_TYPE[grain];
  if (grain === "year") {
    fromInput.step = "1";
    toInput.step = "1";
    fromInput.inputMode = "numeric";
    toInput.inputMode = "numeric";
  }

  paramSelect.addEventListener("change", () => {
    store.setParam(Number(paramSelect.value));
  });
  countrySelect.addEventListener("change", () => {
    store.set({ country: countrySelect.value || null, selectedSite: null, bounds: null, explorerSites: null });
  });
  fromInput.addEventListener("change", () => {
    const value = inputToPeriod(fromInput.value, grain);
    if (value == null) return;
    const { periodTo } = store.get();
    store.set({ periodFrom: value, periodTo: value > periodTo ? value : periodTo });
  });
  toInput.addEventListener("change", () => {
    const value = inputToPeriod(toInput.value, grain);
    if (value == null) return;
    const { periodFrom } = store.get();
    store.set({ periodTo: value, periodFrom: value < periodFrom ? value : periodFrom });
  });

  return function sync(): void {
    const state = store.get();
    const param = meta.parameters[state.param];
    if (paramPicker.getValue() !== String(state.param)) paramPicker.setValue(String(state.param), true);
    const country = state.country ?? "";
    if (countryPicker && countryPicker.getValue() !== country) countryPicker.setValue(country, true);
    for (const [key, picker] of dimPickers) {
      const v = state.dims[key];
      const value = v == null ? "" : String(v);
      if (picker.getValue() !== value) picker.setValue(value, true);
    }
    // Los límites siguen al parámetro: cada uno cubre un periodo distinto y
    // dejar el rango global permitiría pedir periodos sin ningún dato.
    const lo = periodToInput(param.minPeriod, grain);
    const hi = periodToInput(param.maxPeriod, grain);
    fromInput.min = lo;
    fromInput.max = hi;
    toInput.min = lo;
    toInput.max = hi;
    fromInput.value = periodToInput(state.periodFrom, grain);
    toInput.value = periodToInput(state.periodTo, grain);
  };
}

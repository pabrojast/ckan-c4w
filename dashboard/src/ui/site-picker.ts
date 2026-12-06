import type { Sites } from "../data/types";
import type { I18n } from "../i18n";
import { el, role } from "./dom";

const PAGE_SIZE = 40;

export function bindSitePicker(root: HTMLElement, sites: Sites, i18n: I18n, choose: (site: number | null) => void) {
  const { t, locale } = i18n;
  const menu = role<HTMLDetailsElement>(root, "site-picker");
  const summary = menu.querySelector("summary")!;
  const value = role(menu, "site-value");
  const search = role<HTMLInputElement>(menu, "site-search");
  const list = role(menu, "site-options");
  const range = role(menu, "site-range");
  const previous = role<HTMLButtonElement>(menu, "site-prev");
  const next = role<HTMLButtonElement>(menu, "site-next");
  const all = role<HTMLButtonElement>(menu, "site-all");
  const normalize = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase(locale).trim();
  const names = sites.id.map((id, i) => sites.name[i]?.trim() || id);
  const duplicates = new Set<string>();
  const seen = new Set<string>();
  for (const name of names) {
    if (seen.has(name)) duplicates.add(name);
    seen.add(name);
  }
  const labels = names.map((name, i) => duplicates.has(name) && name !== sites.id[i] ? `${name} · ${sites.id[i]}` : name);
  const collator = new Intl.Collator(locale, {numeric: true, sensitivity: "base"});
  const entries = labels.map((label, site) => ({site, label, key: normalize(label + " " + sites.id[site])}))
    .sort((a, b) => collator.compare(a.label, b.label) || a.site - b.site);
  let available = new Set<number>();
  let selected: number | null = null;
  let offset = 0;

  function renderMenu() {
    const query = normalize(search.value);
    const matches = entries.filter(item => available.has(item.site) && item.key.includes(query));
    const end = Math.min(offset + PAGE_SIZE, matches.length);
    const buttons = matches.slice(offset, end).map(item => {
      const button = el("button", {type: "button", "data-site": String(item.site),
        "aria-pressed": String(selected === item.site)}, item.label);
      return button;
    });
    list.replaceChildren(...buttons);
    list.scrollTop = 0;
    previous.disabled = offset === 0;
    next.disabled = end >= matches.length;
    previous.hidden = next.hidden = matches.length <= PAGE_SIZE;
    range.textContent = matches.length ? t("filter.siteRange", {
      first: (offset + 1).toLocaleString(locale), last: end.toLocaleString(locale), total: matches.length.toLocaleString(locale),
    }) : t("filter.noSites");
  }

  function commit(site: number | null) {
    menu.open = false;
    summary.focus({preventScroll: true});
    choose(site);
  }
  menu.addEventListener("toggle", () => {
    if (menu.open) {
      search.value = "";
      offset = 0;
      renderMenu();
      search.focus({preventScroll: true});
    }
  });
  menu.addEventListener("focusout", e => {
    if (e.relatedTarget instanceof Node && !menu.contains(e.relatedTarget)) menu.open = false;
  });
  menu.addEventListener("keydown", e => {
    if (e.key === "Escape" && menu.open) {
      e.preventDefault();
      e.stopPropagation();
      menu.open = false;
      summary.focus();
    }
  });
  search.addEventListener("input", () => { offset = 0; renderMenu(); });
  search.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "Enter") {
      e.preventDefault();
      list.querySelector("button")?.focus();
    }
  });
  list.addEventListener("click", e => {
    const button = e.target instanceof Element && e.target.closest<HTMLButtonElement>("button[data-site]");
    if (button) commit(Number(button.dataset.site));
  });
  previous.addEventListener("click", () => { offset -= PAGE_SIZE; renderMenu(); list.querySelector("button")?.focus(); });
  next.addEventListener("click", () => { offset += PAGE_SIZE; renderMenu(); list.querySelector("button")?.focus(); });
  all.addEventListener("click", () => commit(null));

  return {
    label: (site: number) => labels[site],
    sync(site: number | null, eligible?: Set<number>) {
      const changed = site !== selected;
      selected = site;
      if (eligible) { available = eligible; offset = 0; }
      value.textContent = site === null ? t("filter.allSites") : labels[site];
      all.setAttribute("aria-pressed", String(site === null));
      if (menu.open && (eligible || changed)) renderMenu();
    },
  };
}

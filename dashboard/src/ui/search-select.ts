import TomSelect from "tom-select/base";
import type { I18n } from "../i18n";
import { el } from "./dom";

let nextId = 0;

export function searchSelect(select: HTMLSelectElement, i18n: I18n) {
  const label = select.parentElement!.querySelector("label")!;
  select.id ||= `c4w-search-select-${++nextId}`;
  label.htmlFor = select.id;
  const picker = new TomSelect(select, {
    allowEmptyOption: true,
    create: false,
    hidePlaceholder: false,
    maxOptions: null,
    // All options are local. A pending search could reopen the previous field after selection.
    refreshThrottle: 0,
    searchField: ["text", "value"],
    placeholder: i18n.t("filter.typeToSearch"),
    wrapperClass: "ts-wrapper c4w-search-select",
    onDelete: () => false,
    render: {
      no_results: () => el("div", {class: "no-results", role: "status"}, i18n.t("filter.noOptions")),
    },
  });
  picker.control_input.setAttribute("aria-autocomplete", "list");
  // The native select remains the submitted value. Its editable counterpart owns focus.
  select.hidden = true;
  return picker;
}

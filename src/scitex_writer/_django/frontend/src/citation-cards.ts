/**
 * Citation card markup for the Cite panel (pure functions, no state).
 *
 *   • manuscriptCardHtml — an entry already in 00_shared/bib_files/*.bib
 *   • libraryCardHtml    — a Scholar paper ("scholar": saved to this
 *     project, not yet in the bibliography; "library": any paper in the
 *     user's Scholar library, with a + to add without citing)
 *
 * Every card is clickable (click = cite at the cursor).
 */
import type { BibEntry, ScholarLibraryEntry } from "./api";
import { citationText } from "./citations-i18n";

const clickable = (): string => `title="${escapeAttr(citationText("use"))}" style="cursor:pointer"`;

/** "Jane Doe, Karl Müller, … · 2020 · Window Sill Letters": what is known, no more. */
function subline(names: string[], year: unknown, venue: string): string {
  const people = names.slice(0, 3).join(", ") + (names.length > 3 ? ", …" : "");
  return [people, String(year ?? ""), venue].filter(Boolean).map(escapeHtml).join(" · ");
}

export function manuscriptCardHtml(e: BibEntry, isSelected: boolean): string {
  const s = e.scholar;
  const title = s?.title || e.title || e.citation_key;
  const authors = s?.authors?.length ? s.authors : (e.authors ?? []);
  const venue = s?.short_journal || s?.journal || e.venue || "";
  const oa = s?.is_open_access
    ? `<span class="badge badge-oa" title="${citationText("openAccess")}">OA</span>`
    : "";
  const ifBadge =
    s?.impact_factor != null
      ? `<span class="badge badge-if" title="${citationText("impact")}">IF ${Number(s.impact_factor).toFixed(1)}</span>`
      : "";
  const citesBadge =
    s?.citation_count != null
      ? `<span class="badge badge-cites" title="${citationText("cited")}">${s.citation_count}×</span>`
      : "";
  return `
    <div class="citation-card ${isSelected ? "selected" : ""}"
         draggable="true" ${clickable()}
         data-kind="manuscript"
         data-citation-key="${escapeAttr(e.citation_key)}">
      <div class="citation-card-head">
        <div class="citation-title">${escapeHtml(title)}</div>
        <div class="citation-badges">${oa}${ifBadge}${citesBadge}</div>
      </div>
      <div class="citation-sub">${subline(authors, s?.year ?? e.year, venue)}</div>
      ${s?.abstract ? `<div class="citation-abstract">${escapeHtml(s.abstract)}</div>` : ""}
    </div>
  `;
}

export function libraryCardHtml(
  e: ScholarLibraryEntry,
  kind: "library" | "scholar",
): string {
  const addBtn =
    kind === "library"
      ? `<button class="btn btn-icon btn-sm citation-add-btn" title="${citationText("add")}">
          <i class="fas fa-plus"></i>
        </button>`
      : "";
  return `
    <div class="citation-card citation-card--library"
         data-kind="${kind}" ${clickable()}
         data-paper-id="${escapeAttr(e.paper_id)}"
         ${e.doi ? `data-doi="${escapeAttr(e.doi)}"` : ""}>
      <div class="citation-card-head">
        <div class="citation-title">${escapeHtml(e.title || citationText("noTitle"))}</div>
        ${addBtn}
      </div>
      <div class="citation-sub">${subline(e.authors ?? [], e.year, e.venue || "")}</div>
    </div>
  `;
}

export function escapeHtml(text: string): string {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function escapeAttr(text: string): string {
  return escapeHtml(text).replace(/'/g, "&#39;");
}

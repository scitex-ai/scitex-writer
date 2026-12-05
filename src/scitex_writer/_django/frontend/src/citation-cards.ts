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

const CLICKABLE = `title="Click to cite at the cursor" style="cursor:pointer"`;

export function manuscriptCardHtml(e: BibEntry, isSelected: boolean): string {
  const s = e.scholar;
  const title = s?.title || e.title || e.citation_key;
  const authors = s?.authors?.slice(0, 3).join(", ") || "";
  const year = s?.year ?? "";
  const venue = s?.short_journal || s?.journal || "";
  const oa = s?.is_open_access
    ? `<span class="badge badge-oa" title="Open access">OA</span>`
    : "";
  const ifBadge =
    s?.impact_factor != null
      ? `<span class="badge badge-if" title="Impact factor">IF ${Number(s.impact_factor).toFixed(1)}</span>`
      : "";
  const citesBadge =
    s?.citation_count != null
      ? `<span class="badge badge-cites" title="Times cited">${s.citation_count}×</span>`
      : "";
  return `
    <div class="citation-card ${isSelected ? "selected" : ""}"
         draggable="true" ${CLICKABLE}
         data-kind="manuscript"
         data-citation-key="${escapeAttr(e.citation_key)}">
      <div class="citation-card-head">
        <div class="citation-key"><code>${escapeHtml(e.citation_key)}</code></div>
        <div class="citation-badges">${oa}${ifBadge}${citesBadge}</div>
      </div>
      <div class="citation-title">${escapeHtml(title)}</div>
      <div class="citation-sub">
        ${escapeHtml(authors)}${authors && (year || venue) ? " · " : ""}${escapeHtml(String(year))}${year && venue ? " · " : ""}${escapeHtml(venue)}
      </div>
      ${s?.abstract ? `<div class="citation-abstract">${escapeHtml(s.abstract)}</div>` : ""}
    </div>
  `;
}

export function libraryCardHtml(
  e: ScholarLibraryEntry,
  kind: "library" | "scholar",
): string {
  const authors = (e.authors ?? []).slice(0, 3).join(", ");
  const addBtn =
    kind === "library"
      ? `<button class="btn btn-icon btn-sm citation-add-btn" title="Add to bibliography without citing">
          <i class="fas fa-plus"></i>
        </button>`
      : "";
  return `
    <div class="citation-card citation-card--library"
         data-kind="${kind}" ${CLICKABLE}
         data-paper-id="${escapeAttr(e.paper_id)}"
         ${e.doi ? `data-doi="${escapeAttr(e.doi)}"` : ""}>
      <div class="citation-card-head">
        <div class="citation-title">${escapeHtml(e.title || "(untitled)")}</div>
        ${addBtn}
      </div>
      <div class="citation-sub">
        ${escapeHtml(authors)}${authors && (e.year || e.venue) ? " · " : ""}${escapeHtml(String(e.year ?? ""))}${e.year && e.venue ? " · " : ""}${escapeHtml(e.venue || "")}${e.doi ? ` · <code>${escapeHtml(e.doi)}</code>` : ""}
      </div>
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

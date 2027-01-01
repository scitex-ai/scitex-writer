/**
 * Compile diagnostics list — one row per error/warning the server's LaTeX log
 * analyser found: severity, clickable file:line, message, excerpt, next step.
 */

import { diagnosticsTranslate as t } from "./compile-diagnostics-i18n";
import { causeText, isOurs, losesText } from "./compile-reasons-i18n";
import { sectionNameInPageLanguage } from "./front-matter-i18n";
import { reportButton } from "./report-problem";

export type DiagnosticSeverity = "error" | "warning";

export interface DiagnosticItem {
  cause: string;
  severity: DiagnosticSeverity;
  message: string;
  hint: string;
  context: string;
  file: string | null;
  line: number | null;
}

export interface CompileDiagnostics {
  status: { kind: string; code: number | string; message: string };
  report: {
    package: string;
    ok: boolean | null;
    checks: Array<{
      name: string;
      ok: boolean | null;
      detail: string;
      hint: string | null;
    }>;
    summary: string;
  };
  items: DiagnosticItem[];
  log_path: string | null;
}

/** False when the file is no text that this page opens. */
export type JumpToLocation = (file: string, line: number) => Promise<boolean>;

/** Go to the place a message names, or say beside it why the page did not move. */
export async function jumpOrSay(
  place: HTMLElement,
  onJump: JumpToLocation,
  file: string,
  line: number,
): Promise<void> {
  if (await onJump(file, line)) return;
  if (place.parentElement?.querySelector(".jump-not-opened")) return;
  const said = element("span", "jump-not-opened", t("notOpenedHere"));
  said.setAttribute("role", "status");
  place.after(said);
}

/** The server's worded reason for a failed compile (see CompileFailure). */
export interface FailureSummary {
  reason: string;
  title: string;
  next_step: string;
}

function renderFailureSummary(failure: FailureSummary): HTMLElement {
  // The server failed: a calm notice, and no "error" that sends the author
  // looking for a mistake in the text.
  const ours = isOurs(failure.reason);
  const tone = ours ? "compile-diag-ours" : "compile-diag-error";
  const box = element("div", `compile-diag-summary ${tone} compile-diag-failure`);
  box.dataset.reason = failure.reason;
  const atPlace = failure.reason.startsWith("compile-place");
  const title = ours || atPlace ? failure.title : `${t("compileFailed")}: ${failure.title}`;
  box.appendChild(element("div", "compile-diag-failure-title", title));
  const next = element("div", "compile-diag-hint");
  if (!ours) next.appendChild(element("span", "compile-diag-hint-label", `${t("hint")}: `));
  next.appendChild(document.createTextNode(failure.next_step));
  box.appendChild(next);
  if (ours || atPlace) box.appendChild(reportButton(failure));
  return box;
}

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** A section by its name; any other file by its path. */
function placeName(file: string): string {
  const section = /(?:^|\/)contents\/([^/]+)\.tex$/.exec(file)?.[1];
  return section ? sectionNameInPageLanguage(section) ?? humanName(section) : file;
}

function humanName(raw: string): string {
  const words = raw.replace(/^\d+[_-]?/, "").replace(/[_-]/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function renderLocation(
  item: DiagnosticItem,
  onJump: JumpToLocation | undefined,
): HTMLElement | null {
  if (!item.file) return null;
  const name = placeName(item.file);
  const location = item.line ? t("lineOf", { place: name, line: item.line }) : name;
  if (!item.line || !onJump) {
    return element("span", "compile-diag-location", location);
  }
  const link = element("a", "compile-diag-location compile-diag-jump", location);
  link.href = "#";
  link.title = t("jumpTo", { location });
  link.dataset.jumpFile = item.file;
  link.dataset.jumpLine = String(item.line);
  const line = item.line;
  const file = item.file;
  link.addEventListener("click", (event) => {
    event.preventDefault();
    void jumpOrSay(link, onJump, file, line);
  });
  return link;
}

function renderItem(
  item: DiagnosticItem,
  onJump: JumpToLocation | undefined,
): HTMLElement {
  const row = element("li", `compile-diag-item compile-diag-${item.severity}`);
  row.dataset.cause = item.cause;

  const head = element("div", "compile-diag-head");
  head.appendChild(
    element(
      "span",
      "compile-diag-badge",
      item.severity === "error" ? t("error") : t("warning"),
    ),
  );
  const location = renderLocation(item, onJump);
  if (location) head.appendChild(location);
  const words = causeText(item);
  if (words) head.appendChild(element("span", "compile-diag-cause", words.name));
  row.appendChild(head);

  if (words) {
    row.appendChild(element("div", "compile-diag-message", words.hint));
    return row;
  }
  row.appendChild(element("div", "compile-diag-message", item.message));
  if (item.context) {
    row.appendChild(element("pre", "compile-diag-context", item.context));
  }
  const hint = element("div", "compile-diag-hint");
  hint.appendChild(element("span", "compile-diag-hint-label", `${t("hint")}: `));
  hint.appendChild(document.createTextNode(item.hint));
  row.appendChild(hint);
  return row;
}

/**
 * Replace `container`'s content with the diagnostics summary and list.
 * Returns the number of rendered items (0 when there is nothing to show).
 */
export function renderCompileDiagnostics(
  container: HTMLElement,
  diagnostics: CompileDiagnostics | null | undefined,
  options: { success: boolean; onJump?: JumpToLocation; failure?: FailureSummary | null },
): number {
  container.replaceChildren();
  const items = diagnostics?.items ?? [];
  const failure = options.success ? null : options.failure ?? null;
  if (failure) container.appendChild(renderFailureSummary(failure));
  if (items.length === 0) {
    if (failure) return 1;
    if (!options.success) {
      container.appendChild(
        element("div", "compile-diag-summary compile-diag-error", t("noDetails")),
      );
      return 1;
    }
    return 0;
  }

  const errors = items.filter((item) => item.severity === "error").length;
  const warnings = items.length - errors;
  const counts = [
    errors ? t("errorCount", { n: errors }) : "",
    warnings ? t("warningCount", { n: warnings }) : "",
  ].filter(Boolean);
  const title = !options.success
    ? t("compileFailed")
    : errors
      ? t("compiledWithErrors")
      : losesText(items)
        ? t("incompleteTitle")
        : t("compiledWithWarnings");
  const tone = !options.success || errors ? "error" : "warning";
  if (!failure) {
    container.appendChild(
      element(
        "div",
        `compile-diag-summary compile-diag-${tone}`,
        `${title} — ${counts.join(", ")}`,
      ),
    );
  }

  const list = element("ul", "compile-diag-list");
  for (const item of items) list.appendChild(renderItem(item, options.onJump));
  if (failure && isOurs(failure.reason)) {
    const details = element("details", "compile-diag-support");
    details.appendChild(element("summary", "", t("detailsForSupport")));
    details.appendChild(list);
    container.appendChild(details);
  } else container.appendChild(list);
  return items.length;
}

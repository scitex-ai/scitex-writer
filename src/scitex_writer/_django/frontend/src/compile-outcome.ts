/**
 * Words for compile outcomes that no compile result carries: a request that
 * failed, an older server, a PDF that lacks something of the text.
 */

import { HttpError } from "./api";
import type { CompileDiagnostics } from "./compile-diagnostics";
import { diagnosticsTranslate as t } from "./compile-diagnostics-i18n";
import { losesText, onlyNoFont, reasonText } from "./compile-reasons-i18n";

/** Why a compile produced no PDF, as the server words it (null on success). */
export interface CompileFailure {
  reason: string;
  title: string;
  next_step: string;
  detail: string;
}

/** A failure the server did not word (an older server): still say something. */
export function genericFailure(reason: string | undefined, detail: string): CompileFailure {
  return {
    reason: reason || "unknown",
    title: t("compileFailed"),
    next_step: t("noDetails"),
    detail,
  };
}

/** The failure in the page's language. */
export function worded(failure: CompileFailure): CompileFailure {
  const { title, nextStep } = reasonText(failure.reason, {
    title: failure.title,
    nextStep: failure.next_step,
  });
  return { ...failure, title, next_step: nextStep };
}

/** What stands beside the light when the PDF lacks something; null when whole. */
export function incompleteOutcome(
  diagnostics: CompileDiagnostics | null | undefined,
): CompileFailure | null {
  if (!losesText(diagnostics?.items ?? [])) return null;
  return {
    reason: "incomplete",
    title: t("incompleteTitle"),
    next_step: onlyNoFont(diagnostics?.items ?? []) ?? t("incompleteNextStep"),
    detail: "",
  };
}

function httpStatus(err: unknown): number | null {
  if (err instanceof HttpError || (err as { name?: string })?.name === "HttpError")
    return (err as { status?: number }).status ?? 0;
  return null;
}

/** Signed in, and without the right to write: signing in again would not help. */
export function onlyReads(err: unknown): boolean {
  return httpStatus(err) === 403 && (err as HttpError).body?.code === "only_reads";
}

/**
 * The next step for a request that never produced a compile result, worded
 * from what actually went wrong: only a refused identity (401/403) is a
 * session problem; an unreachable server and a server error are not.
 */
export function requestFailureHint(err: unknown): string {
  const status = httpStatus(err);
  if (onlyReads(err)) return t("onlyReadsHint");
  if (status !== null)
    return t(status === 401 || status === 403 ? "requestSignedOutHint" : "requestFailedHint");
  if (err instanceof TypeError) return t("requestOfflineHint");
  return t("requestFailedHint");
}

/** A compile request that never reached the engine still explains itself. */
export function requestFailure(err: unknown): {
  failure: CompileFailure;
  diagnostics: CompileDiagnostics;
} {
  const message = String(err);
  const hint = requestFailureHint(err);
  const ours = (httpStatus(err) ?? 0) >= 500;
  const title = onlyReads(err) ? t("onlyReadsTitle") : t("requestFailed", { error: message });
  const failure = ours
    ? worded({ reason: "server-error", title, next_step: hint, detail: message })
    : { reason: "request-failed", title, next_step: hint, detail: message };
  return {
    failure,
    diagnostics: {
      status: { kind: "scitex", code: "request-failed", message },
      report: { package: "scitex-writer", ok: false, checks: [], summary: message },
      items: [
        { cause: "request", severity: "error", message: title, hint, context: "", file: null, line: null },
      ],
      log_path: null,
    },
  };
}

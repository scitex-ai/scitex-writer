/**
 * An operator can turn compiling off on a server. That is no failure of the
 * writer's: the page says it once, neutrally, and offers no compile buttons.
 * The server says so in `api/project-info` (`compile_off`) or as the reason of
 * a refused compile.
 */

import { diagnosticsTranslate as t } from "./compile-diagnostics-i18n";
import { isMobileViewport } from "./mobile";
import { phoneText } from "./phone-i18n";

/** `reason` of a compile the server refused because compiling is turned off. */
export const TURNED_OFF = "turned-off";

export function turnedOffTooltip(): string {
  return `${t("turnedOffTitle")}\n${t("turnedOffNextStep")}`;
}

/** The outcome line beside the lamp, as a plain notice instead of a failure. */
export function showTurnedOffNotice(lamp: HTMLElement | null, line: HTMLElement | null): void {
  const words = { title: t("turnedOffTitle"), nextStep: t("turnedOffNextStep") };
  showNotice(lamp, line, TURNED_OFF, words);
  // The bar of a phone has no room for the sentence: it stays in the tooltip.
  if (line && isMobileViewport()) line.textContent = phoneText("turnedOff");
}

export function showNotice(
  lamp: HTMLElement | null,
  line: HTMLElement | null,
  reason: string,
  { title, nextStep }: { title: string; nextStep: string },
): void {
  if (lamp) lamp.title = title;
  if (!line) return;
  line.textContent = title;
  line.title = `${title}\n${nextStep}`;
  line.dataset.reason = reason;
  line.classList.add("compile-status-notice");
  line.classList.remove("u-hidden");
}

/** Buttons that would start a compile: disabled, with the notice as tooltip. */
export function disableCompileControls(
  controls: Array<HTMLElement | null | undefined>,
  why = turnedOffTooltip(),
): void {
  for (const control of controls) {
    if (!control) continue;
    (control as HTMLButtonElement | HTMLSelectElement).disabled = true;
    control.title = why;
  }
}

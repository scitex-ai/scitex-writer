/**
 * Tell us about a problem. The person sees the whole text, can change it, and
 * carries it to the contact page: this page itself sends nothing. The text of
 * the paper and the log are not in it.
 */

import { isOwnComputer } from "./compile-diagnostics-i18n";
import { reportText as t } from "./report-problem-i18n";

export interface Problem {
  title: string;
  reason: string;
}

/** The contact page of the site this page is on. */
export function contactPage(): string {
  return isOwnComputer() ? "https://scitex.ai/contact/" : "/contact/";
}

function draft(problem: Problem | null): string {
  const version =
    document.querySelector<HTMLMetaElement>('meta[name="scitex-app-version"]')?.content ?? "";
  const lines = [t("happened"), "", ""];
  if (problem) lines.push(`${t("message")}: ${problem.title} (${problem.reason})`);
  lines.push(`${t("when")}: ${new Date().toLocaleString()}`);
  lines.push(`${t("version")}: ${version}`);
  lines.push(`${t("browser")}: ${navigator.userAgent}`);
  return lines.join("\n");
}

export function openReport(problem: Problem | null = null): void {
  const dialog = document.createElement("dialog");
  dialog.className = "report-problem";
  dialog.setAttribute("aria-label", t("title"));
  const words = document.createElement("textarea");
  words.className = "report-problem-text";
  words.rows = 9;
  words.value = draft(problem);
  words.setAttribute("aria-label", t("title"));
  const said = document.createElement("p");
  said.setAttribute("role", "status");
  const actions = document.createElement("div");
  actions.className = "report-problem-actions";
  const back = button(t("back"), "btn");
  const go = button(t("go"), "btn btn-primary");
  actions.append(back, go);
  dialog.append(line("h3", t("title")), line("p", t("explain")), words, said, actions);
  (document.querySelector(".writer-app") ?? document.body).appendChild(dialog);

  dialog.addEventListener("close", () => dialog.remove());
  back.addEventListener("click", () => {
    dialog.close();
    dialog.remove();
  });
  go.addEventListener("click", () => {
    // Selected first: where copying is not allowed, the person copies by hand.
    words.select();
    void copy(words.value).then((copied) => {
      said.textContent = t(copied ? "copied" : "copyYourself");
      if (copied) window.open(contactPage(), "_blank", "noopener");
      else said.append(" ", contactLink());
    });
  });
  dialog.showModal();
  words.focus();
  words.setSelectionRange(t("happened").length + 1, t("happened").length + 1);
  words.scrollTop = 0;
}

export function reportButton(problem: Problem | null = null): HTMLButtonElement {
  const one = button(t("button"), "btn btn-sm report-problem-open");
  one.addEventListener("click", () => openReport(problem));
  return one;
}

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function contactLink(): HTMLAnchorElement {
  const link = document.createElement("a");
  link.href = contactPage();
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = t("contact");
  return link;
}

function button(text: string, className: string): HTMLButtonElement {
  const one = document.createElement("button");
  one.type = "button";
  one.className = className;
  one.textContent = text;
  return one;
}

function line(tag: "h3" | "p", text: string): HTMLElement {
  const one = document.createElement(tag);
  one.textContent = text;
  return one;
}

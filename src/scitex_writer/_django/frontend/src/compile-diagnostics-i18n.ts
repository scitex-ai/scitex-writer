/**
 * EN/JA strings for the compile diagnostics panel.
 *
 * Same contract as scitex-ui's client i18n (`ts/_base/i18n.ts`): English is
 * the default column, Japanese is complete, and the column is chosen from the
 * document's `<html lang>`, which the shell renders from the host language.
 */

export const DIAGNOSTICS_LANGUAGES = ["en", "ja"] as const;
export type DiagnosticsLanguage = (typeof DIAGNOSTICS_LANGUAGES)[number];

export const DIAGNOSTICS_STRINGS = {
  en: {
    panelTitle: "Making the PDF",
    lineOf: "{place}, line {line}",
    noPdf: "No PDF available.",
    noPdfHint: "Press “Compile” to make it.",
    nowCompiling: "The PDF is being made…",
    lastOk: "The PDF was made",
    compileFailed: "Compilation failed",
    compiledWithWarnings: "Compiled with warnings",
    compiledWithErrors: "The PDF was made, but LaTeX reported errors",
    errorCount: "{n} error(s)",
    warningCount: "{n} warning(s)",
    error: "Error",
    warning: "Warning",
    jumpTo: "Jump to {location}",
    notOpenedHere: "This file is not a section of the paper, so it cannot be opened here.",
    hint: "Next step",
    showFullLog: "Show full log",
    hideFullLog: "Hide full log",
    noDetails:
      "The compile failed and no log was returned. Open the full log or try again.",
    requestFailed: "The compile request failed: {error}",
    requestFailedHint: "The server could not finish the request. Compile again in a moment",
    requestSignedOutHint: "You are signed out. Reload the page, then compile again",
    onlyReadsTitle: "You can read this paper, but not make its PDF",
    onlyReadsHint: "To write in it and make the PDF, ask the person who invited you",
    requestOfflineHint: "The server could not be reached. Check your connection, then compile again",
    detailsForSupport: "Details for support",
    incompleteTitle: "The PDF was made, but something is missing in it",
    incompleteNextStep: "Look at the list, correct the text, then make the PDF again",
    ready: "The PDF is ready",
    turnedOffTitle: "Compiling is turned off on this server for now",
    turnedOffNextStep: "Your files are unchanged, and you can go on writing",
  },
  ja: {
    panelTitle: "PDF の作成",
    lineOf: "{place}、{line} 行目",
    noPdf: "PDF はまだありません",
    noPdfHint: "「PDF にする」を押すと作れます。",
    nowCompiling: "PDF を作っています…",
    lastOk: "PDF ができました",
    compileFailed: "PDF を作れませんでした",
    compiledWithWarnings: "PDF はできましたが、確認したい所があります",
    compiledWithErrors: "PDF は生成されましたが、LaTeX がエラーを報告しました",
    errorCount: "エラー {n} 件",
    warningCount: "警告 {n} 件",
    error: "エラー",
    warning: "警告",
    jumpTo: "{location} へ移動",
    notOpenedHere: "このファイルは論文の章ではないため、ここでは開けません。",
    hint: "対処",
    showFullLog: "ログの全文を開く",
    hideFullLog: "ログの全文を閉じる",
    noDetails:
      "PDF を作れませんでした。理由の記録も返ってきませんでした。もう一度お試しください。",
    requestFailed: "PDF を作れませんでした: {error}",
    requestFailedHint: "サーバーが要求を完了できませんでした。少し待ってから、もう一度「PDF にする」を押してください",
    requestSignedOutHint: "サインアウトしています。ページを再読み込みしてから、「PDF にする」を押してください",
    onlyReadsTitle: "この論文は読めますが、PDF は作れません",
    onlyReadsHint: "書いたり PDF を作ったりするには、招待した人に頼んでください",
    requestOfflineHint: "サーバーに接続できません。接続を確認してから、「PDF にする」を押してください",
    detailsForSupport: "お問い合わせ用の詳細",
    incompleteTitle: "PDFはできましたが、欠けているところがあります",
    incompleteNextStep: "一覧を見て文章を直し、もう一度PDFを作ってください",
    ready: "PDFができました",
    turnedOffTitle: "このサーバーでは、いま PDF の作成を止めています",
    turnedOffNextStep: "ファイルはそのままです。原稿は続けて書けます",
  },
} as const;

export type DiagnosticsStringKey = keyof (typeof DIAGNOSTICS_STRINGS)["en"];

function normalize(lang: string | null | undefined): DiagnosticsLanguage {
  const code = (lang || "").trim().toLowerCase();
  return code === "ja" || code.startsWith("ja-") ? "ja" : "en";
}

/** True when the page is in Japanese. */
export function isJapanese(): boolean {
  return normalize(document?.documentElement?.lang) === "ja";
}

/** True on the author's own computer: nobody else looks after what is installed. */
export function isOwnComputer(): boolean {
  return document.querySelector<HTMLElement>(".writer-app")?.dataset.appMode === "standalone";
}

export function diagnosticsTranslate(
  key: DiagnosticsStringKey,
  params: Record<string, string | number> = {},
  doc: { documentElement?: { lang?: string } } = document,
): string {
  const lang = normalize(doc?.documentElement?.lang);
  const template: string =
    DIAGNOSTICS_STRINGS[lang][key] ?? DIAGNOSTICS_STRINGS.en[key];
  return template.replace(/\{(\w+)\}/g, (whole, name: string) =>
    name in params ? String(params[name]) : whole,
  );
}

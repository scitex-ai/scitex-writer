/**
 * What a compile outcome means, in words an author knows (EN/JA).
 *
 * The server names a reason (`_compile/_diagnostics/_outcome.py`) and words it
 * in English. A reason listed here is shown in the page's language; any other
 * keeps the server's words.
 */

import { isJapanese } from "./compile-diagnostics-i18n";

export interface ReasonText {
  title: string;
  nextStep: string;
}

const OURS_EN: ReasonText = {
  title: "We could not make the PDF. This is our fault, not yours",
  nextStep:
    "Your text is not the cause, and it is saved. You do not need to change anything. " +
    "Please try again in a few minutes. If it happens again, send us the details below",
};
const OURS_JA: ReasonText = {
  title: "PDFを作れませんでした。原因は私たちのサーバーにあります",
  nextStep:
    "文章に問題はなく、保存されています。直す必要はありません。" +
    "数分後にもう一度お試しください。くり返すときは、下の詳細をお送りください",
};

const OURS = [
  "engine-failed", "engine-nonzero", "engine-not-found", "exception",
  "promoted-without-pdf", "exit-zero-no-pdf", "version-stamp-failed", "server-error",
];

const REASONS: Record<string, { en?: ReasonText; ja: ReasonText }> = {
  "disk-full": {
    ja: { title: "PDFを作れませんでした。私たちのサーバーの空きがなくなっています", nextStep: OURS_JA.nextStep },
  },
  "letters-not-installed": {
    ja: {
      title: "このサーバーには、日本語などの文字を印刷する部品が入っていません",
      nextStep:
        "文章に問題はなく、保存されています。文字の抜けたPDFになるため、作りませんでした。" +
        "私たちが入れますので、ご連絡ください",
    },
  },
  "letters-not-in-template": {
    ja: {
      title: "このテンプレートでは、日本語・中国語・韓国語の文字を印刷できません",
      nextStep:
        "XeLaTeXでも使えるテンプレートを選ぶか、その言葉をローマ字で書いてください。" +
        "文字の抜けたPDFになるため、作りませんでした",
    },
  },
  "input-refused": {
    ja: {
      title: "このプロジェクトの外にあるファイルが使われています",
      nextStep: "ファイルをプロジェクトに入れて、プロジェクト内の場所で指定してください",
    },
  },
  "check-failed": {
    ja: {
      title: "原稿の確認で問題が見つかり、PDFを作りませんでした",
      nextStep: "文章は保存されています。下の行を見て直し、もう一度PDFを作ってください",
    },
  },
  "latex-error": {
    ja: {
      title: "LaTeXの書き方に誤りがあります",
      nextStep: "下の最初の誤りを直して、もう一度PDFを作ってください",
    },
  },
  timeout: {
    ja: {
      title: "時間がかかりすぎたため、止めました",
      nextStep: "文章は保存されています。もう一度お試しください。くり返すときはご連絡ください",
    },
  },
};

/** The outcome in the page's language, or the server's own words. */
export function reasonText(reason: string, server: ReasonText): ReasonText {
  const japanese = isJapanese();
  if (OURS.includes(reason)) return japanese ? OURS_JA : OURS_EN;
  const known = REASONS[reason];
  return (japanese ? known?.ja : known?.en) ?? server;
}

export function isOurs(reason: string): boolean {
  return OURS.includes(reason) || reason === "disk-full" || reason === "letters-not-installed";
}

interface CauseText {
  name: string;
  /** `{x}` is the letter or the key the log names. */
  hint: string;
}

const CAUSES: Record<string, { en: CauseText; ja: CauseText }> = {
  "missing-character": {
    en: { name: "A letter is missing", hint: "“{x}” is not in the PDF, because the font has no such letter. Write it in another way" },
    ja: { name: "文字が抜けています", hint: "「{x}」は、使っている書体にないためPDFに出ていません。別の書き方にしてください" },
  },
  "unicode-char-not-set-up": {
    en: { name: "A letter is missing", hint: "“{x}” is not in the PDF, because LaTeX does not know this letter. Write it in another way" },
    ja: { name: "文字が抜けています", hint: "「{x}」は、LaTeXにない文字のためPDFに出ていません。別の書き方にしてください" },
  },
  "citation-undefined": {
    en: { name: "A reference is missing", hint: "“{x}” is not in your reference list, so the PDF shows [?]. Add the paper, or correct its key" },
    ja: { name: "引用文献がありません", hint: "「{x}」が文献リストにないため、PDFでは [?] になっています。文献を追加するか、キーを直してください" },
  },
  "reference-undefined": {
    en: { name: "A number is missing", hint: "No figure, table or section is named “{x}”, so the PDF shows ??. Correct the name" },
    ja: { name: "番号が出ていません", hint: "「{x}」という名前の図・表・節がないため、PDFでは ?? になっています。名前を直してください" },
  },
};

const SUBJECT = [
  /There is no (\S+)/,
  /Unicode character (.+?) \(/,
  /(?:Citation|Reference) [`']([^']+)'/,
  /database entry for "([^"]+)"/,
];

/** Name and next step of a cause; null when only the server words it. */
export function causeText(item: { cause: string; message: string }): CauseText | null {
  const known = CAUSES[item.cause]?.[isJapanese() ? "ja" : "en"];
  if (!known) return null;
  const subject = SUBJECT.map((pattern) => pattern.exec(item.message)?.[1]).find(Boolean);
  return subject ? { name: known.name, hint: known.hint.split("{x}").join(subject) } : null;
}

const LOSES_TEXT = new Set([
  ...Object.keys(CAUSES), "bibtex-error", "biber-error",
]);

/** True when the PDF lacks something of the text: the light must not be green. */
export function losesText(items: Array<{ cause: string; severity: string }>): boolean {
  return items.some((item) => item.severity === "error" || LOSES_TEXT.has(item.cause));
}

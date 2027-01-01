/**
 * What a compile outcome means, in words an author knows (EN/JA).
 *
 * The server names a reason (`_compile/_diagnostics/_outcome.py`) and words it
 * in English. A reason listed here is shown in the page's language; any other
 * keeps the server's words.
 */

import { isJapanese, isOwnComputer } from "./compile-diagnostics-i18n";

export interface ReasonText {
  title: string;
  nextStep: string;
}

const OURS_EN: ReasonText = {
  title: "We could not make the PDF. This is our fault, not yours",
  nextStep:
    "Your text is not the cause, and it is saved. You do not need to change anything. " +
    "Please try again in a few minutes. If it happens again, tell us with the button below",
};
const OURS_JA: ReasonText = {
  title: "PDFを作れませんでした。原因は私たちのサーバーにあります",
  nextStep:
    "文章に問題はなく、保存されています。直す必要はありません。" +
    "数分後にもう一度お試しください。くり返すときは、下の「問題を知らせる」からお知らせください",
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
        "私たちが入れますので、下の「問題を知らせる」からお知らせください",
    },
  },
  "claims-render-failed": {
    ja: {
      title: "本文の数値を読み込めませんでした",
      nextStep:
        "古い数値を載せないように、PDF の作成を止めました。数分後にもう一度お試しください。" +
        "続くときは、「詳細」の「問題を知らせる」からお知らせください",
    },
  },
  "claims-in-old-file": {
    ja: {
      title: "この論文の数値の記録が、古い形のファイルに入っています",
      nextStep:
        "待っても直りません。端末で「scitex-writer claims migrate -p 論文のフォルダー」を 1 回実行してから、" +
        "もう一度PDFを作ってください。文章は変わらず、古いファイルも横に残ります",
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
      nextStep: "文章は保存されています。終わらない命令や図がないか確かめて、もう一度PDFを作ってください",
    },
  },
};

/** On the author's own computer the author installs what is missing. */
const LETTERS_ON_OWN_COMPUTER: { en: ReasonText; ja: ReasonText } = {
  en: {
    title: "The parts that print Japanese, Chinese or Korean letters are missing on this computer",
    nextStep:
      "Your text is not the cause, and it is saved. Install the packages fonts-noto-cjk, " +
      "texlive-xetex and texlive-latex-recommended, then make the PDF again",
  },
  ja: {
    title: "このパソコンには、日本語などの文字を印刷する部品が入っていません",
    nextStep:
      "文章に問題はなく、保存されています。パッケージ fonts-noto-cjk、texlive-xetex、" +
      "texlive-latex-recommended を入れて、もう一度PDFを作ってください",
  },
};

/** The outcome in the page's language, or the server's own words. */
export function reasonText(reason: string, server: ReasonText): ReasonText {
  const japanese = isJapanese();
  if (OURS.includes(reason)) return japanese ? OURS_JA : OURS_EN;
  if (reason === "letters-not-installed" && isOwnComputer())
    return LETTERS_ON_OWN_COMPUTER[japanese ? "ja" : "en"];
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

const LOST_CHARACTER: { en: CauseText; ja: CauseText } = {
  en: { name: "A letter is missing", hint: "“{x}” is not in the PDF: write its LaTeX command between dollar signs, such as $\\star$ for ☆, or say it in words" },
  ja: { name: "文字が抜けています", hint: "「{x}」はPDFに出ていないので、$\\star$（☆）のようにLaTeXの命令を「$」ではさんで書くか、言葉に置き換えてください" },
};

// A letter of a script has no LaTeX command, and it is no mistake of the author.
const NO_FONT_HERE: { en: CauseText; ja: CauseText } = {
  en: { name: "A letter is missing", hint: "This server has no font that can show “{x}”. Your paper is not wrong. Please tell us, under Details" },
  ja: { name: "文字が抜けています", hint: "「{x}」を表示できる書体がサーバーにありません。論文の間違いではありません。「詳細」の「問題を知らせる」からお知らせください。" },
};
const NO_FONT_ON_OWN_COMPUTER: { en: CauseText; ja: CauseText } = {
  en: { name: "A letter is missing", hint: "The fonts in use cannot show “{x}”. Your paper is not wrong. Install a font that has it on this computer{package}, then make the PDF again" },
  ja: { name: "文字が抜けています", hint: "「{x}」を表示できる書体がありません。論文の間違いではありません。この文字のある書体{package}をこのパソコンに入れて、もう一度PDFを作ってください。" },
};
const CJK_PACKAGE = { en: " (package fonts-noto-cjk)", ja: "（パッケージ fonts-noto-cjk）" };

/** Kanji, kana, Hangul, Thai, Cyrillic, ...: neither Latin, Greek nor a sign. */
function isScriptLetter(text: string): boolean {
  const code = text.codePointAt(0) ?? 0;
  const [mathStart, mathEnd] = [0x1d400, 0x1d7ff];
  if (code < 0x400 || (code >= 0x1d00 && code < 0x2c00) || (code >= mathStart && code <= mathEnd)) return false;
  return /^(?![\p{Script=Latin}\p{Script=Greek}])[\p{L}\p{Nl}\p{M}]/u.test(text);
}

function noFontText(letter: string): CauseText {
  const language = isJapanese() ? "ja" : "en";
  if (!isOwnComputer()) return NO_FONT_HERE[language];
  const { name, hint } = NO_FONT_ON_OWN_COMPUTER[language];
  const eastAsian = /^[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}\p{Script=Bopomofo}ー]/u;
  return { name, hint: hint.replace("{package}", eastAsian.test(letter) ? CJK_PACKAGE[language] : "") };
}

const CAUSES: Record<string, { en: CauseText; ja: CauseText }> = {
  "missing-character": LOST_CHARACTER,
  "unicode-char-not-set-up": LOST_CHARACTER,
  "citation-undefined": {
    en: { name: "A reference is missing", hint: "“{x}” is not in your reference list, so the PDF shows [?]. Add the paper, or correct its key" },
    ja: { name: "引用文献がありません", hint: "「{x}」が文献リストにないため、PDFでは [?] になっています。文献を追加するか、キーを直してください" },
  },
  "reference-undefined": {
    en: { name: "A number is missing", hint: "No figure, table or section is named “{x}”, so the PDF shows ??. Correct the name" },
    ja: { name: "番号が出ていません", hint: "「{x}」という名前の図・表・章がないため、PDFでは ?? になっています。名前を直してください" },
  },
};

/** Japanese only: the server already says these in English. */
const FAULTS_JA: Record<string, CauseText> = {
  "undefined-control-sequence": { name: "知らない命令があります", hint: "この行に、LaTeX が知らない命令（\\ で始まる言葉）があります。つづりを確かめてください" },
  "runaway-argument": { name: "かっこが閉じていません", hint: "この行の近くで、{ に対する } が抜けています。かっこの数を確かめてください" },
  "missing-file": { name: "ファイルがありません", hint: "この行で使うファイルが見つかりません。名前と置き場所を確かめてください" },
  "missing-package": { name: "部品がありません", hint: "この行で使う LaTeX の部品（パッケージ）が見つかりません。名前を確かめてください" },
  "emergency-stop": { name: "途中で止まりました", hint: "この行の近くで LaTeX が先に進めなくなりました。すぐ前に書いた所を確かめてください" },
};

const SUBJECT = [
  /There is no (\S+)/,
  /Unicode character (.+?) \(/,
  /(?:Citation|Reference) [`']([^']+)'/,
  /database entry for "([^"]+)"/,
];

/** `{x}` is the claim, `{shown}` the number in the PDF, `{before}` the one in the older file. */
const ABOUT_A_NUMBER = {
  other: {
    en: { name: "Check this number", hint: "“{x}” is {shown} in the PDF, and was {before} in the older file claims.json. If {shown} is wrong, register the claim again with the right value" },
    ja: { name: "数字を確かめてください", hint: "「{x}」は、PDF では {shown}、前のファイル claims.json では {before} です。{shown} が違うときは、正しい値で登録し直してください" },
  },
  none: {
    en: { name: "A number is missing", hint: "The claim “{x}” could not be taken over from claims.json, so its number is not in the PDF. Register it again with its value of now" },
    ja: { name: "数字が出ていません", hint: "「{x}」は claims.json から取り込めなかったため、PDF に数字が出ていません。今の値で登録し直してください" },
  },
};

/** Null for a notice of another form: then the server's own words stand. */
function aboutNumber(message: string): CauseText | null {
  const claim = /\bclaim (?:'([^']+)'|(\S+) in )/i.exec(message);
  const numbers = /The PDF prints (.+), the file said (.+?)(?: \(kept in .+\))?\.$/.exec(message);
  const none = /was not taken over|but NOT imported/.test(message);
  if (!claim || !(numbers || none)) return null;
  const { name, hint } = ABOUT_A_NUMBER[numbers ? "other" : "none"][isJapanese() ? "ja" : "en"];
  const said: Record<string, string> = { x: claim[1] ?? claim[2]!, shown: numbers?.[1] ?? "", before: numbers?.[2] ?? "" };
  return { name, hint: hint.replace(/\{(\w+)\}/g, (_, one: string) => said[one] ?? "") };
}

/** Name and next step of a cause; null when only the server words it. */
export function causeText(item: { cause: string; message: string }): CauseText | null {
  if (item.cause === "about-a-number") return aboutNumber(item.message);
  const cause = CAUSES[item.cause];
  if (!cause) return (isJapanese() && FAULTS_JA[item.cause]) || null;
  const subject = SUBJECT.map((pattern) => pattern.exec(item.message)?.[1]).find(Boolean);
  if (!subject) return null;
  const letter = cause === LOST_CHARACTER && isScriptLetter(subject);
  const known = letter ? noFontText(subject) : cause[isJapanese() ? "ja" : "en"];
  return { name: known.name, hint: known.hint.split("{x}").join(subject) };
}

/** What to do when nothing but such letters is missing: no text to correct. */
export function onlyNoFont(items: Array<{ cause: string; severity: string; message: string }>): string | null {
  const lost = items.filter((item) => losesText([item]));
  const letters = lost.map((item) =>
    CAUSES[item.cause] === LOST_CHARACTER
      ? SUBJECT.map((pattern) => pattern.exec(item.message)?.[1]).find(Boolean) ?? ""
      : "");
  if (!letters.length || !letters.every(isScriptLetter)) return null;
  return noFontText(letters[0]).hint.split("{x}").join([...new Set(letters)].join(isJapanese() ? "」「" : "”, “"));
}

const LOSES_TEXT = new Set([
  ...Object.keys(CAUSES), "bibtex-error", "biber-error",
]);

/** True when the PDF lacks something of the text: the light must not be green. */
export function losesText(items: Array<{ cause: string; severity: string }>): boolean {
  return items.some((item) => item.severity === "error" || LOSES_TEXT.has(item.cause));
}

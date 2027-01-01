/** Words for a paper in more than one language. English and Japanese. */
const STRINGS = {
  en: {
    noText: "No {language} text yet. The {original} text is shown and cannot be changed here.",
    makeText: "Make the {language} file",
    source: "SSOT (read only)",
    onlyShown:
      "The SSOT holds what the authors mean; every language is written from it. The AI keeps it, and nobody edits it by hand. Please write in one of the languages.",
    notInYet: " Not in it yet: changes in {languages}.",
    and: " and ",
    toOwn: "Go to {language}",
    mayBeDeleted:
      "Lines that begin with % are the {original} text: they are not printed, and you may delete them.",
    noSection: "There is no section “{name}”.",
    noLanguage: "This paper has no text in the language “{name}”.",
    readOnly: "This text cannot be changed now. Nothing was inserted.",
    failed: "That did not work. Please try again.",
    close: "Close",
  },
  ja: {
    noText: "{language}の文がまだありません。{original}の文を表示しています。ここでは変更できません。",
    makeText: "{language}のファイルを作る",
    source: "SSOT（見るだけ）",
    onlyShown:
      "SSOT は、著者の意図をまとめた原本です。どの言語もここから書かれます。AI が管理し、人は編集しません。各言語の文章に書いてください。",
    notInYet: "この章には、{languages}で直した内容がまだ入っていません。",
    and: "と",
    toOwn: "{language}へ",
    mayBeDeleted: "% で始まる行は{original}の文です。PDF には出ないので、消してもかまいません。",
    noSection: "「{name}」という章はありません。",
    noLanguage: "この原稿には、言語「{name}」の文がありません。",
    readOnly: "この文はいま変更できません。何も入れていません。",
    failed: "うまくいきませんでした。もう一度お試しください。",
    close: "閉じる",
  },
} as const;

export type PaperLanguageWord = keyof typeof STRINGS.en;

function pageLanguage(): "en" | "ja" {
  return document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en";
}

export function paperLanguageText(
  word: PaperLanguageWord,
  values: Record<string, string> = {},
): string {
  return STRINGS[pageLanguage()][word].replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");
}

/** The version of a language that the author writes: "en-x-author". */
const AUTHORS = "-x-author";

export function isAuthors(code: string): boolean {
  return code.endsWith(AUTHORS);
}

export function authorsOf(code: string): string {
  return isAuthors(code) ? code : code + AUTHORS;
}

/** "en-x-author" is English to every person: the code is for the folder. */
export function plainCode(code: string): string {
  return isAuthors(code) ? code.slice(0, -AUTHORS.length) : code;
}

/** "ja" → "Japanese", or 日本語 on a Japanese page. */
export function languageInWords(code: string): string {
  const plain = plainCode(code);
  try {
    return new Intl.DisplayNames([pageLanguage()], { type: "language" }).of(plain) ?? plain;
  } catch {
    return plain;
  }
}

/** The two languages as the sentences above name them. */
export function bothLanguages(language: string, original: string): Record<string, string> {
  return { language: languageInWords(language), original: languageInWords(original) };
}

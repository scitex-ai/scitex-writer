/** Words of the pane with the people of a paper. English and Japanese. */
const WORDS = {
  en: {
    authors: "Authors of this paper",
    noAuthors: "The paper names no authors yet.",
    corresponding: "corresponding author",
    here: "Here now",
    onlyYou: "Only you are here now.",
    connecting: "Looking who is here…",
    unknown: "It is not known just now who is here. Trying again.",
  },
  ja: {
    authors: "この論文の著者",
    noAuthors: "著者はまだ書かれていません。",
    corresponding: "責任著者",
    here: "いま開いている人",
    onlyYou: "いま開いているのは、あなただけです。",
    connecting: "確かめています…",
    unknown: "いま、だれが開いているか分かりません。もう一度確かめます。",
  },
} as const;

export function peopleText(word: keyof typeof WORDS.en): string {
  const page = document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en";
  return WORDS[page][word];
}

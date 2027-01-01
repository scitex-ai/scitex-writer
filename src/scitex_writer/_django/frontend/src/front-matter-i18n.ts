/** EN/JA words of the title and author fields, and the names of the sections. */

const STRINGS = {
  en: {
    title: "Title of the paper",
    titleHint: "It stands at the top of the PDF. Saved as you type.",
    titleExample: "For example: Effect of humidity on the strength of glass",
    authors: "Authors",
    authorsHint: "In the order they stand in the paper. Saved as you type.",
    author: "Author {n}",
    name: "Name",
    affiliation: "Affiliation",
    affiliationHint: "Department, institution, city, country. One per line if there are several.",
    corresponding: "Corresponding author",
    email: "E-mail of the corresponding author",
    add: "Add an author",
    up: "Move up",
    remove: "Remove",
    asLatex: "Edit as LaTeX",
    asFields: "Edit as fields",
    asText: "Edit as text",
    sample: "This is a sample text. You can delete it.",
  },
  ja: {
    title: "論文のタイトル",
    titleHint: "PDFの先頭に出ます。入力すると自動で保存されます。",
    titleExample: "例：湿度がガラスの強度に与える影響",
    authors: "著者",
    authorsHint: "論文に載る順番です。入力すると自動で保存されます。",
    author: "著者 {n}",
    name: "名前",
    affiliation: "所属",
    affiliationHint: "部署、機関、都市、国。複数あるときは1行に1つずつ。",
    corresponding: "責任著者",
    email: "責任著者のメールアドレス",
    add: "著者を追加",
    up: "上へ",
    remove: "削除",
    asLatex: "LaTeXで編集",
    asFields: "入力欄で編集",
    asText: "本文だけを編集",
    sample: "これは見本の文です。消してかまいません。",
  },
} as const;

/** Section names an author knows from a journal; others keep their file name. */
const SECTIONS_JA: Record<string, string> = {
  title: "タイトル", authors: "著者", abstract: "要旨", introduction: "はじめに",
  methods: "方法", results: "結果", discussion: "考察", conclusion: "結論",
  highlights: "ハイライト", graphical_abstract: "図による要旨", wordcount: "語数",
  data_availability: "データの公開", additional_info: "倫理・貢献・謝辞",
};

const japanese = () => document.documentElement.lang.toLowerCase().startsWith("ja");

export function frontMatterText(key: keyof typeof STRINGS.en, n?: number): string {
  return STRINGS[japanese() ? "ja" : "en"][key].replace("{n}", String(n ?? ""));
}

export function sectionNameInPageLanguage(name: string): string | null {
  return japanese() ? SECTIONS_JA[name.replace(/^\d+[_-]?/, "")] ?? null : null;
}

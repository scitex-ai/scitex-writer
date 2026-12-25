/** Words for bringing a finished LaTeX paper into the project. English and Japanese. */
const STRINGS = {
  en: {
    button: "Import paper",
    buttonTitle: "Import a finished LaTeX paper (ZIP)",
    heading: "Import a finished paper",
    intro: "Choose the ZIP of your LaTeX paper. In Overleaf: Menu, then Download Source.",
    choose: "Choose ZIP",
    chooseOther: "Choose another ZIP",
    reading: "Reading the paper…",
    importing: "Importing…",
    found: "Found in {name}",
    title: "Title",
    authors: "Authors",
    abstract: "Abstract",
    sections: "Sections",
    references: "References",
    files: "Pictures and data",
    none: "not found",
    yes: "found",
    replaces: "These files of your project will be replaced or taken out ({n}):",
    copyKept: "A copy of each one is kept.",
    replacesNothing: "No file of your project will be replaced.",
    notes: "Please note",
    confirm: "Import",
    confirmReplace: "Replace and import",
    cancel: "Cancel",
    close: "Close",
    done: "Your paper is in the editor.",
    kept: "The earlier files are in the folder {place}",
    makePdf: "Make the PDF",
    failed: "That did not work. Your project is unchanged. Please try again.",
  },
  ja: {
    button: "論文を取り込む",
    buttonTitle: "書き上げたLaTeXの論文（ZIP）を取り込む",
    heading: "書き上げた論文を取り込む",
    intro: "LaTeXの論文のZIPを選んでください。Overleafでは「Menu」から「Download Source」を選びます。",
    choose: "ZIPを選ぶ",
    chooseOther: "別のZIPを選ぶ",
    reading: "論文を読んでいます…",
    importing: "取り込んでいます…",
    found: "{name} の内容",
    title: "題名",
    authors: "著者",
    abstract: "要旨",
    sections: "章",
    references: "文献",
    files: "図とデータ",
    none: "見つかりません",
    yes: "あり",
    replaces: "プロジェクトの次のファイルが置き換わるか、外れます（{n}件）：",
    copyKept: "どのファイルも、元のコピーを残します。",
    replacesNothing: "プロジェクトのファイルは置き換わりません。",
    notes: "ご確認ください",
    confirm: "取り込む",
    confirmReplace: "置き換えて取り込む",
    cancel: "やめる",
    close: "閉じる",
    done: "論文がエディターに入りました。",
    kept: "元のファイルは次のフォルダーにあります：{place}",
    makePdf: "PDFを作る",
    failed: "うまくいきませんでした。プロジェクトは元のままです。もう一度お試しください。",
  },
} as const;

/** What the server says, by its code; it sends the English itself. */
const SERVER_JA: Record<string, string> = {
  zip_broken: "このファイルはZIPではないか、壊れています。",
  zip_encrypted: "このZIPにはパスワードがかかっています。パスワードなしで作り直してください。",
  zip_unsafe_path: "このZIPには、プロジェクトの外に置かれるファイルがあります：{name}",
  zip_link: "このZIPには、ファイルの代わりにリンクが入っています：{name}",
  zip_twice: "このZIPには、同じ名前のファイルが2つあります：{name}",
  zip_too_many: "このZIPには、ファイルが{limit}個より多く入っています。",
  zip_too_large: "このZIPは{limit} MBを超えています。",
  zip_unpacks_too_large: "このZIPの中のファイルは、合わせて{limit} MBを超えています。",
  no_paper: "このZIPにはLaTeXの論文がありません。\\documentclass を含む .tex ファイルが見つかりません。",
  text_too_large: "この論文の文章は長すぎるため、取り込めません。",
  no_file: "ZIPファイルを選んでください。",
  compiling: "PDFを作成中です。終わるまでお待ちください。",
  not_possible: "論文を取り込めませんでした。プロジェクトは元のままです。",
  project_changed: "その間にプロジェクトが変わりました。何も置き換えていません。もう一度お試しください。",
  layout: "ページの体裁はSciTeX Writerのものになります。論文の体裁（{names}）は使いません。",
  reference_style: "文献の番号は、本文に出てくる順になります。論文のスタイルは {names} でした。",
  section_placed: "章「{names}」は、ファイル {place} に入ります。",
  left_out: "論文の次の設定は使いません：{names}",
  input_missing: "論文が読み込むファイルのうち、ZIPにないもの：{names}",
  picture_missing: "ZIPにない図：{names}",
  picture_format: "この形式では印刷できない図：{names}。PDFかPNGで保存し直してください。",
  bib_missing: "ZIPにない文献ファイル：{names}",
  references_written: "本文に書かれていた文献は、ファイル {names} に入ります。",
  title_missing: "題名が見つかりません。プロジェクトの題名はそのままです。",
  authors_missing: "著者が見つかりません。プロジェクトの著者はそのままです。",
  abstract_missing: "要旨が見つかりません。要旨は空になります。",
  title_note: "題名に付いていた注は外れます：{names}",
  other_papers: "ZIPの中の次の文書は取り込みません：{names}",
};

export type ImportPaperWord = keyof typeof STRINGS.en;

const isJapanese = (): boolean =>
  document.documentElement.lang.toLowerCase().startsWith("ja");

function filled(text: string, values: Record<string, string>): string {
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => values[name] ?? whole);
}

export function importPaperText(
  word: ImportPaperWord,
  values: Record<string, string> = {},
): string {
  return filled(STRINGS[isJapanese() ? "ja" : "en"][word], values);
}

/** The server's sentence `english`, in the language of the page. */
export function serverSentence(
  code: string,
  english: string,
  values: Record<string, string>,
): string {
  const japanese = SERVER_JA[code];
  return isJapanese() && japanese ? filled(japanese, values) : english;
}

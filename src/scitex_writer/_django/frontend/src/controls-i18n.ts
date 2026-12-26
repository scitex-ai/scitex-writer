/** Writer control copy follows the host's document language. */
const STRINGS = {
  en: {
    compileMode: "Compile mode", draft: "Draft (current section)", full: "Full (whole manuscript)",
    compilation: "Compilation", details: "Panel", status: "Status",
    draftHint: "Build the current section only, in draft mode. Fast iteration.",
    fullHint: "Build the whole manuscript, draft mode off. Slower, complete.",
    documentType: "Document type", section: "Section", hints: "Hints",
    importExport: "Import / Export", project: "Project Info", shortcuts: "Shortcuts",
    notSaved: "Not saved", copyLabel: "copy {n}",
    paperLanguage: "Language of the text", untranslated: "not translated",
    downloadWhole: "Download the whole PDF", downloadSection: "Download this section only (preview)",
    exampleNotInPdf: "Example, not in the PDF. Change its text or its file to use it.",
    caption: "Caption", captionDraft: "Caption. If empty: the name of the file.",
  },
  ja: {
    compileMode: "コンパイルモード", draft: "ドラフト（現在の節のみ）", full: "完全（全文）",
    compilation: "コンパイル", details: "詳細", status: "状態",
    draftHint: "選択した文書をドラフトモードでコンパイルします。",
    fullHint: "選択した文書をドラフトモードを無効にしてコンパイルします。",
    documentType: "文書の種類", section: "節", hints: "ヒント",
    importExport: "インポート / エクスポート", project: "プロジェクト情報", shortcuts: "ショートカット",
    notSaved: "未保存", copyLabel: "コピー{n}",
    paperLanguage: "本文の言語", untranslated: "未翻訳",
    downloadWhole: "全文のPDFをダウンロード", downloadSection: "この節だけをダウンロード（プレビュー）",
    exampleNotInPdf: "見本です。PDFには入りません。文か図表のファイルを変えると入ります。",
    caption: "図の説明", captionDraft: "図の説明。空のときはファイル名になります。",
  },
} as const;

export function controlsTranslate(key: keyof typeof STRINGS.en): string {
  return STRINGS[document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en"][key];
}

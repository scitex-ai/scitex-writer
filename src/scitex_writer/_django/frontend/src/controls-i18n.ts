/** Writer control copy follows the host's document language. */
const STRINGS = {
  en: {
    compileMode: "What the PDF is made of", draft: "This section only", full: "The whole paper", wholeDocument: "The whole document",
    chooseToWrite: "The PDF is made of all of it. Choose a section to write in it.",
    documentType: "Document type", section: "Section",
    importExport: "Import / Export",
    downloadWhole: "Download the whole PDF", downloadSection: "Download this section only (preview)",
    exampleNotInPdf: "Example, not in the PDF. Change its text or its file to use it.",
    paperLanguage: "Language of the text", untranslated: "not translated", stillIn: "still in {language}",
    caption: "Caption", captionDraft: "Caption. If empty: the name of the file.",
  },
  ja: {
    compileMode: "PDF にする範囲", draft: "この章だけ", full: "論文全体", wholeDocument: "この文書の全体",
    chooseToWrite: "全体を PDF にします。書くときは、章を選んでください。",
    documentType: "文書の種類", section: "章",
    importExport: "インポート / エクスポート",
    downloadWhole: "論文全体の PDF をダウンロード", downloadSection: "この章だけの PDF をダウンロード",
    exampleNotInPdf: "見本です。PDFには入りません。文か図表のファイルを変えると入ります。",
    paperLanguage: "本文の言語", untranslated: "訳文なし", stillIn: "{language}のまま",
    caption: "図の説明", captionDraft: "図の説明。空のときはファイル名になります。",
  },
} as const;

export function controlsTranslate(key: keyof typeof STRINGS.en): string {
  return STRINGS[document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en"][key];
}

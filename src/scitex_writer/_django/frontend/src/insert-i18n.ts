/** Words of the figures and tables beside the text: English and Japanese. */
const STRINGS = {
  en: {
    figures: "Figures of this paper",
    projectFigures: "Other figures of this project",
    drag: "Drag a card into the text: its number is put there.",
    dragProject: "Drag one into the text: it is added to the paper with its number.",
    connected: "Connected to FigRecipe",
    notConnected: "Save a figure in FigRecipe, and it appears here.",
    loading: "Loading…",
    noFigures: "No figures in this document yet.",
    noTables: "No tables in this document yet.",
    figuresFailed: "The figures could not be listed.",
    tablesFailed: "The tables could not be listed.",
    peopleFailed: "This could not be opened. Please open it again.",
    projectFailed: "The other figures of the project could not be listed.",
    noImage: "Its picture is missing. Add a picture with the same name as the figure.",
    noPreview: "This picture cannot be shown small.",
    broken: "This picture cannot be opened.",
    adding: "Adding…",
    notAdded: "This figure could not be added.",
    readOnly: "This text cannot be changed now. The figure is in the paper, its number was not put in.",
  },
  ja: {
    figures: "この論文の図",
    projectFigures: "プロジェクトにあるほかの図",
    drag: "カードを本文へドラッグすると、図表の番号が入ります。",
    dragProject: "本文へドラッグすると、論文に加わり、番号が入ります。",
    connected: "FigRecipe と接続済み",
    notConnected: "FigRecipe で図を保存すると、ここに出ます。",
    loading: "読み込み中…",
    noFigures: "この文書にはまだ図がありません。",
    noTables: "この文書にはまだ表がありません。",
    figuresFailed: "図の一覧を読み込めませんでした。",
    tablesFailed: "表の一覧を読み込めませんでした。",
    peopleFailed: "開けませんでした。もう一度開いてください。",
    projectFailed: "ほかの図の一覧を読み込めませんでした。",
    noImage: "画像がありません。図と同じ名前の画像を加えてください。",
    noPreview: "この画像は縮小表示できません。",
    broken: "この画像を開けません。",
    adding: "追加中…",
    notAdded: "この図を追加できませんでした。",
    readOnly: "この文はいま変更できません。図は論文に加わりましたが、番号は入れていません。",
  },
} as const;

export function insertText(key: keyof typeof STRINGS.en): string {
  const japanese = document.documentElement.lang.toLowerCase().startsWith("ja");
  return STRINGS[japanese ? "ja" : "en"][key];
}

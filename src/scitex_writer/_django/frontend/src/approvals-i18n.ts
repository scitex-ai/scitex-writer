/** Words for approving a version of a paper. English and Japanese. */
const WORDS = {
  en: {
    title: "Approval of the whole paper",
    approve: "Approve this version",
    takeBack: "Take my approval back",
    approved: "approved, {when}",
    open: "not yet",
    changed: "open again: changed since ({n} files)",
    all: "All authors have approved this version.",
    nobody: "Nobody has approved this version yet.",
    means:
      "It counts for the paper as it is now. After any change it is open again.",
    meanwhile:
      "The paper changed meanwhile. Nothing was approved: please look at it again.",
    unreadable:
      "A file of the paper cannot be read, so it cannot be approved now: {file}",
    notAuthor: "Only an author of this paper can approve it.",
    mayNot: "Only who may edit this paper can approve it here.",
    failed: "The approvals cannot be shown just now.",
    you: "You",
  },
  ja: {
    title: "論文全体の承認",
    approve: "この版でよい",
    takeBack: "承認を取り消す",
    approved: "承認済み（{when}）",
    open: "まだ",
    changed: "承認のあとに変わりました（{n} ファイル）",
    all: "著者全員が、この版を承認しました。",
    nobody: "この版は、まだだれも承認していません。",
    means:
      "いまの論文への承認です。あとで少しでも変わると、もう一度必要になります。",
    meanwhile:
      "そのあいだに論文が変わったので、承認していません。もう一度確かめてください。",
    unreadable: "読めないファイルがあるので、いまは承認できません：{file}",
    notAuthor: "承認できるのは、この論文の著者だけです。",
    mayNot: "ここで承認できるのは、この論文を編集できる人だけです。",
    failed: "いまは承認の様子を表示できません。",
    you: "あなた",
  },
};

export function approvalText(
  word: keyof (typeof WORDS)["en"],
  values: { n?: number; when?: string; file?: string } = {},
): string {
  const japanese = document.documentElement.lang.toLowerCase().startsWith("ja");
  return WORDS[japanese ? "ja" : "en"][word].replace(
    /\{(\w+)\}/g,
    (_, key: string) => String(values[key as keyof typeof values] ?? ""),
  );
}

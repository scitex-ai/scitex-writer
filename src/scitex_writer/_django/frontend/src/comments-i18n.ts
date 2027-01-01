/** What the comments beside the PDF say about themselves. */

const WORDS = {
  en: {
    here: "Comments are only in this window for now and are gone when you close it. To keep them, choose Export in the PDF menu.",
    saved: "Comments are kept with the paper. Everybody who works on it sees them.",
    saving: "Saving…",
    failed: "Not saved yet. The page tries again by itself: keep it open.",
    refused:
      "A comment could not be saved: the server did not accept it. To keep your words, choose Export in the PDF menu.",
    agent: "agent",
    you: "You",
    answer: "Answer",
    answerHere: "Your answer. It cannot be changed later.",
    send: "Send",
    earlier: "Marked on an earlier PDF. The place may have moved.",
    done: "Done",
    open: "Open again",
    placeholder: "Comment… (dictate with OS voice input)",
    empty: "No comments yet. To write one, open the PDF menu (☰), choose “Markup” and mark a place on the PDF.",
    deleteOwn: "Delete all your comments?",
    fresh: "new comments or answers",
    toPage: "Show this page of the PDF",
  },
  ja: {
    here: "コメントは、いまはこの画面だけにあります。閉じると消えます。残すには、PDF のメニューの「書き出す」を選ぶか、写してください。",
    saved: "コメントは論文と一緒に保存されます。この論文を一緒に書く人は、みな見られます。",
    saving: "保存しています…",
    failed: "まだ保存できていません。自動でもう一度送るので、この画面を閉じないでください。",
    refused:
      "保存できないコメントがあります（サーバーが受け付けませんでした）。残すには、PDF のメニューの「書き出す」を選んでください。",
    agent: "エージェント",
    you: "自分",
    answer: "返事を書く",
    answerHere: "返事を書く（送ったあとは直せません）",
    send: "送る",
    earlier: "前の PDF につけた印です。場所がずれていることがあります。",
    done: "対応済みにする",
    open: "未対応に戻す",
    placeholder: "コメントを書く（音声入力も使えます）",
    empty: "コメントはまだありません。PDF のメニュー（☰）で「書き込む」を選び、PDF に印をつけると書けます。",
    deleteOwn: "自分のコメントをすべて削除しますか？",
    fresh: "件の新しいコメント・返事",
    toPage: "PDF のこのページを開く",
  },
};

/** The menu's own English words are the keys; a word without an entry stays English. */
const LABELS_JA: Record<string, string> = {
  "On the PDF": "すること",
  "Select text": "文字を選ぶ",
  Markup: "書き込む",
  Review: "見直す",
  "Kind of comment": "コメントの種類",
  Highlight: "ハイライト",
  Claim: "主張",
  Question: "質問",
  Issue: "問題",
  "Citation needed": "引用が必要",
  "Figure check": "図の確認",
  "Method check": "方法の確認",
  "Mark with": "印の付け方",
  Box: "四角",
  Circle: "丸",
  Arrow: "矢印",
  Freehand: "手書き",
  "All comments": "コメント全体",
  "Delete all": "自分のコメントをすべて削除",
  "Delete comment": "コメントを削除",
  Export: "書き出す",
  "Paragraph proposals": "段落の変更案",
  "Propose a paragraph change": "段落の変更を提案",
  "Save the comment before proposing a change.": "コメントを保存してから提案してください。",
  "Original paragraph": "変更前",
  "Proposed paragraph": "変更案",
  "Submit proposal": "提案を送る",
  "Proposal saved for review": "提案を保存しました",
  "The manuscript changed. Review it and submit a new proposal.": "原稿が変わりました。本文を確認して再提案してください。",
  "Add a verified source for each new result before accepting.": "新しい結果の数字には確認済みの出どころが必要です。",
  "Could not open or save the proposal": "提案を開くか保存することができませんでした",
  "Awaiting review": "確認待ち",
  "Accepted revision": "採用した版",
  Rejected: "戻した案",
  "Source references": "出どころ",
  None: "なし",
  Close: "閉じる",
  "Read accepted section": "採用した節を読む",
  Show: "見る",
  Take: "採る",
  Taken: "採った案",
  "Show in the text": "本文で見る",
  "Leave as it was": "戻す",
  Next: "次へ",
  "Proposed changes in this section": "この章の変更案",
  "Not shown, because the paragraph has changed": "本文が変わったため出せない案",
  "The change was not taken. Please look at it again.": "変更は入りませんでした。もう一度確かめてください。",
};

const isJapanese = (): boolean =>
  document.documentElement.lang.toLowerCase().startsWith("ja");

export function labelText(english: string): string {
  return (isJapanese() && LABELS_JA[english]) || english;
}

export type CommentWord = keyof typeof WORDS.en;

export function commentText(word: CommentWord): string {
  return WORDS[isJapanese() ? "ja" : "en"][word];
}

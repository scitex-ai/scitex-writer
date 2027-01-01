/** Words for what changed since a person last read a section. English and Japanese. */
const WORDS = {
  en: {
    changedOne: "1 change since you last read",
    changed: "{n} changes since you last read",
    none: "Nothing has changed since you last read",
    lastRead: "You last read it as it was on {when}",
    show: "Show",
    list: "Changes of this section",
    all: "‹ All changes",
    overwritten: "Later changes replaced these words.",
    next: "Next change",
    read: "Read up to here",
    back: "Go back to the text of {when}",
    wentBack: "Done. The text you left is still in the list of changes.",
    typed: "The text changed just now. Please look at it again.",
    you: "You",
    agentOf: "AI of {name}",
    somebody: "Not known who",
    mayNot: "Who may edit this paper sees here what has changed.",
    failed: "The changes cannot be shown just now.",
    left: "…",
  },
  ja: {
    changedOne: "前回から 1 か所変わりました",
    changed: "前回から {n} か所変わりました",
    none: "前回から変わっていません",
    lastRead: "前回：{when} の文章まで、あなたが読みました",
    show: "見る",
    list: "この章の変更",
    all: "‹ 変更の一覧",
    overwritten: "このときの言葉は、あとの変更で置きかわりました。",
    next: "次の変更へ",
    read: "ここまで読んだ",
    back: "{when} の文章に戻す",
    wentBack: "戻しました。戻す前の文章も、変更の一覧に残っています。",
    typed: "たったいま文章が変わりました。もう一度確かめてください。",
    you: "あなた",
    agentOf: "{name} の AI",
    somebody: "だれが直したかは分かりません",
    mayNot: "この論文を編集できる人には、ここに変更が出ます。",
    failed: "いま、変更を出せません。",
    left: "…",
  },
} as const;

const japanese = (): boolean => document.documentElement.lang.toLowerCase().startsWith("ja");

export function sinceText(
  word: keyof (typeof WORDS)["en"],
  values: { n?: number; when?: string; name?: string } = {},
): string {
  return WORDS[japanese() ? "ja" : "en"][word].replace(/\{(\w+)\}/g, (_, key: string) =>
    String(values[key as keyof typeof values] ?? ""),
  );
}

export function dateText(at: number): string {
  return new Date(at * 1000).toLocaleString(japanese() ? "ja-JP" : "en-GB", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Words for a text that several write at the same time. English and Japanese. */
const WORDS = {
  en: {
    alsoHere: "Also here:",
    onlyReads: "You can read this paper, but not change it. To write in it, ask the person who invited you.",
    somebody: "Somebody",
    agent: "AI",
    agentOf: "AI of {name}",
    hideAgents: "Hide the cursors of AI agents",
    showAgents: "Show the cursors of AI agents",
    away: "The connection is cut. Your text is on this page, and is sent as soon as it is back.",
    unsaved: "The text cannot be saved just now. It is tried again and again; please leave this page open.",
    kept: "Another program changed this section at {time}, and some words are gone. The text before that is kept.",
    showKept: "Show the text before {time}",
    close: "Close",
    ended: "This text is not saved, and can only be copied from here.",
  },
  ja: {
    alsoHere: "ほかに開いている人：",
    onlyReads: "この論文は読めますが、書きかえはできません。書くには、招待した人に頼んでください。",
    somebody: "ほかの人",
    agent: "AI",
    agentOf: "{name} の AI",
    hideAgents: "AI のカーソルを隠す",
    showAgents: "AI のカーソルを出す",
    away: "接続が切れています。文章はこの画面にあります。つながると自動で送ります。",
    unsaved: "いま保存できません。自動でくり返し試しています。この画面を閉じないでください。",
    kept: "{time} に、ほかのプログラムがこの章を書きかえ、なくなった文章があります。書きかえる前の文章はとってあります。",
    showKept: "{time} より前の文章を見る",
    close: "閉じる",
    ended: "この文章は保存されていません。ここからコピーしてください。",
  },
} as const;

/** When a text was put aside: its name is that time, in nanoseconds. With the day when it was not today. */
export function timeOf(name: string): string {
  const at = new Date(Number(name.slice(0, 13)));
  const today = at.toDateString() === new Date().toDateString();
  const time = { hour: "numeric", minute: "2-digit", second: "2-digit" } as const;
  const how = today ? time : ({ month: "numeric", day: "numeric", ...time } as const);
  return at.toLocaleString(document.documentElement.lang || "en", how);
}

export function liveText(
  word: keyof (typeof WORDS)["en"],
  { name = "", time = "" }: { name?: string; time?: string } = {},
): string {
  const japanese = document.documentElement.lang.toLowerCase().startsWith("ja");
  return WORDS[japanese ? "ja" : "en"][word].replace("{name}", () => name).replace("{time}", () => time);
}

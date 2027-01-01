/** Words for telling us about a problem. English and Japanese. */
const STRINGS = {
  en: {
    button: "Tell us about this",
    help: "Need help?",
    title: "Tell us about a problem",
    explain:
      "This is the text for us. Nothing is sent yet. The text of your paper and the log are not in it. Change it as you like.",
    happened: "What happened:",
    message: "Message",
    when: "Time",
    version: "Version",
    browser: "Browser",
    back: "Back",
    go: "Copy and open the contact page",
    copied: "Copied. Paste it on the contact page and send it there.",
    copyYourself: "Copying did not work. Copy the text above, then open the",
    contact: "contact page",
  },
  ja: {
    button: "問題を知らせる",
    help: "困った時は",
    title: "問題を知らせる",
    explain:
      "お送りいただく文です。まだ何も送られていません。論文の文章とログは入っていません。自由に書き直せます。",
    happened: "起きたこと:",
    message: "表示された文",
    when: "時刻",
    version: "版",
    browser: "ブラウザー",
    back: "戻る",
    go: "コピーして、お問い合わせのページを開く",
    copied: "コピーしました。お問い合わせのページに貼り付けて、お送りください。",
    copyYourself: "コピーできませんでした。上の文をコピーして、こちらを開いてください:",
    contact: "お問い合わせ",
  },
} as const;

export function reportText(word: keyof typeof STRINGS.en): string {
  const page = document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en";
  return STRINGS[page][word];
}

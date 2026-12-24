/** Words for "this file was changed by somebody else". English and Japanese. */
const STRINGS = {
  en: {
    changed: "This file was changed somewhere else after you opened it.",
    changedByPerson: "{name} changed this file after you opened it.",
    changedByAi: "The AI changed this file after you opened it.",
    gone: "This file was deleted or renamed after you opened it.",
    kept: "Saving has stopped. Your text is still here, and this browser keeps it too.",
    notKept: "Saving has stopped. Your text is only on this screen. Do not close this page yet.",
    compare: "Compare",
    keepCopy: "Keep mine as a copy",
    takeTheirs: "Take theirs",
    saveAgain: "Save it again",
    giveUp: "Give up my text",
    sureTake: "Your own text will be gone. Take theirs?",
    sureGiveUp: "Your own text will be gone. Give it up?",
    sureYes: "Yes",
    cancel: "Cancel",
    close: "Close",
    newer: "This file was changed somewhere else. The newer text is shown now.",
    copied: 'Your text is saved as "{name}". The newer text is shown now.',
    copiedOnly: 'Your text is saved as "{name}".',
    tookTheirs: "The newer text is shown now.",
    restored: "Text that was not saved last time is shown, and saved now.",
    failed: "That did not work. Your text is unchanged. Please try again.",
    compareTitle: "Compare the two texts",
    theirs: "Theirs: what is saved now",
    mine: "Mine: you can change this text",
    legend: "Red is only in theirs, green is only in mine.",
    saveThis: "Save my side",
    back: "Back",
    notSaved: "Not saved",
    copyLabel: "copy {n}",
  },
  ja: {
    changed: "このファイルは、開いた後に別の場所で変更されました。",
    changedByPerson: "{name}さんが、開いた後にこのファイルを変更しました。",
    changedByAi: "AIが、開いた後にこのファイルを変更しました。",
    gone: "このファイルは、開いた後に削除されたか、名前が変わりました。",
    kept: "保存を止めています。自分の文章はこの画面に残っていて、ブラウザーにも保管しています。",
    notKept: "保存を止めています。自分の文章はこの画面にしかありません。まだこのページを閉じないでください。",
    compare: "比べる",
    keepCopy: "自分の文章をコピーとして残す",
    takeTheirs: "相手の文章を使う",
    saveAgain: "もう一度保存する",
    giveUp: "自分の文章を捨てる",
    sureTake: "自分の文章は消えます。相手の文章を使いますか？",
    sureGiveUp: "自分の文章は消えます。捨てますか？",
    sureYes: "はい",
    cancel: "やめる",
    close: "閉じる",
    newer: "このファイルは別の場所で変更されました。新しい文章を表示しています。",
    copied: "自分の文章を「{name}」として保存しました。新しい文章を表示しています。",
    copiedOnly: "自分の文章を「{name}」として保存しました。",
    tookTheirs: "新しい文章を表示しています。",
    restored: "前回保存できなかった文章を表示し、いま保存しています。",
    failed: "うまくいきませんでした。自分の文章はそのままです。もう一度お試しください。",
    compareTitle: "2つの文章を比べる",
    theirs: "相手の文章：いま保存されているもの",
    mine: "自分の文章：ここで直せます",
    legend: "赤は相手だけ、緑は自分だけにある部分です。",
    saveThis: "自分の側を保存する",
    back: "戻る",
    notSaved: "未保存",
    copyLabel: "コピー{n}",
  },
} as const;

export type ChangedFileWord = keyof typeof STRINGS.en;

export function changedFileText(
  word: ChangedFileWord,
  values: Record<string, string> = {},
): string {
  const japanese = document.documentElement.lang.toLowerCase().startsWith("ja");
  let text: string = STRINGS[japanese ? "ja" : "en"][word];
  for (const [name, value] of Object.entries(values)) {
    text = text.replace(`{${name}}`, () => value);
  }
  return text;
}

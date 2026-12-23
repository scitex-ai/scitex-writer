/**
 * One article bundle: show its texts, let the user change them, save.
 *
 * Everything from the article or the application is written with textContent
 * or as a text node, never as HTML. A sourced number is a chip that can be
 * moved or deleted but not typed over; that is a convenience only, the
 * application checks every number again when the text is saved.
 */

const WORDS = {
  en: {
    save: "Save", saving: "Saving…", pdf: "PDF of this version", version: "version", readOnly: "read only",
    loadFailed: "The article cannot be opened right now. Please try again later.",
    notFound: "This article does not exist, or you may not open it.",
    lead: "Lead",
    ask: "These numbers would no longer be in the article. Their evidence goes with them:",
    askYes: "Save without them", askNo: "Go back",
    saved: "Saved as version", removed: "No longer in the article, with their evidence:",
    differ: "The article was saved. But the application names other removed numbers than expected. Please compare the text with the version before. Expected:",
    differApp: "The application says:", none: "none",
    refused: "Not saved. Please look at the marked texts.",
    conflict: "Not saved. Your text is still here. Where somebody else changed a text, the current version stands below it.",
    conflictOpen: "Continue from the current version (discards your text)", now: "Current version",
    table: "Table", figure: "Figure", source: "source",
    forbidden: "Not saved. You may not change this article.",
    unknown: "It is not known whether this was saved. Your text is still here. Before you save again, open the article in a new tab and see whether there is a new version.",
    failed: "Not saved. Your text is still here. Please try again later.",
    tooLarge: "Not saved. The text is too long.",
    signedOut: "Not saved. Your text is still here. You may have been signed out: sign in again in a new tab, then save.",
  },
  ja: {
    save: "保存", saving: "保存しています…", pdf: "この版の PDF", version: "版", readOnly: "閲覧のみ",
    loadFailed: "いまは記事を開けません。しばらくしてから、もう一度お試しください。",
    notFound: "この記事はないか、開く権限がありません。",
    lead: "リード",
    ask: "次の数値が記事からなくなります。数値の根拠も一緒になくなります。",
    askYes: "なくして保存する", askNo: "戻る",
    saved: "保存しました。新しい版：", removed: "記事からなくなった数値と根拠：",
    differ: "記事は保存されました。ただし、なくなった数値の一覧が、予想と違います。前の版と見比べてください。予想：",
    differApp: "アプリの答え：", none: "なし",
    refused: "保存していません。印の付いた文を確かめてください。",
    conflict: "保存していません。書いた文は残っています。ほかの人が変えた文の下に、いまの版を表示しています。",
    conflictOpen: "いまの版から続ける（書いた文は消えます）", now: "いまの版",
    table: "表", figure: "図", source: "根拠",
    forbidden: "保存していません。この記事を変える権限がありません。",
    unknown: "保存できたかどうかを確認できません。書いた文は残っています。もう一度保存する前に、記事を新しいタブで開き、新しい版ができていないか確かめてください。",
    failed: "保存していません。書いた文は残っています。しばらくしてから、もう一度お試しください。",
    tooLarge: "保存していません。文が長すぎます。",
    signedOut: "保存していません。書いた文は残っています。ログインが切れているかもしれません。新しいタブでログインしてから、保存してください。",
  },
};
const say = (key) => WORDS[document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en"][key];
const $ = (id) => document.getElementById(id);

/** {{table:T1}}, {{claim:F01}}, or a printed number with its marker: 97.8[F03], 383億円[F01], ＋2.3%[F02].
 * A number is tried once, from its first digit, so that a long one cannot stop the page. */
const FIXED = /\{\{(?:table|figure):(?<float>[A-Za-z][A-Za-z0-9_-]*)\}\}|\{\{claim:(?<value>[A-Za-z][A-Za-z0-9_-]*)\}\}|(?<print>(?:(?<![\d,.億万兆])[＋+△▲−-]?\d[\d,.]*(?:[億万兆][\d,.]*)*[^\d\s[\]{}、。（）()]{0,8})?)\[(?<mark>[A-Za-z][A-Za-z0-9_-]*)\]/g;

let article = null;
let edits = [];
let busy = false;

function element(tag, text, className) {
  const made = document.createElement(tag);
  if (text !== undefined) made.textContent = text;
  if (className) made.className = className;
  return made;
}

/**
 * What a chip shows and explains; null for an ordinary bracketed word. A mark that follows
 * a word, not a number, stands for the evidence of the statement: its id says nothing to a reader.
 */
function chipWords({ float, value, print, mark }) {
  const own = (all, id) => (Object.hasOwn(all, id) ? all[id] : null);
  if (float) {
    const item = own(article.floats, float);
    return item && [`${say(item.kind)} ${float}`, item.caption];
  }
  const claim = own(article.claims, value ?? mark);
  return claim && [value ? claim.shown : print || say("source"), [claim.label, claim.source].filter(Boolean).join("\n")];
}

/** The text as nodes: plain text, and a chip for each number, table and figure of this article. */
function nodes(text) {
  const out = document.createDocumentFragment();
  let at = 0;
  for (const found of text.matchAll(FIXED)) {
    const words = chipWords(found.groups);
    if (!words) continue;
    out.append(text.slice(at, found.index));
    const chip = element("span", words[0], "article-number");
    chip.contentEditable = "false";
    chip.dataset.raw = found[0];
    chip.title = words[1];
    out.append(chip);
    at = found.index + found[0].length;
  }
  out.append(text.slice(at));
  return out;
}

/** The text as the application knows it, chips turned back into what they stand for. */
function plain(node) {
  let text = "";
  for (const child of node.childNodes) {
    if (child.nodeType === Node.TEXT_NODE) text += child.data;
    else if (child.dataset?.raw !== undefined) text += child.dataset.raw;
    else if (child.nodeName === "BR") text += "\n";
    else text += (child.nodeName === "DIV" && text && !text.endsWith("\n") ? "\n" : "") + plain(child);
  }
  return text; // as it is, special spaces too: an untouched text must not count as changed
}

function selected(field) {
  const selection = getSelection();
  if (!selection.rangeCount || !field.contains(selection.getRangeAt(0).commonAncestorContainer)) return null;
  return selection.getRangeAt(0);
}

function insert(field, text) {
  const range = selected(field);
  if (!range) return;
  range.deleteContents();
  const fresh = nodes(text);
  const last = fresh.lastChild;
  range.insertNode(fresh);
  if (last) range.setStartAfter(last);
  range.collapse(true);
  changed();
}

function editable(field) {
  field.contentEditable = "true";
  field.spellcheck = false;
  field.setAttribute("role", "textbox");
  field.setAttribute("aria-multiline", "true");
  const copy = (event) => {
    const range = selected(field);
    if (!range || range.collapsed) return;
    event.preventDefault();
    event.clipboardData.setData("text/plain", plain(range.cloneContents()));
    if (event.type === "cut") { range.deleteContents(); changed(); }
  };
  field.addEventListener("copy", copy);
  field.addEventListener("cut", copy);
  field.addEventListener("paste", (event) => {
    event.preventDefault(); // text only, whatever the clipboard holds
    insert(field, event.clipboardData.getData("text/plain").replaceAll("\r\n", "\n"));
  });
  field.addEventListener("drop", (event) => event.preventDefault());
  field.addEventListener("beforeinput", (event) => {
    if (event.inputType === "insertParagraph" || event.inputType === "insertLineBreak") {
      event.preventDefault();
      insert(field, "\n");
    } else if (event.inputType.startsWith("format")) event.preventDefault();
  });
  field.addEventListener("input", changed);
}

/** Changed texts. A trailing line break the browser adds for the caret does not count. */
function changes() {
  return edits
    .map((edit) => ({ ...edit, now: plain(edit.field) }))
    .filter((edit) => edit.now.replace(/\n+$/, "") !== edit.text.replace(/\n+$/, ""))
    .map((edit) => ({ item: edit.item, text: edit.now.replace(/\n+$/, "") }));
}

function changed() {
  const places = new Set(changes().map((change) => change.item));
  for (const edit of edits) edit.box.toggleAttribute("data-changed", places.has(edit.item));
  $("article-save").disabled = busy || !places.size;
}

function message(tone, ...parts) {
  const box = $("article-message");
  box.replaceChildren(...parts.map((part) => (typeof part === "string" ? element("p", part) : part)));
  box.dataset.tone = tone;
  box.hidden = !parts.length;
  if (parts.length) box.scrollIntoView({ block: "nearest" });
}

function numbers(ids) {
  const list = element("ul");
  for (const id of ids) {
    const claim = Object.hasOwn(article.claims, id) ? article.claims[id] : null;
    list.append(element("li", claim ? [claim.shown, claim.label].filter(Boolean).join("  ") : id));
  }
  if (!ids.length) list.append(element("li", say("none")));
  return list;
}

function button(words, act) {
  const made = element("button", words);
  made.type = "button";
  made.addEventListener("click", act);
  return made;
}

function show(data) {
  article = data;
  $("article-title").replaceChildren(nodes(data.title));
  $("article-about").textContent = `${data.issue}  ${say("version")} ${data.version}${data.can_edit ? "" : `  (${say("readOnly")})`}`;
  const pdf = $("article-pdf");
  pdf.hidden = !data.pdf_url;
  if (data.pdf_url) { pdf.href = data.pdf_url; pdf.textContent = say("pdf"); }
  edits = data.texts.map((entry) => {
    const box = element("section", undefined, "article-item");
    const heading = element("h2");
    heading.append(entry.item === "lead" ? say("lead") : nodes(entry.heading));
    heading.id = `heading-${entry.item.replace("/", "-")}`;
    const field = element("div", undefined, "article-text");
    field.append(nodes(entry.text));
    field.setAttribute("aria-labelledby", heading.id);
    if (data.can_edit) editable(field);
    box.append(heading, field);
    return { ...entry, box, field };
  });
  $("article-texts").replaceChildren(...edits.map((edit) => edit.box));
  const save = $("article-save");
  save.hidden = !data.can_edit;
  save.textContent = say("save");
  $("article").setAttribute("aria-busy", "false");
  changed();
}

async function load() {
  const response = await fetch(`data/${location.search}`, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(response.status === 404 ? "notFound" : "loadFailed");
  return response.json();
}

function clearMarks() {
  for (const edit of edits) {
    edit.box.removeAttribute("data-problem");
    edit.box.querySelectorAll(".article-problems, .article-now").forEach((node) => node.remove());
  }
}

function refused(problems) {
  for (const edit of edits) {
    const own = problems.filter((problem) => problem.item === edit.item);
    if (!own.length) continue;
    edit.box.dataset.problem = "";
    const list = element("ul", undefined, "article-problems");
    for (const problem of own) list.append(element("li", problem.reason));
    edit.box.append(list);
  }
  message("bad", say("refused"));
}

async function conflict(answer) {
  message("bad", say("conflict"), ...(answer.by_writer ? [] : [answer.reason]));
  let current;
  try { current = await load(); } catch { return; }
  for (const edit of edits) {
    const theirs = current.texts.find((entry) => entry.item === edit.item)?.text ?? "";
    if (theirs === edit.text) continue; // nobody else changed this one
    const now = element("div", undefined, "article-now");
    const text = element("div", undefined, "article-text");
    text.append(nodes(theirs));
    now.append(element("strong", say("now")), text);
    edit.box.append(now);
  }
  $("article-message").append(button(say("conflictOpen"), () => { show(current); message("good"); }));
}

async function saved(answer) {
  const before = article;
  const parts = [`${say("saved")} ${answer.version}`];
  if (answer.message) parts.push(answer.message);
  if (answer.removed_differ)
    parts.push(say("differ"), numbers(answer.expected_removed), say("differApp"), numbers(answer.removed_claims));
  else if (answer.removed_claims.length) parts.push(say("removed"), numbers(answer.removed_claims));
  try { show(await load()); } catch {
    // Saved, but the new version cannot be read: no second save on the old one.
    show({ ...before, can_edit: false });
    parts.push(say("loadFailed"));
  }
  message(answer.removed_differ ? "ask" : "good", ...parts);
}

function sending(on) {
  busy = on;
  for (const edit of edits) if (article.can_edit) edit.field.contentEditable = on ? "false" : "true";
  $("article-save").textContent = say(on ? "saving" : "save");
  changed();
}

async function save(confirmed = []) {
  if (busy) return;
  const request = {
    schema: "scitex-writer.article-bundle-save/v1", kind: "request",
    bundle_id: article.bundle_id, base_version: article.version, changes: changes(),
  };
  clearMarks();
  message("good");
  sending(true);
  let answer;
  let status = 0;
  try {
    const response = await fetch(`save/${location.search}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json", Accept: "application/json",
        "X-CSRFToken": document.querySelector('meta[name="writer-csrf-token"]').content,
      },
      body: JSON.stringify({ request, confirmed_removed: confirmed }),
    });
    status = response.status;
    answer = await response.json();
  } catch { answer = { error: status === 403 || status === 401 ? "signed_out" : "unknown" }; }
  sending(false);
  if (answer.kind === "saved") await saved(answer);
  else if (answer.kind === "refused") refused(answer.problems);
  else if (answer.kind === "conflict") await conflict(answer);
  else if (answer.kind === "forbidden") message("bad", say("forbidden"), ...(answer.by_writer ? [] : [answer.reason]));
  else if (answer.kind === "confirm")
    message("ask", say("ask"), numbers(answer.removed), button(say("askYes"), () => save(answer.removed)), button(say("askNo"), () => message("good")));
  else if (status === 401 || status === 403 || answer.error === "signed_out") message("bad", say("signedOut"));
  else if (status === 404) message("bad", say("notFound"));
  else message("bad", say({ unknown: "unknown", too_large: "tooLarge" }[answer.error] ?? "failed"));
}

$("article-save").addEventListener("click", () => save());
addEventListener("beforeunload", (event) => { if (article?.can_edit && changes().length) event.preventDefault(); });
load().then(show).catch((error) => {
  console.error("[Writer] the article cannot be shown:", error);
  $("article").setAttribute("aria-busy", "false");
  message("bad", say(error.message in WORDS.en ? error.message : "loadFailed"));
});

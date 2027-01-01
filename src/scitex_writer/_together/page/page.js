import * as monaco from "monaco-editor/esm/vs/editor/editor.api.js";
import * as Y from "yjs";
import { MonacoBinding } from "y-monaco";
import * as sync from "y-protocols/sync";
import * as aware from "y-protocols/awareness";
import * as enc from "lib0/encoding";
import * as dec from "lib0/decoding";

self.MonacoEnvironment = { getWorker: () => new Worker(URL.createObjectURL(new Blob([""]))) };
const COLORS = ["#b3541e", "#1f7a4d", "#5b4bb0", "#1f5fa8", "#a02c5a"];
const me = new URLSearchParams(location.search).get("name") || "?";
/** The number of the room. A page may merge only into the room it was in: see _room.py. */
const ROOM = 100;
/** What the server says about this person: the name, and whether they may write. */
const RIGHTS = 101;
/** Whether the text is in the file, as JSON. */
const SAVED = 102;
let saved = true;
const ENDED = {
  4400: "この画面は古くなりました。読み込み直してください",
  4403: "この論文を開く権利がなくなりました",
  4413: "一度に送れる量をこえました",
  4429: "この文章は、いま開いている人が多すぎます",
};
let mayWrite = null;
let doc, text, people, binding, room = "", number = null;
const color = COLORS[[...me].reduce((n, c) => n + c.charCodeAt(0), 0) % COLORS.length];
const editor = monaco.editor.create(document.querySelector("#text"), {
  value: "", language: "plaintext", wordWrap: "on", minimap: { enabled: false }, fontSize: 16, lineHeight: 42, automaticLayout: true, padding: { top: 18 } });
editor.getModel().setEOL(monaco.editor.EndOfLineSequence.LF);
const style = document.head.appendChild(document.createElement("style"));
const state = document.querySelector("#state");
let ws, wait = 500;
const message = (kind, fill) => { const e = enc.createEncoder(); enc.writeVarUint(e, kind); fill(e); return enc.toUint8Array(e); };
const send = (m) => ws?.readyState === 1 && ws.send(m);

/** A text of its own for each room. */
function begin() {
  // y-monaco leaves the cursors it drew: they would stand there without a name.
  binding?._decorations.forEach((drawn, shownIn) => shownIn.deltaDecorations(drawn, []));
  binding?.destroy();
  binding = null;
  people?.destroy();
  doc = new Y.Doc();
  text = doc.getText("text");
  people = new aware.Awareness(doc);
  people.setLocalStateField("user", { name: me, color });
  people.on("change", showPeople);
  const { doc: d, people: p } = { doc, people };
  p.on("update", ({ added, updated, removed }, origin) => {
    if (origin !== ws && d === doc) send(message(1, (e) => enc.writeVarUint8Array(e, aware.encodeAwarenessUpdate(p, [...added, ...updated, ...removed]))));
  });
  d.on("update", (u, origin) => { if (origin !== ws && d === doc) send(message(0, (e) => sync.writeUpdate(e, u))); });
}

/** Each person hides the agents' cursors on the own screen; their names stay above. */
const HIDDEN = "scitex-writer.agents-cursors-hidden";
let agentsHidden = localStorage.getItem(HIDDEN) === "1";
const agentsButton = document.querySelector("#agents");
agentsButton.onclick = () => {
  agentsHidden = !agentsHidden;
  localStorage.setItem(HIDDEN, agentsHidden ? "1" : "0");
  showPeople();
};

function showPeople() {
  const all = [...people.getStates()].filter(([, s]) => s.user);
  const hex = (c) => (/^#[0-9a-f]{6}$/i.test(c) ? c : "#555555");
  style.textContent = all.map(([id, { user }]) => `.yRemoteSelectionHead-${Number(id)}{border-color:${hex(user.color)}}
.yRemoteSelectionHead-${Number(id)}::after{content:${JSON.stringify(String(user.name))};background:${hex(user.color)}}${agentsHidden && user.agent ? `
.yRemoteSelectionHead-${Number(id)},.yRemoteSelection-${Number(id)}{display:none}` : ""}`).join("\n");
  agentsButton.hidden = !all.some(([, { user }]) => user.agent);
  agentsButton.textContent = agentsHidden ? "AI のカーソルを出す" : "AI のカーソルを隠す";
  document.querySelector("#who").replaceChildren(...all.map(([, { user }]) => Object.assign(document.createElement("b"), { textContent: user.name, style: `background:${hex(user.color)}` })));
}

/** The room is a new one and this page has a text of the old: both are shown, a person chooses. */
function showAside(mine) {
  if (mine === text.toString()) return;
  const line = document.querySelector("#aside");
  const done = () => { line.hidden = true; editor.updateOptions({ readOnly: !mayWrite }); };
  line.querySelector("[data-choice=mine]").hidden = !mayWrite;
  line.querySelector("[data-choice=theirs]").textContent = mayWrite ? "いまの文章を使う" : "閉じる";
  line.querySelector("p").textContent = mayWrite ? "部屋が新しくなりました。この画面にあった自分の文章です。どちらを使いますか？" : "書く権利がなくなりました。この画面にあった自分の文章です。コピーできます。";
  editor.updateOptions({ readOnly: true });
  line.querySelector("pre").textContent = mine;
  line.querySelector("[data-choice=theirs]").onclick = done;
  line.querySelector("[data-choice=mine]").onclick = () => { done(); editor.getModel().setValue(mine); };
  line.hidden = false;
}

const hexOf = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
let moved = false;

function open() {
  const mine = (ws = new WebSocket(`ws://${location.host}/write?name=${encodeURIComponent(me)}`));
  mine.binaryType = "arraybuffer";
  mine.onopen = () => { wait = 500; };
  mine.onmessage = ({ data }) => {
    const bytes = new Uint8Array(data);
    if (bytes[0] === RIGHTS) {
      const { write } = JSON.parse(new TextDecoder().decode(bytes.slice(1)));
      const lost = mayWrite === true && !write;
      mayWrite = write;
      editor.updateOptions({ readOnly: !write });
      if (lost && binding) {
        // What was typed last may have been refused: a clean copy, and the own text beside it.
        moved = true;
        begin();
        send(number); // the answer names all who are here
        send(message(0, (e) => sync.writeSyncStep1(e, doc)));
        people.setLocalState(people.getLocalState());
      }
      return;
    }
    if (bytes[0] === SAVED) {
      ({ saved } = JSON.parse(new TextDecoder().decode(bytes.slice(1))));
      document.querySelector("#unsaved").hidden = saved;
      return;
    }
    if (bytes[0] === ROOM) {
      saved = true; // the server says it again when it is not so
      document.querySelector("#unsaved").hidden = true;
      number = bytes;
      if (hexOf(bytes) !== room) {
        moved = room !== "";
        room = hexOf(bytes);
        begin();
      }
      send(bytes);
      send(message(0, (e) => sync.writeSyncStep1(e, doc)));
      people.setLocalState(people.getLocalState());
      return;
    }
    const d = dec.createDecoder(bytes);
    if (dec.readVarUint(d) === 1) return aware.applyAwarenessUpdate(people, dec.readVarUint8Array(d), mine);
    const answer = enc.createEncoder();
    enc.writeVarUint(answer, 0);
    const step = sync.readSyncMessage(d, answer, doc, mine);
    if (enc.length(answer) > 1) send(enc.toUint8Array(answer));
    if (step !== 1) return;
    state.textContent = `${me}の画面`;
    if (binding) return;
    const had = editor.getModel().getValue(); // with all that was typed until this moment
    binding = new MonacoBinding(text, editor.getModel(), new Set([editor]), people);
    // It draws a cursor when that moves; those who were here before are drawn now.
    binding._rerenderDecorations();
    if (moved) showAside(had);
    moved = false;
  };
  mine.onclose = ({ code }) => {
    if (ENDED[code]) {
      editor.updateOptions({ readOnly: true });
      state.textContent = "止まりました";
      people?.destroy();
      document.querySelector("#who").replaceChildren();
      agentsButton.hidden = true;
      style.textContent = ".yRemoteSelectionHead{display:none}";
      const line = document.querySelector("#ended");
      line.textContent = `${ENDED[code]}。この画面の文章は消えていません。コピーできます。`;
      line.hidden = false;
      return;
    }
    state.textContent = "切れました。つなぎ直しています"; setTimeout(open, wait + Math.random() * wait); wait = Math.min(wait * 2, 10000);
  };
}
addEventListener("beforeunload", (e) => {
  if (binding && mayWrite && (!saved || ws.readyState !== 1)) e.preventDefault();
});
open();
window.trial = { editor, monaco };

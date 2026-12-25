/**
 * "Link to source": turn a number typed in the manuscript into a claim.
 *
 * The researcher selects a number in the editor, picks the project file it
 * came from, and presses Link. The claim is registered through the existing
 * claim API (POST api/claims -> scitex-clew), and the number is replaced by
 * \vclaim{<name>}, so the compiled PDF prints the registered value and the
 * claim traces back to its file.
 *
 * One dialog, one primary action. The DOM and the network are injected so
 * the logic runs under node:test without a browser.
 */

export interface ParsedNumber {
  value: number;
  unit?: string;
}

export interface AddClaimBody {
  claim_id: string;
  claim_type: "value";
  value: { value: number; unit?: string };
  output_file: string;
  tex_file?: string;
  line_number?: number;
}

export interface AddClaimResult {
  success: boolean;
  error?: string;
  claim_id?: string;
  /** What the claim store says of the new claim, in its own words (for the log). */
  notices?: string[];
}

export interface LinkSourceDeps {
  listSources: () => Promise<string[]>;
  addClaim: (body: AddClaimBody) => Promise<AddClaimResult>;
}

export interface LinkTarget {
  selectedText: string;
  texFile?: string | null;
  lineNumber?: number;
}

const STRINGS = {
  en: {
    replaced: (text: string, value: string) =>
      `The text says “${text}”. It will be replaced by ${value}.`,
    unproven: (source: string) =>
      `Linked. The link cannot be proven yet, because no computation is recorded behind ${source}.`,
    close: "Close",
  },
  ja: {
    replaced: (text: string, value: string) =>
      `本文は「${text}」です。${value} に置き換わります。`,
    unproven: (source: string) =>
      `つなぎました。${source} を作った計算の記録がないため、このつながりはまだ証明できません。`,
    close: "閉じる",
  },
};

/**
 * A number as it stands in a line: 31.9, 1,234.5, -0.02, 1.2e-3. Not the "3"
 * of "Fig. 3a" or a part of "1.2.3"; a dash after a digit or a dash is a range.
 */
const NUMBER_IN_TEXT =
  /(?:(?<![\w.\-+−)\]}])[-+−])?(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+−]?\d+)?(?![A-Za-z0-9_])(?!\.\d)/g;

/** `start`..`end` of `line`, moved outwards so that it cuts no number in two. */
export function wholeNumbers(
  line: string,
  start: number,
  end: number,
): { start: number; end: number } {
  const whole = { start, end };
  for (const match of line.matchAll(NUMBER_IN_TEXT)) {
    const from = match.index;
    const to = from + match[0].length;
    if (from < start && start < to) whole.start = from;
    if (from < end && end < to) whole.end = to;
  }
  return whole;
}

/** The first number in `text` ("0.91", "-1.2e-3", "1,234", "87.5%"), or null. */
export function parseNumber(text: string): ParsedNumber | null {
  const match = /([-+−]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*(%)?/.exec(text);
  if (!match) return null;
  const value = Number(match[1].replace(/,/g, "").replace("−", "-"));
  if (!Number.isFinite(value)) return null;
  return match[2] ? { value, unit: "%" } : { value };
}

/** A claim name from the source file stem: "results/acc.json" -> "acc". */
export function suggestClaimName(sourcePath: string, taken: string[] = []): string {
  const stem = (sourcePath.split("/").pop() || "value").replace(/\.[^.]*$/, "");
  const base = stem.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "value";
  let name = base;
  for (let n = 2; taken.includes(name); n++) name = `${base}_${n}`;
  return name;
}

/** Claim names go into \vclaim{...}: a letter, then letters, digits or _. */
export function validClaimName(name: string): boolean {
  return /^[A-Za-z][A-Za-z0-9_]*$/.test(name);
}

export function buildClaimBody(
  name: string,
  number: ParsedNumber,
  sourcePath: string,
  target: LinkTarget,
): AddClaimBody {
  const value: AddClaimBody["value"] = { value: number.value };
  if (number.unit) value.unit = number.unit;
  const body: AddClaimBody = {
    claim_id: name,
    claim_type: "value",
    value,
    output_file: sourcePath,
  };
  if (target.texFile) body.tex_file = target.texFile;
  if (target.lineNumber) body.line_number = target.lineNumber;
  return body;
}

/** The LaTeX that replaces the selected number. */
export function claimMarkup(name: string): string {
  return `\\vclaim{${name}}`;
}

/**
 * Open the dialog. Resolves with the claim name once it is registered
 * (the caller then replaces the selection), or null when cancelled.
 */
export function openLinkSourceDialog(
  doc: Document,
  target: LinkTarget,
  deps: LinkSourceDeps,
): Promise<string | null> {
  const dialog = doc.createElement("dialog");
  dialog.className = "link-source-dialog";
  dialog.innerHTML = `
    <form method="dialog" class="link-source-form">
      <h3 class="link-source-title">Link to source</h3>
      <label>Value <input name="value" required autocomplete="off"></label>
      <label>Source file
        <input name="source" list="link-source-files" required autocomplete="off"
               placeholder="e.g. results/summary.json">
      </label>
      <datalist id="link-source-files"></datalist>
      <label>Name <input name="name" required autocomplete="off"></label>
      <p class="link-source-note" role="status" hidden></p>
      <p class="link-source-error" role="alert" hidden></p>
      <div class="link-source-actions">
        <button type="button" value="cancel" class="btn link-source-cancel">Cancel</button>
        <button type="submit" value="link" class="btn btn-primary link-source-link">Link</button>
      </div>
    </form>`;
  const form = dialog.querySelector("form") as HTMLFormElement;
  const field = (name: string) =>
    form.querySelector(`input[name="${name}"]`) as HTMLInputElement;
  const error = dialog.querySelector(".link-source-error") as HTMLElement;
  const linkButton = dialog.querySelector(".link-source-link") as HTMLButtonElement;
  const list = dialog.querySelector("datalist") as HTMLDataListElement;

  const number = parseNumber(target.selectedText);
  field("value").value = number
    ? `${number.value}${number.unit || ""}`
    : target.selectedText.trim();
  const words = STRINGS[doc.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en"];
  const note = dialog.querySelector(".link-source-note") as HTMLElement;
  const plain = (text: string) => text.trim().replace(/,(?=\d{3})/g, "").replace("−", "-");
  // What the author chose and what will stand there differ: said before anything is changed.
  const compare = () => {
    const parsed = parseNumber(field("value").value);
    const value = parsed ? `${parsed.value}${parsed.unit || ""}` : "";
    note.hidden = !parsed || plain(target.selectedText) === value;
    note.textContent = note.hidden ? "" : words.replaced(target.selectedText.trim(), value);
  };
  field("value").addEventListener("input", compare);
  compare();
  let nameEdited = false;
  field("name").addEventListener("input", () => (nameEdited = true));
  field("source").addEventListener("input", () => {
    if (!nameEdited) field("name").value = suggestClaimName(field("source").value);
  });

  deps
    .listSources()
    .then((files) => {
      for (const file of files) {
        const option = doc.createElement("option");
        option.value = file;
        list.appendChild(option);
      }
    })
    .catch(() => undefined); // typing a path still works

  const showError = (message: string) => {
    error.textContent = message;
    error.hidden = false;
  };

  return new Promise((resolve) => {
    const finish = (result: string | null) => {
      if (typeof dialog.close === "function") dialog.close();
      dialog.remove();
      resolve(result);
    };
    dialog.querySelector(".link-source-cancel")!.addEventListener("click", () => finish(null));
    dialog.addEventListener("cancel", () => finish(null));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const parsed = parseNumber(field("value").value);
      const source = field("source").value.trim();
      const name = field("name").value.trim();
      if (!parsed) return showError("Enter a number.");
      if (!source) return showError("Choose the file this number comes from.");
      if (!validClaimName(name))
        return showError("Name: start with a letter; use letters, digits or _ only.");
      linkButton.disabled = true;
      error.hidden = true;
      try {
        const result = await deps.addClaim(buildClaimBody(name, parsed, source, target));
        if (!result.success) return showError(result.error || "Could not link this number.");
        if (!result.notices?.some((notice) => notice.includes("NO_LINEAGE"))) return finish(name);
        // The number is linked and replaced now; the dialog stays to say what is missing.
        const said = doc.createElement("div");
        said.className = "link-source-form link-source-done";
        const sentence = doc.createElement("p");
        sentence.setAttribute("role", "status");
        sentence.textContent = words.unproven(source);
        const close = doc.createElement("button");
        close.type = "button";
        close.className = "btn btn-primary";
        close.textContent = words.close;
        close.addEventListener("click", () => finish(name));
        said.append(sentence, close);
        form.replaceWith(said);
        close.focus();
        resolve(name);
      } catch (exc) {
        showError(exc instanceof Error ? exc.message : String(exc));
      } finally {
        linkButton.disabled = false;
      }
    });
    doc.body.appendChild(dialog);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    field("source").focus();
  });
}

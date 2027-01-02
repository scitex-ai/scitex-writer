/**
 * Proposed changes inside the text: words that go out are red and struck
 * through, new ones green and underlined, with two buttons under the paragraph.
 * Nothing of it is in the text before a person takes it.
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import { apiGet, apiPost } from "./api";
import { applyProposal } from "./apply-proposal";
import { labelText as words } from "./comments-i18n";
import { type Place, placesOf, type Proposal } from "./proposed-places";

const ENDPOINT = "api/proposals";
const LOOK_AGAIN_MS = 30_000;
const REDRAW_MS = 150;
/** High enough for a finger. */
const ROW_PX = 52;

interface Zones {
  addZone(zone: object): string;
  removeZone(zone: string): void;
}

interface Row {
  zone: string;
  widget: { getId(): string; getDomNode(): HTMLElement; getPosition(): null };
}

export class ProposalsInText {
  private readonly line = document.createElement("div");
  private readonly said = document.createElement("span");
  private readonly first = document.createElement("button");
  private proposals: Proposal[] = [];
  private mayReview = false;
  private path: string | null = null;
  private asked = 0;
  private busy = false;
  private note = "";
  private redraw: number | null = null;
  private rows: Row[] = [];
  private places: Place[] = [];
  private readonly colours;

  constructor(
    private readonly editor: MonacoEditor,
    before: HTMLElement,
    private readonly drafts: {
      prepare(path: string): Promise<{ version?: string } | null>;
      refresh(path: string): Promise<boolean>;
    },
  ) {
    this.line.className = "since-read-line proposed-line";
    this.line.setAttribute("role", "status");
    this.line.hidden = true;
    this.first.type = "button";
    this.first.className = "btn btn-sm";
    this.first.textContent = words("Show");
    this.first.addEventListener("click", () => this.show(0));
    this.line.append(this.said, this.first);
    before.before(this.line);
    const monaco = editor.getEditor();
    this.colours = monaco?.createDecorationsCollection();
    monaco?.onDidChangeModelContent(() => {
      if (!this.proposals.length || this.redraw !== null) return;
      this.redraw = window.setTimeout(() => {
        this.redraw = null;
        this.draw();
      }, REDRAW_MS);
    });
    window.addEventListener("focus", () => void this.look());
    window.setInterval(() => {
      if (document.visibilityState === "visible") void this.look();
    }, LOOK_AGAIN_MS);
  }

  /** Another section is on the screen; null while none is. */
  opened(path: string | null): void {
    this.asked += 1;
    this.path = path;
    this.note = "";
    this.proposals = [];
    this.draw();
    void this.look();
  }

  /** From the list of proposals: to the first one in this section. */
  async showFirst(): Promise<void> {
    await this.look();
    this.show(0);
  }

  async look(): Promise<void> {
    if (!this.path || this.busy) return;
    const asked = ++this.asked;
    try {
      const review = await apiGet<{ proposals: Proposal[]; may_review: boolean }>(ENDPOINT);
      if (asked !== this.asked) return;
      this.proposals = review.proposals;
      this.mayReview = review.may_review;
      this.draw();
    } catch (error) {
      console.warn("[writer] the proposals could not be read", error);
    }
  }

  private mayWrite(): boolean {
    const monaco = this.editor.getEditor();
    return Boolean(monaco && !monaco.getRawOptions().readOnly);
  }

  private draw(): void {
    const monaco = this.editor.getEditor();
    const model = monaco?.getModel();
    if (!monaco || !model) return;
    const { places, lost } = this.path
      ? placesOf(this.editor.getValue(), this.path, this.proposals)
      : { places: [], lost: 0 };
    this.places = places;
    this.say(lost);
    const range = (from: number, to: number) => {
      const start = model.getPositionAt(from);
      const end = model.getPositionAt(to);
      return {
        startLineNumber: start.lineNumber, startColumn: start.column,
        endLineNumber: end.lineNumber, endColumn: end.column,
      };
    };
    this.colours?.set(places.flatMap(({ marks }) => marks.map((mark) => ({
      range: range(mark.from, mark.to),
      options: mark.kind === "gone"
        ? { description: "proposed-gone", inlineClassName: "proposed-gone" }
        : {
            description: "proposed-new",
            showIfCollapsed: true,
            // One line of the editor cannot hold a line break.
            after: { content: mark.text.replace(/\r?\n/g, " ↵ "), inlineClassName: "proposed-new" },
          },
    }))));
    monaco.changeViewZones((zones: Zones) => {
      for (const { zone, widget } of this.rows) {
        zones.removeZone(zone);
        monaco.removeOverlayWidget(widget);
      }
      this.rows = places.map((place, index) => {
        // The editor takes the clicks of a zone: the buttons lie over it.
        const node = this.row(place, index);
        const widget = {
          getId: () => `proposed-${place.proposal.id}`,
          getDomNode: () => node,
          getPosition: () => null,
        };
        monaco.addOverlayWidget(widget);
        const zone = zones.addZone({
          afterLineNumber: model.getPositionAt(place.to).lineNumber,
          heightInPx: ROW_PX,
          domNode: document.createElement("div"),
          onDomNodeTop: (top: number) => {
            node.style.top = `${top}px`;
            node.style.left = `${monaco.getLayoutInfo().contentLeft}px`;
          },
        });
        return { zone, widget };
      });
    });
  }

  private say(lost: number): void {
    const count = this.places.length;
    this.said.textContent = [
      this.note,
      count ? `${words("Proposed changes in this section")}: ${count}` : "",
      lost ? `${words("Not shown, because the paragraph has changed")}: ${lost}` : "",
    ].filter(Boolean).join("　");
    this.first.hidden = !count;
    this.line.hidden = !this.said.textContent;
  }

  private row(place: Place, index: number): HTMLElement {
    const { proposal } = place;
    const row = document.createElement("div");
    row.className = "proposed-row";
    row.style.height = `${ROW_PX}px`;
    if (this.mayReview && this.mayWrite()) {
      row.append(
        this.button("Take", "proposed-take", () => this.decide(() => this.apply(proposal))),
        this.button("Leave as it was", "proposed-leave", () => this.decide(async () => {
          await this.send(proposal.id, "reject");
        })),
      );
    }
    const who = document.createElement("span");
    who.className = "proposed-who";
    who.textContent = [proposal.agent ? "AI" : "", proposal.author, `${index + 1} / ${this.places.length}`]
      .filter(Boolean).join(" · ");
    row.append(who);
    if (this.places.length > 1)
      row.append(this.button("Next", "proposed-next", () => this.show((index + 1) % this.places.length)));
    return row;
  }

  private button(label: string, className: string, action: () => void): HTMLButtonElement {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `btn btn-sm ${className}`;
    button.textContent = words(label);
    button.disabled = this.busy;
    button.addEventListener("click", action);
    return button;
  }

  private show(index: number): void {
    const place = this.places[index];
    const model = this.editor.getEditor()?.getModel();
    if (place && model)
      this.editor.getEditor()?.revealLineInCenter(model.getPositionAt(place.from).lineNumber);
  }

  private async apply(proposal: Proposal): Promise<void> {
    const { id, path } = proposal;
    const ready = await this.drafts.prepare(path);
    if (!ready || this.path !== path || !this.mayWrite()) throw new Error("Section is not ready");
    let refreshed = false;
    let checkDraft = true;
    try {
      const decision = await applyProposal(id, ready.version);
      if (decision.id !== id || decision.state !== "accept" || !decision.applied_to_draft)
        throw new Error("The server did not confirm that it applied the proposal");
    } catch (error) {
      const { body, status } = error as { body?: { error?: string }; status?: number };
      // A refusal from Writer is definite. A transport or server failure may follow a write.
      checkDraft = !(body?.error && status !== undefined && status >= 400 && status < 500);
      throw error;
    } finally {
      if (checkDraft && this.path === path) refreshed = await this.drafts.refresh(path);
    }
    if (!refreshed && this.path === path) throw new Error("Could not refresh the draft");
  }

  private async send(id: string, decision: "reject"): Promise<void> {
    await apiPost(ENDPOINT, { id, decision }, undefined, { method: "PATCH" });
  }

  private async decide(action: () => Promise<void>): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    const path = this.path;
    this.asked += 1; // an answer on its way knows nothing of this decision
    this.note = "";
    this.draw();
    try {
      await action();
    } catch (error) {
      const { body } = error as { body?: { code?: string } };
      if (this.path === path) {
        this.note = words(body?.code === "missing_source"
          ? "Add a verified source for each new result before accepting."
          : "Please recheck the proposal and the draft.");
      }
      console.warn("[writer] could not confirm the proposal decision or refresh the draft", error);
    } finally {
      this.busy = false;
      await this.look();
      this.draw();
    }
  }
}

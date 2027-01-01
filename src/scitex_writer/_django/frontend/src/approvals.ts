/**
 * Who has approved this version of the whole paper, below what changed in a section.
 *
 * An approval is for one version: one changed letter, and it is open again.
 * The button approves the version that was asked for when this was drawn; when
 * the paper has changed meanwhile the server says no, and it is drawn anew.
 */

import { apiDelete, apiGet, apiPost } from "./api";
import { approvalText as words } from "./approvals-i18n";
import { dateText } from "./since-read-i18n";
import { proposalButton } from "./proposals";

interface Person {
  name: string;
  me: boolean;
  /** Null: this site does not know who the authors are. */
  author: boolean | null;
  approved: boolean;
  at: number | null;
  changed: string[];
}

interface Answer {
  version: string;
  people: Person[];
  all: boolean | null;
}

const WAY = "api/approvals";

export class Approvals {
  private box: HTMLElement | null = null;
  private asked = 0;

  constructor(private showProposals: () => void) {}

  render(box: HTMLElement): void {
    this.box = box;
    box.className = "approvals";
    void this.show(() => apiGet<Answer>(WAY));
  }

  private async show(ask: () => Promise<Answer>, note = ""): Promise<void> {
    const { box } = this;
    const asked = ++this.asked;
    try {
      const answer = await ask();
      if (box && asked === this.asked) this.draw(box, answer, note);
    } catch (error) {
      if (!box || asked !== this.asked) return;
      const { status, code, path } = refusal(error);
      if (code === "changed")
        return this.show(() => apiGet<Answer>(WAY), words("meanwhile"));
      if (code === "not_an_author") return this.show(() => apiGet<Answer>(WAY), words("notAuthor"));
      if (status !== 403) console.error("[writer] approvals", error);
      let said = words(status === 403 ? "mayNot" : "failed");
      if (code === "unreadable") said = words("unreadable", { file: path });
      box.replaceChildren(heading(), line(said, "approvals-note"));
    }
  }

  private draw(
    box: HTMLElement,
    { version, people, all }: Answer,
    note: string,
  ): void {
    const list = document.createElement("ul");
    list.append(...people.map(row));
    const mine = people.some(({ me, approved }) => me && approved);
    const press = document.createElement("button");
    press.type = "button";
    press.className = mine ? "btn btn-sm" : "btn btn-primary";
    press.textContent = words(mine ? "takeBack" : "approve");
    press.addEventListener("click", () => {
      press.disabled = true;
      void this.show(() =>
        mine ? apiDelete<Answer>(WAY) : apiPost<Answer>(WAY, { version }),
      );
    });
    box.replaceChildren(heading());
    if (note) box.append(line(note, "approvals-note", "status"));
    if (all) box.append(line(words("all"), "approvals-all"));
    if (people.length) box.append(list);
    else box.append(line(words("nobody"), "approvals-note"));
    box.append(press, line(words("means"), "approvals-note"));
    if (!box.nextElementSibling?.hasAttribute("data-paper-proposals")) {
      const proposals = proposalButton("Paragraph proposals", this.showProposals);
      proposals.setAttribute("data-paper-proposals", "");
      box.after(proposals);
    }
  }
}

function heading(): HTMLElement {
  const made = document.createElement("h3");
  made.textContent = words("title");
  return made;
}

function line(text: string, className: string, role = ""): HTMLElement {
  const made = document.createElement("p");
  made.className = className;
  made.textContent = text;
  if (role) made.setAttribute("role", role);
  return made;
}

function row({ name, me, approved, at, changed }: Person): HTMLElement {
  const made = document.createElement("li");
  const who = document.createElement("strong");
  who.textContent = me ? words("you") : name;
  const state = document.createElement("span");
  if (approved && at)
    state.textContent = words("approved", { when: dateText(at) });
  else if (changed.length)
    state.textContent = words("changed", { n: changed.length });
  else state.textContent = words("open");
  state.className = approved ? "is-approved" : "";
  made.append(who, state);
  if (changed.length) made.title = changed.join("\n");
  return made;
}

function refusal(error: unknown): {
  status?: number;
  code?: string;
  path?: string;
} {
  const { status, body } = error as {
    status?: number;
    body?: { code?: string; path?: string };
  };
  return { status, code: body?.code, path: body?.path };
}

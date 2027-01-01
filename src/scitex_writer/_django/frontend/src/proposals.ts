import { apiGet, apiPost } from "./api";
import { labelText as words } from "./comments-i18n";
import type { Proposal } from "./proposed-places";

interface Review {
  proposals: Proposal[];
  may_review: boolean;
}

const endpoint = "api/proposals";

export function proposalButton(label: string, action: () => void): HTMLButtonElement {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-sm";
  button.textContent = words(label);
  button.addEventListener("click", action);
  return button;
}

export function openProposals(
  section: { path: string; selected: string; base: string } | null,
  thread = "",
  closed: () => void = () => undefined,
  /** Opens the section where the change stands in colour: there it is taken. */
  showInText: (path: string) => void = () => undefined,
): void {
  const dialog = document.createElement("dialog");
  dialog.className = "writer-proposals";
  dialog.setAttribute("aria-label", words("Paragraph proposals"));
  const title = document.createElement("h2");
  title.textContent = words("Paragraph proposals");
  const note = document.createElement("p");
  note.setAttribute("role", "status");
  const list = document.createElement("div");
  const fields = document.createElement("fieldset");
  const [original, before] = field("Original paragraph", section?.selected ?? "");
  const [replacement, after] = field("Proposed paragraph", section?.selected ?? "");
  const close = proposalButton("Close", () => dialog.close());
  const base = section?.base;
  let busy = false;

  const send = proposalButton("Submit proposal", () => {
    if (!section) return;
    void run(async () => {
      await apiPost(endpoint, {
        base, path: section.path, before: before.value, after: after.value, thread,
      });
      after.value = "";
      await refresh();
      note.textContent = words("Proposal saved for review");
    });
  });
  const where = document.createElement("legend");
  where.textContent = section?.path.split("/").pop() ?? "";
  fields.append(where, original, replacement, send);
  fields.hidden = !section;
  dialog.append(title, close, note, fields, list);
  dialog.addEventListener("close", () => {
    dialog.remove();
    closed();
  }, { once: true });
  document.body.append(dialog);
  dialog.showModal();
  void run(refresh);

  async function run(action: () => Promise<void>): Promise<void> {
    if (busy) return;
    busy = true;
    fields.disabled = true;
    list.inert = true;
    note.textContent = "";
    try {
      await action();
    } catch (error) {
      const { body } = error as { body?: { code?: string } };
      note.textContent = words({
        stale_base: "The manuscript changed. Review it and submit a new proposal.",
        missing_source: "Add a verified source for each new result before accepting.",
      }[body?.code ?? ""] ?? "Could not open or save the proposal");
    } finally {
      busy = false;
      fields.disabled = !base;
      list.inert = false;
    }
  }

  async function refresh(): Promise<void> {
    const review = await apiGet<Review>(endpoint);
    const proposals = thread
      ? review.proposals.filter((proposal) => proposal.thread === thread)
      : review.proposals;
    list.replaceChildren(...proposals.map((proposal) => row(proposal, review.may_review)));
  }

  function row(proposal: Proposal, mayReview: boolean): HTMLElement {
    const result = document.createElement("article");
    const heading = document.createElement("h3");
    heading.textContent = [proposal.path.split("/").pop(), proposal.author].filter(Boolean).join(" · ");
    const status = document.createElement("p");
    status.textContent = words({
      pending: "Awaiting review", accept: "Taken", reject: "Rejected",
    }[proposal.state]);
    const claims = document.createElement("p");
    claims.textContent = [words("Source references"), proposal.claims.join(", ") || words("None")].join(" · ");
    result.append(heading, status, paragraph("Original paragraph", proposal.before),
      paragraph("Proposed paragraph", proposal.after), claims);
    if (proposal.state === "pending" && mayReview) {
      result.append(
        proposalButton("Show in the text", () => {
          dialog.close();
          showInText(proposal.path);
        }),
        // Also for a change whose paragraph is not in the text any more.
        proposalButton("Leave as it was", () => void run(async () => {
          await apiPost(endpoint, { id: proposal.id, decision: "reject" }, undefined, { method: "PATCH" });
          await refresh();
        })),
      );
    }
    if (proposal.revision) {
      const text = paragraph("Accepted revision", "");
      text.hidden = true;
      const query = new URLSearchParams({ revision: proposal.revision, path: proposal.path });
      result.append(proposalButton("Read accepted section", () => void run(async () => {
        const revision = await apiGet<{text: string}>(`${endpoint}?${query}`);
        text.querySelector("pre")!.textContent = revision.text;
        text.hidden = false;
      })), text);
    }
    return result;
  }
}

function field(label: string, value: string): [HTMLLabelElement, HTMLTextAreaElement] {
  const box = document.createElement("label");
  const input = document.createElement("textarea");
  input.rows = 3;
  input.maxLength = 24_000;
  input.value = value;
  box.append(words(label), input);
  return [box, input];
}

function paragraph(label: string, value: string): HTMLElement {
  const block = document.createElement("div");
  const heading = document.createElement("strong");
  heading.textContent = words(label);
  const content = document.createElement("pre");
  content.textContent = value;
  block.append(heading, content);
  return block;
}

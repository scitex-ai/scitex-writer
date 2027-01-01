/** Where the proposals of a section stand in its text, and what happens when one is taken. */

import { onlyPlace, proposedPieces } from "./proposed-words";

export interface Proposal {
  id: string;
  path: string;
  before: string;
  after: string;
  author: string;
  agent?: boolean;
  thread: string;
  claims: string[];
  state: "pending" | "accept" | "reject";
  revision: string;
}

/** Words that go out stand at from..to of the text; new ones are shown at `from`. */
export interface Mark {
  kind: "new" | "gone";
  from: number;
  to: number;
  text: string;
}

export interface Place {
  proposal: Proposal;
  from: number;
  to: number;
  marks: Mark[];
}

/** `lost`: open proposals whose paragraph is not in the text any more. */
export function placesOf(text: string, path: string, proposals: Proposal[]): { places: Place[]; lost: number } {
  const open = proposals.filter((proposal) => proposal.path === path && proposal.state === "pending");
  const places: Place[] = [];
  for (const proposal of open) {
    const from = onlyPlace(text, proposal.before);
    if (from < 0) continue;
    const marks: Mark[] = [];
    let at = from;
    for (const { kind, text: words } of proposedPieces(proposal.before, proposal.after)) {
      const to = kind === "new" ? at : at + words.length;
      if (kind !== "same") marks.push({ kind, from: at, to, text: words });
      at = to;
    }
    places.push({ proposal, from, to: from + proposal.before.length, marks });
  }
  places.sort((a, b) => a.from - b.from);
  return { places, lost: open.length - places.length };
}

export interface Taking {
  /** What was typed until now is in the file. */
  settled(): Promise<void>;
  decide(id: string, decision: "take" | "reopen"): Promise<void>;
  /** The text on the screen; null when another section is open or it may not be changed. */
  text(): string | null;
  /** Writes the words as an edit of this person; false when that was not possible. */
  write(from: number, to: number, words: string): boolean;
}

/** False: the paragraph changed meanwhile, and the proposal is open again. */
export async function take(proposal: Proposal, page: Taking): Promise<boolean> {
  await page.settled();
  try {
    await page.decide(proposal.id, "take");
  } catch (error) {
    // No word of the server came, or a gateway's error page: it may have kept
    // the yes, and the words are not in the text. It reopens only one's own yes.
    const { body } = error as { body?: Record<string, unknown> };
    if (!body?.error) await page.decide(proposal.id, "reopen").catch(() => undefined);
    throw error;
  }
  const from = onlyPlace(page.text() ?? "", proposal.before);
  if (from >= 0 && page.write(from, from + proposal.before.length, proposal.after)) return true;
  await page.decide(proposal.id, "reopen");
  return false;
}

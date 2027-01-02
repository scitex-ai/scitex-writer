/** Where the proposals of a section stand in its text. */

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

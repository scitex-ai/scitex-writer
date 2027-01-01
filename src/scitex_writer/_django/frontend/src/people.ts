/** The people of a paper: its authors, who is here now, and who has approved it. */

import { getFile } from "./api";
import { type Author, readAuthors } from "./front-matter";
import { peopleText as words } from "./people-i18n";
import { projectRefFromLocation, startPresence } from "./presence";

const AUTHORS = "00_shared/authors.tex";

export interface PeopleOptions {
  getDocType: () => string;
  renderApprovals: (box: HTMLElement) => void;
}

export function renderPeople(
  pane: HTMLElement,
  { getDocType, renderApprovals }: PeopleOptions,
): void {
  const authors = card(words("authors"));
  const approvals = document.createElement("section");
  pane.replaceChildren(authors, approvals);
  renderApprovals(approvals);
  void showAuthors(authors);
  // Who is here is known where a host keeps the paper for several people.
  const app = document.querySelector<HTMLElement>(".writer-app");
  const project = app?.dataset.appMode === "hub" ? projectRefFromLocation() : null;
  if (!project) return;
  const here = card(words("here"));
  const list = document.createElement("ul");
  list.dataset.presenceList = "";
  list.append(item(words("connecting")));
  here.append(list);
  approvals.before(here);
  startPresence(pane, project, getDocType());
}

async function showAuthors(box: HTMLElement): Promise<void> {
  let authors: Author[] = [];
  try {
    const { content } = await getFile(AUTHORS);
    authors = readAuthors(content)?.authors ?? [];
  } catch (error) {
    if ((error as { status?: number }).status !== 404) console.error("[writer] authors", error);
  }
  const list = document.createElement("ul");
  for (const { name, corresponding } of authors)
    if (name) list.append(item(name, corresponding ? words("corresponding") : ""));
  if (list.childElementCount) return box.append(list);
  const none = document.createElement("p");
  none.className = "approvals-note";
  none.textContent = words("noAuthors");
  box.append(none);
}

function card(title: string): HTMLElement {
  const made = document.createElement("section");
  made.className = "approvals people-card";
  const heading = document.createElement("h3");
  heading.textContent = title;
  made.append(heading);
  return made;
}

function item(name: string, note = ""): HTMLElement {
  const made = document.createElement("li");
  const who = document.createElement("strong");
  who.textContent = name;
  made.append(who);
  if (note) {
    const said = document.createElement("span");
    said.textContent = note;
    made.append(said);
  }
  return made;
}

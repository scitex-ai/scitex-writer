/**
 * Unsaved text, kept in the browser until it is on the server.
 *
 * A browser can be shared: the text belongs to the account that typed it, and
 * a page for another account never reads, shows or deletes it. When the page
 * does not know who is signed in, it keeps and shows nothing.
 *
 * Each page writes under its own key: two pages on one file must not overwrite
 * each other's text here either. A page that opens the file finds the newest
 * one of this account, and takes it over when it keeps or drops its own.
 */

import type { Draft, DraftStore } from "./save-queue";

const PREFIX = "writer-unsaved:";
const KEPT_FOR_MS = 7 * 24 * 60 * 60 * 1000;

type OpenStorage = () => Storage;
const browserStorage: OpenStorage = () => window.localStorage;

export class BrowserDrafts implements DraftStore {
  private readonly page = Math.random().toString(36).slice(2);
  /** Per file, the key of another page's text that this page shows. */
  private readonly taken = new Map<string, string>();

  /** `person` is an opaque word for the account; empty when it is not known. */
  constructor(
    private readonly person: string,
    private readonly project: string,
    private readonly storage: OpenStorage = browserStorage,
  ) {}

  keep(path: string, draft: Draft): boolean {
    if (!this.person) return false;
    try {
      this.storage().setItem(this.prefix(path) + this.page, JSON.stringify(draft));
      this.forgetTaken(path);
      return true;
    } catch {
      return false; // full, or turned off
    }
  }

  drop(path: string): void {
    if (!this.person) return;
    try {
      this.storage().removeItem(this.prefix(path) + this.page);
      this.forgetTaken(path);
    } catch {
      // Nothing can be stored, so nothing is there.
    }
  }

  latest(path: string): Draft | null {
    if (!this.person) return null;
    try {
      const storage = this.storage();
      let found: Draft | null = null;
      for (const key of keysOf(storage, this.prefix(path))) {
        const draft = readDraft(storage.getItem(key));
        if (!draft || (found && found.at >= draft.at)) continue;
        found = draft;
        this.taken.set(path, key);
      }
      return found;
    } catch {
      return null;
    }
  }

  private forgetTaken(path: string): void {
    const key = this.taken.get(path);
    this.taken.delete(path);
    if (key && key !== this.prefix(path) + this.page) this.storage().removeItem(key);
  }

  private prefix(path: string): string {
    return `${PREFIX}${JSON.stringify([this.person, this.project, path])}:`;
  }
}

/**
 * When the editor opens: texts older than seven days go, whoever they belong
 * to. So do those an earlier build stored without a person: nobody can be
 * shown them.
 */
export function removeOldDrafts(
  open: OpenStorage = browserStorage,
  now: () => number = Date.now,
): void {
  try {
    const storage = open();
    for (const key of keysOf(storage, PREFIX)) {
      const draft = readDraft(storage.getItem(key));
      const current = draft && now() - draft.at <= KEPT_FOR_MS;
      if (!current || !hasPerson(key)) storage.removeItem(key);
    }
  } catch {
    // Nothing can be stored, so nothing is there.
  }
}

/** The keys as they are now: removing one while counting would skip the next. */
function keysOf(storage: Storage, prefix: string): string[] {
  const all = Array.from({ length: storage.length }, (_, index) => storage.key(index));
  return all.filter((key): key is string => key !== null && key.startsWith(prefix));
}

/** The key names person, project and file; an earlier build left out the person. */
function hasPerson(key: string): boolean {
  try {
    const owner = JSON.parse(key.slice(PREFIX.length, key.lastIndexOf(":")));
    return Array.isArray(owner) && owner.length === 3 && Boolean(owner[0]);
  } catch {
    return false;
  }
}

function readDraft(stored: string | null): Draft | null {
  try {
    const draft = JSON.parse(stored ?? "null");
    if (typeof draft?.text !== "string") return null;
    return { ...draft, sent: Array.isArray(draft.sent) ? draft.sent : [], at: draft.at ?? 0 };
  } catch {
    return null;
  }
}

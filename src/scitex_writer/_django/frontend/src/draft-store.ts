/**
 * Unsaved text, kept in the browser until it is on the server.
 *
 * Each page writes under its own key: two pages on one file must not overwrite
 * each other's text here either. A page that opens the file finds the newest
 * one, and takes it over when it keeps or drops its own.
 */

import type { Draft, DraftStore } from "./save-queue";

export class BrowserDrafts implements DraftStore {
  private readonly page = Math.random().toString(36).slice(2);
  /** Per file, the key of another page's text that this page shows. */
  private readonly taken = new Map<string, string>();

  constructor(
    private readonly project: string,
    private readonly storage: () => Storage = () => window.localStorage,
  ) {}

  keep(path: string, draft: Draft): boolean {
    try {
      this.storage().setItem(this.prefix(path) + this.page, JSON.stringify(draft));
      this.forgetTaken(path);
      return true;
    } catch {
      return false; // full, or turned off
    }
  }

  drop(path: string): void {
    try {
      this.storage().removeItem(this.prefix(path) + this.page);
      this.forgetTaken(path);
    } catch {
      // Nothing can be stored, so nothing is there.
    }
  }

  latest(path: string): Draft | null {
    try {
      const storage = this.storage();
      let found: Draft | null = null;
      for (let index = 0; index < storage.length; index++) {
        const key = storage.key(index);
        if (!key?.startsWith(this.prefix(path))) continue;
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
    return `writer-unsaved:${JSON.stringify([this.project, path])}:`;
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

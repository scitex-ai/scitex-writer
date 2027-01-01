/**
 * Unsaved text, kept in the browser until it is on the server.
 *
 * A browser can be shared: the text belongs to the account that typed it, and
 * a page for another account never reads, shows or deletes it. When the page
 * does not know who is signed in, it keeps and shows nothing.
 *
 * Each page writes under its own key: two pages on one file must not overwrite
 * each other's text here either. A page that opens the file finds its own one,
 * else the newest of this account whose page has ended, and takes it over when
 * it shows it. The text of a page that still lives stays with that page.
 */

import type { Draft, DraftStore, Found } from "./save-queue";
import { livingPages } from "./draft-presence";
export { sayItLives } from "./draft-presence";
import {
  cancelKeptRecovery,
  offerRecovery,
  type KeptUpdate,
} from "./kept-recovery";

/**
 * Text of a shared one. Its words may be on the server already, so it is never
 * saved as it is. `state` has the letters the file lacked, with their numbers: brought into the
 * same room again, none of them comes twice.
 */
export interface SharedDraft extends Draft {
  room: string;
  state: string;
}

/** Words nobody knows a place for: they lie here until the person has chosen. */
export interface AskedDraft extends Draft {
  key: string;
  room?: string;
  state?: string;
}

const PREFIX = "writer-unsaved:";
/** Behind the name of the file: no file has such a name. */
const SHARED = "\n(shared)";
const ASKED = "\n(asked)";
/** The number of texts without a person that was told last. */
const NOBODYS = "writer-nobodys-texts";
/** Counted from the day its person was told of it. */
export const KEPT_FOR_MS = 7 * 24 * 60 * 60 * 1000;

type OpenStorage = () => Storage;
const browserStorage: OpenStorage = () => window.localStorage;

/** A kept text and the file it was typed into. */
export interface KeptFor extends Found {
  path: string;
}

export class BrowserDrafts implements DraftStore {
  readonly page = Math.random().toString(36).slice(2);
  /** Per file, the key of another page's text that this page shows. */
  private readonly taken = new Map<string, string>();

  /** `person` is an opaque word for the account; empty when it is not known. */
  constructor(
    private readonly person: string,
    private readonly project: string,
    private readonly storage: OpenStorage = browserStorage,
    /** Names this person had before: what lies there is found, nothing new goes there. */
    private readonly earlier: string[] = [],
    private readonly living: () => Promise<Set<string>> = livingPages,
  ) {}

  keep(path: string, draft: Draft): boolean {
    if (!this.person) return false;
    // Full: the words themselves have room more often than all that belongs to them.
    const { text, version, at, typedAt } = draft;
    for (const kept of [
      draft,
      { text, version, at, typedAt, sent: [], ask: true },
    ]) {
      try {
        this.storage().setItem(
          this.prefix(path) + this.page,
          JSON.stringify(kept),
        );
        this.forgetTaken(path);
        return true;
      } catch {
        // Full, or turned off.
      }
    }
    return false;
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

  /** The pages that are open. A browser that cannot say who lives: rather offered twice than never. */
  livingNow(): Promise<Set<string>> {
    return this.living().catch(() => new Set<string>());
  }

  async latest(path: string, ownOnly = false): Promise<Found | null> {
    if (!this.person) return null;
    try {
      const living = await this.livingNow();
      const storage = this.storage();
      const own = this.prefix(path) + this.page;
      let found: Found | null = null;
      for (const key of keysOf(storage, this.prefix(path))) {
        const draft = readDraft(storage.getItem(key));
        if (!draft) continue;
        if (key === own) return { ...draft, key };
        if (ownOnly || living.has(pageOf(key))) continue;
        if (!found || found.at < draft.at) found = { ...draft, key };
      }
      return found;
    } catch {
      return null;
    }
  }

  others(path: string): Found[] {
    if (!this.person) return [];
    try {
      const storage = this.storage();
      const own = this.prefix(path) + this.page;
      return keysOf(storage, this.prefix(path)).flatMap((key) => {
        const draft = key === own ? null : readDraft(storage.getItem(key));
        return draft ? [{ ...draft, key }] : [];
      });
    } catch {
      return []; // turned off
    }
  }

  /** Texts of this person for other files than `open`, whose page has ended. The newest first. */
  async elsewhere(open: string): Promise<KeptFor[]> {
    if (!this.person) return [];
    const living = await this.livingNow();
    try {
      const storage = this.storage();
      const all = keysOf(storage, PREFIX).flatMap((key) => {
        const [owner, draft] = [ownerOf(key), readDraft(storage.getItem(key))];
        if (!owner || !draft || living.has(pageOf(key))) return [];
        const [person, project, name] = owner;
        const path = name.split("\n")[0]; // written alone, together or asked about
        const mine =
          [this.person, ...this.earlier].includes(person) &&
          project === this.project;
        return mine && path !== open ? [{ ...draft, key, path }] : [];
      });
      return all.sort((a, b) => b.at - a.at);
    } catch {
      return []; // turned off
    }
  }

  /**
   * How many texts can be shown to nobody: an earlier build did not say whose they
   * are, or they cannot be read. 0 when that number was told before.
   */
  nobodys(): number {
    try {
      const storage = this.storage();
      const all = keysOf(storage, PREFIX);
      const count = all.filter(
        (key) => !ownerOf(key) || !readDraft(storage.getItem(key)),
      ).length;
      if (storage.getItem(NOBODYS) === String(count)) return 0;
      if (count) storage.setItem(NOBODYS, String(count));
      return count;
    } catch {
      return 0; // full or turned off
    }
  }

  /** The person knows of it: from now on its seven days are counted. */
  tell({ key }: Found): void {
    try {
      const storage = this.storage();
      const draft = JSON.parse(storage.getItem(key) ?? "null");
      if (draft)
        storage.setItem(key, JSON.stringify({ ...draft, told: Date.now() }));
    } catch {
      // It stays without a date, and so it stays.
    }
  }

  forget({ key, text }: Found): void {
    try {
      const storage = this.storage();
      if (readDraft(storage.getItem(key))?.text === text)
        storage.removeItem(key);
    } catch {
      // Nothing can be stored, so nothing is there.
    }
  }

  take(path: string, found: Found): void {
    this.taken.set(path, found.key);
  }

  keepShared(path: string, draft: SharedDraft): boolean {
    return this.keep(path + SHARED, draft);
  }

  dropShared(path: string): void {
    this.drop(path + SHARED);
  }

  /**
   * Words of earlier visits to a shared text go to a place of their own: what is
   * typed from now on, and its saving, does not touch them there. What a page of
   * `living` keeps stays with it. `own`: this page opens the file, and has left
   * what it kept of it before. `alone`: what was typed alone cannot go on by itself.
   */
  setAside(
    path: string,
    living: Set<string>,
    { own, alone }: { own: boolean; alone: boolean },
  ): void {
    if (!this.person) return;
    try {
      const storage = this.storage();
      const ended = (key: string) =>
        pageOf(key) === this.page ? own : !living.has(pageOf(key));
      const typed = keysOf(storage, this.prefix(path)).filter(
        (key) => alone || readDraft(storage.getItem(key))?.ask,
      );
      const all = [...keysOf(storage, this.prefix(path + SHARED)), ...typed];
      for (const key of all.filter(ended)) this.move(path, key);
      if (own)
        for (const key of keysOf(storage, this.prefix(path + ASKED)))
          this.untell(key);
    } catch {
      // Nothing can be stored, so nothing is there.
    }
  }

  askAbout(path: string, { key }: Found): void {
    try {
      this.move(path, key);
    } catch {
      // Nothing can be stored, so nothing is there.
    }
  }

  /** It is asked about from now on, and stays until the person has chosen. */
  private untell(key: string): void {
    const storage = this.storage();
    const { told, ...draft } = JSON.parse(storage.getItem(key) ?? "{}");
    if (told !== undefined) storage.setItem(key, JSON.stringify(draft));
  }

  private move(path: string, key: string): void {
    moveTo(
      this.storage(),
      key,
      this.prefix(path + ASKED) + Math.random().toString(36).slice(2),
    );
  }

  /** What was set aside for `path`, the newest first. */
  asked(path: string): AskedDraft[] {
    if (!this.person) return [];
    try {
      const storage = this.storage();
      // Under an earlier name: what a full browser had no room to bring over.
      const older = this.earlier.flatMap((name) =>
        ["", SHARED, ASKED].map((kind) => this.prefix(path + kind, name)),
      );
      const places = [this.prefix(path + ASKED), ...older];
      const all = places
        .flatMap((place) => keysOf(storage, place))
        .flatMap((key) => {
          const draft = readDraft(storage.getItem(key));
          if (draft?.room && draft.state) {
            const { room, state } = draft;
            offerRecovery(draft, () => {
              try {
                const current = readDraft(storage.getItem(key));
                return current?.room === room && current?.state === state;
              } catch {
                return false;
              }
            });
          }
          return draft ? [{ ...draft, key }] : [];
        });
      return all.sort((one, other) => other.at - one.at);
    } catch {
      return [];
    }
  }

  /** Retire the update in shared storage before acting on the draft's text. */
  withdrawRecovery(kept: AskedDraft): boolean {
    if (!kept.room || !kept.state) return true;
    try {
      const storage = this.storage();
      const current = readDraft(storage.getItem(kept.key));
      if (current?.room === kept.room && current.state === kept.state) {
        const { room, state, ...textDraft } = current;
        storage.setItem(kept.key, JSON.stringify(textDraft));
      }
      cancelKeptRecovery(kept);
      return true;
    } catch {
      return false;
    }
  }

  /** A text to be asked about, which began from `began`. Null: the browser does not keep it. */
  putBeside(path: string, text: string, began: string): AskedDraft | null {
    if (!this.person) return null;
    const empty = { text, sent: [], at: 0, key: "" };
    return this.changeAsked(this.beside(path, empty), text, began);
  }

  /** The same text under a name of its own, which holds nothing until it is changed. */
  beside(path: string, kept: AskedDraft): AskedDraft {
    return {
      ...kept,
      key: this.prefix(path + ASKED) + Math.random().toString(36).slice(2),
    };
  }

  /** Under a name of its own: what happens to the words it had before does not touch it any more. */
  renamed(path: string, kept: AskedDraft): AskedDraft {
    const key = this.prefix(path + ASKED) + Math.random().toString(36).slice(2);
    try {
      moveTo(this.storage(), kept.key, key);
      return this.storage().getItem(key) === null ? kept : { ...kept, key };
    } catch {
      return kept;
    }
  }

  /** The person went on writing in it; `began` is what it was compared with. Null: there is no room. */
  changeAsked(
    { key, version }: AskedDraft,
    text: string,
    began: string,
  ): AskedDraft | null {
    const draft = {
      text,
      version,
      at: Date.now(),
      typedAt: Date.now(),
      sent: [],
      began,
    };
    try {
      this.storage().setItem(key, JSON.stringify(draft));
      return { ...draft, key };
    } catch {
      return null;
    }
  }

  dropAsked({ key }: AskedDraft): void {
    try {
      this.storage().removeItem(key);
    } catch {
      // Nothing can be stored, so nothing is there.
    }
  }

  private forgetTaken(path: string): void {
    const key = this.taken.get(path);
    this.taken.delete(path);
    if (key && key !== this.prefix(path) + this.page)
      this.storage().removeItem(key);
  }

  private prefix(path: string, person = this.person): string {
    return `${PREFIX}${JSON.stringify([person, this.project, path])}:`;
  }
}

/**
 * When the editor opens: what this person kept under an earlier name comes under the
 * one of now. It is asked about, never saved by itself.
 */
export function bringOverDrafts(
  person: string,
  earlier: string[],
  open: OpenStorage = browserStorage,
): void {
  if (!person) return;
  try {
    const storage = open();
    for (const key of keysOf(storage, PREFIX)) {
      const [owner, project, name] = ownerOf(key) ?? [];
      if (!owner || owner === person || !earlier.includes(owner)) continue;
      const path = name.split("\n")[0]; // without what stands behind the name of the file
      const place = `${PREFIX}${JSON.stringify([person, project, path + ASKED])}:`;
      storage.setItem(
        place + Math.random().toString(36).slice(2),
        storage.getItem(key) ?? "",
      );
      storage.removeItem(key); // it is stored under the new name
    }
  } catch {
    // Full: the rest stays where it is, and is found there (`asked`).
  }
}

/**
 * When the editor opens: a text goes seven days after its person was told of it,
 * never by the clock alone, and never from a page that is open.
 */
export async function removeOldDrafts(
  open: OpenStorage = browserStorage,
  now: () => number = Date.now,
  living: () => Promise<Set<string>> = livingPages,
): Promise<void> {
  try {
    const pages = await living();
    const storage = open();
    for (const key of keysOf(storage, PREFIX)) {
      const draft = readDraft(storage.getItem(key));
      const over =
        draft?.told !== undefined && now() - draft.told > KEPT_FOR_MS;
      if (over && !pages.has(pageOf(key))) storage.removeItem(key);
    }
  } catch {
    // Nothing can be stored, so nothing is there.
  }
}

function moveTo(storage: Storage, key: string, place: string): void {
  const kept = storage.getItem(key);
  if (kept === null) return; // it was moved just now
  try {
    storage.setItem(place, kept);
    storage.removeItem(key);
  } catch {
    storage.removeItem(key); // full: it has room where it was
    try {
      storage.setItem(place, kept);
    } catch {
      storage.setItem(key, kept); // the longer name has not: the next visit asks
    }
  }
}

/** The keys as they are now: removing one while counting would skip the next. */
function keysOf(storage: Storage, prefix: string): string[] {
  const all = Array.from({ length: storage.length }, (_, index) =>
    storage.key(index),
  );
  return all.filter(
    (key): key is string => key !== null && key.startsWith(prefix),
  );
}

/** The key names person, project and file; an earlier build left out the person. */
function ownerOf(key: string): string[] | null {
  try {
    const owner = JSON.parse(key.slice(PREFIX.length, key.lastIndexOf(":")));
    return Array.isArray(owner) && owner.length === 3 && owner[0]
      ? owner
      : null;
  } catch {
    return null;
  }
}

const pageOf = (key: string): string => key.slice(key.lastIndexOf(":") + 1);

function readDraft(
  stored: string | null,
): (Draft & Partial<KeptUpdate> & { told?: number }) | null {
  try {
    const draft = JSON.parse(stored ?? "null");
    if (typeof draft?.text !== "string") return null;
    return {
      ...draft,
      sent: Array.isArray(draft.sent) ? draft.sent : [],
      at: draft.at ?? 0,
    };
  } catch {
    return null;
  }
}

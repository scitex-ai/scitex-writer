/**
 * Text this person typed into another file than the open one, whose page ended
 * before it was saved. Opening that file shows it; until then nobody would know.
 * A file that was renamed or removed is never opened again under its name.
 */

import type { BrowserDrafts, KeptFor } from "./draft-store";
import { withMissing } from "./missing-words";
import type { FileServer } from "./save-queue";

export interface Elsewhere extends KeptFor {
  /** There is no file of this name any more. */
  gone: boolean;
}

export class KeptElsewhere {
  private readonly told = new Set<string>();

  constructor(
    private readonly drafts: BrowserDrafts,
    private readonly server: Pick<FileServer, "read">,
  ) {}

  /** The next text to tell the person about, until it was `seen`. Null when there is none, or not now. */
  async next(open: string): Promise<Elsewhere | null> {
    for (const kept of await this.drafts.elsewhere(open)) {
      if (this.told.has(kept.key)) continue;
      let theirs;
      try {
        theirs = await this.server.read(kept.path);
      } catch (error) {
        if (answered(error)) continue; // this file only
        return null; // another time
      }
      // It lay here before the server was asked. The words of a shared text stand there beside those of others.
      if (theirs && (theirs.content === kept.text || !tells(theirs.content, kept))) {
        this.drafts.forget(kept);
        continue;
      }
      return { ...kept, gone: theirs === null };
    }
    return null;
  }

  /** The line that names it was in front of the person: its days are counted now. */
  seen(kept: KeptFor): void {
    this.told.add(kept.key);
    this.drafts.tell(kept);
  }

  /** Texts of which nobody can say whose they are, to be told once; else 0. */
  nobodys(): number {
    return this.drafts.nobodys();
  }

  /** The text is safe somewhere else now. */
  done(kept: KeptFor): void {
    this.drafts.forget(kept);
  }
}

/** The file lacks words of the kept text, or that one deleted some: as when its file is open. */
function tells(stored: string, kept: KeptFor): boolean {
  const { missing, shorter } = withMissing(stored, kept.text, kept.began);
  return missing || shorter;
}

/** The server said no to this one file; it is there, and this person is signed in. */
function answered(error: unknown): boolean {
  const { status, signedOut } = (error ?? {}) as { status?: number; signedOut?: boolean };
  return typeof status === "number" && !signedOut;
}

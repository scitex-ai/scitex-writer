/** Reading and saving one file over the Writer API, for the save queue. */

import { HttpError, getFile, saveFile, signHold } from "./api";
import type { Hold, HoldServer } from "./editing-now";
import { liveText } from "./live-i18n";
import {
  FileBusyError,
  SaveRefusedError,
  FileChangedError,
  FileInUseError,
  NO_FILE,
  type FileServer,
  type StoredFile,
} from "./save-queue";

/** One save goes at a time, so a request that never ends would stop them all. */
const GIVE_UP_AFTER_MS = 20000;

/** Paths that were opened in another language than the original's. */
export const languageOfText = new Map<string, string>();

/** Files that the first save makes, and the one whose words they begin with. */
export const beginsWith = new Map<string, string>();

async function stored(path: string, withBase = false): Promise<StoredFile | null> {
  try {
    const { content, version, changed_at: at, proposal_base: proposalBase } =
      await getFile(path, giveUp(), withBase);
    return { content, version, changedAt: at ? at * 1000 : undefined, proposalBase: proposalBase ?? undefined };
  } catch (error) {
    if (error instanceof HttpError && error.status === 404) return null;
    throw error;
  }
}

export const fileServer: FileServer = {
  async read(path, withBase) {
    const there = await stored(path, withBase);
    const first = beginsWith.get(path);
    if (there || !first) return there;
    const words = await stored(first);
    return words && { content: words.content, version: NO_FILE };
  },

  async save(path, content, version) {
    try {
      const language = languageOfText.get(path);
      const saved = await saveFile(path, content, version, giveUp(), language);
      beginsWith.delete(path);
      return saved.version;
    } catch (error) {
      if (!(error instanceof HttpError)) throw error;
      const { code, changed_by: changedBy } = error.body;
      if (code === "file_changed") {
        throw new FileChangedError((changedBy as FileChangedError["changedBy"]) ?? {});
      }
      if (code === "file_busy") throw new FileBusyError();
      if (code === "runtime_closed") throw new SaveRefusedError(String(error.body.error));
      if (code === "only_reads") throw new SaveRefusedError(liveText("onlyReads"));
      if (code === "file_in_use") throw new FileInUseError(error.body.in_use as Hold);
      throw error;
    }
  },
};

export const holdServer: HoldServer = {
  async sign(path, sign) {
    try {
      return await signHold(path, sign, giveUp());
    } catch (error) {
      // No right to write, no such file, or a server without holds.
      // A 403 without the reason of the Writer is a token that counts no more.
      if (error instanceof HttpError) {
        if ([400, 404].includes(error.status)) return null;
        if (error.status === 403 && "error" in error.body) return null;
      }
      throw error;
    }
  },
};

function giveUp(): AbortSignal {
  return AbortSignal.timeout(GIVE_UP_AFTER_MS);
}

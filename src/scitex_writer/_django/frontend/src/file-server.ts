/** Reading and saving one file over the Writer API, for the save queue. */

import { HttpError, getFile, saveFile } from "./api";
import {
  FileBusyError,
  FileChangedError,
  type FileServer,
} from "@scitex/sdk/ui/file-saving";

/** One save goes at a time, so a request that never ends would stop them all. */
const GIVE_UP_AFTER_MS = 20000;

export const fileServer: FileServer = {
  async read(path) {
    try {
      const { content, version } = await getFile(path, giveUp());
      return { content, version };
    } catch (error) {
      if (error instanceof HttpError && error.status === 404) return null;
      throw error;
    }
  },

  async save(path, content, version) {
    try {
      return (await saveFile(path, content, version, giveUp())).version;
    } catch (error) {
      if (!(error instanceof HttpError)) throw error;
      const { code, changed_by: changedBy } = error.body;
      if (code === "file_changed") {
        throw new FileChangedError((changedBy as FileChangedError["changedBy"]) ?? {});
      }
      if (code === "file_busy") throw new FileBusyError();
      throw error;
    }
  },
};

function giveUp(): AbortSignal {
  return AbortSignal.timeout(GIVE_UP_AFTER_MS);
}

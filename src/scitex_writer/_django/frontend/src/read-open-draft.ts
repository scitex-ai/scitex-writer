import type { StoredFile } from "./save-queue";

/** Read the remote draft. An unavailable server leaves the open draft alone. */
export async function readOpenDraft(
  read: () => Promise<StoredFile | null>,
): Promise<StoredFile | null | undefined> {
  try {
    return await read();
  } catch {
    return undefined;
  }
}

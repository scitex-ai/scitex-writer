import type { LiveText } from "./live-text";
import type { SaveQueue } from "./save-queue";

/** How long leaving a text, or a compile, waits for the shared text's save. */
export const SHARED_SAVE_MS = 5000;

/** What was typed until now is saved, or known not to be. */
export async function settleDraft(
  live: Pick<LiveText, "settled"> | null,
  queue: Pick<SaveQueue, "unsaved" | "flush">,
): Promise<void> {
  if (live) await live.settled(SHARED_SAVE_MS);
  if (queue.unsaved) await queue.flush();
}

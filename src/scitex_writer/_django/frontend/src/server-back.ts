/** A server that is away while a page opens: the page waits for it, and nobody has to load it again. */

import { HttpError } from "./api";

const FIRST_PAUSE_MS = 1000;
const LONGEST_PAUSE_MS = 5000;
/** What stands before a server says so when the server itself does not answer. */
const NOBODY_BEHIND = [502, 503, 504];

export function isAway(error: unknown): boolean {
  if (!(error instanceof HttpError)) return error instanceof TypeError; // `fetch` had no answer
  const { status } = error;
  return NOBODY_BEHIND.includes(status) || (status >= 520 && status < 530);
}

/** What `ask` answers in the end. Another failure than an absence is thrown. */
export async function untilBack<T>(ask: () => Promise<T>, onAway: () => void = () => {}): Promise<T> {
  for (let pause = FIRST_PAUSE_MS; ; pause = Math.min(pause * 2, LONGEST_PAUSE_MS)) {
    try {
      return await ask();
    } catch (error) {
      if (!isAway(error)) throw error;
    }
    onAway();
    await pauseOrOnline(pause);
  }
}

export function pauseOrOnline(ms: number = FIRST_PAUSE_MS): Promise<void> {
  return new Promise((resolve) => {
    const go = () => {
      window.clearTimeout(timer);
      window.removeEventListener("online", go);
      resolve();
    };
    const timer = window.setTimeout(go, ms);
    window.addEventListener("online", go);
  });
}

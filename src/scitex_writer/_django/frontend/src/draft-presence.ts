/** Identify which browser pages still own their local drafts. */
const LIVES = "writer-page:";
const WHO = "who";
const ANSWERS_WITHIN_MS = 300;

/** A lock ends with its page, killed or not. */
export async function livingPages(): Promise<Set<string>> {
  if (!navigator.locks) return answeringPages();
  const held = (await navigator.locks.query()).held ?? [];
  const names = held.map((lock) => lock.name ?? "");
  return new Set(
    names
      .filter((name) => name.startsWith(LIVES))
      .map((name) => name.slice(LIVES.length)),
  );
}

/** A plain http address has no locks: there the open pages answer. */
async function answeringPages(): Promise<Set<string>> {
  const pages = new Set<string>();
  const channel = new BroadcastChannel(LIVES);
  channel.onmessage = ({ data }) => data !== WHO && pages.add(String(data));
  channel.postMessage(WHO);
  await new Promise((resolve) => setTimeout(resolve, ANSWERS_WITHIN_MS));
  channel.close();
  return pages;
}

/** From now on the other pages see that this one is open. */
export function sayItLives(page: string): void {
  if (navigator.locks) {
    void navigator.locks.request(LIVES + page, () => new Promise(() => {}));
  } else if (typeof BroadcastChannel !== "undefined") {
    const channel = new BroadcastChannel(LIVES);
    channel.onmessage = ({ data }) => data === WHO && channel.postMessage(page);
  }
}

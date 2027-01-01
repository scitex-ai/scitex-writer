/**
 * A server may make PDFs in separate places, a few at a time. The page then
 * says which place in the queue a compile has, and words what only such a
 * place can answer (busy, not reachable, interrupted) in the reader's language.
 * The reasons are those of `_compile/_slot_words.py`; a test compares the lists.
 */

/** `reason` of a compile whose turn did not come; asking again keeps its turn. */
export const SERVER_BUSY = "server-busy";
const PLACE_DOWN = "compile-place-down";

/** Where a waiting compile stands (`queue` of `api/compile/status`). */
export interface QueuePlace {
  place: number;
  waiting: number;
  /** Another PDF of the same person is made first. */
  behind_own?: boolean;
  /** No place is free yet, although few are at work: they are cleaned. */
  coming_back?: boolean;
}

interface Wording {
  title: string;
  next_step: string;
}

const WAITING = {
  en: {
    next: "Waiting to make the PDF: you are next",
    own: "Your other PDF is made first, then this one",
    back: "Getting ready to make your PDF. It starts shortly",
    other: "Waiting to make the PDF: you are number {place} in the queue",
  },
  ja: {
    next: "PDF を作る順番を待っています（次です）",
    own: "先に頼んだ PDF を作っています。次にこの PDF を作ります",
    back: "PDF を作る準備をしています。まもなく始まります",
    other: "PDF を作る順番を待っています（{place} 番目）",
  },
} as const;

/** Japanese only: the server already answers in English. */
export const PLACE_REASONS_JA: Record<string, Wording> = {
  "server-busy": {
    title: "いま、多くの人が PDF を作っています",
    next_step: "時間内に順番が来ませんでした。原稿に問題はなく、ファイルもそのままです。1 分ほど待ってからもう一度お試しください",
  },
  "compile-place-down": {
    title: "いま、PDF を作れません",
    next_step: "原稿ではなく、こちらのサーバーの問題です。ファイルはそのままです。数分待ってからもう一度お試しください。続くときは「問題を知らせる」からお知らせください",
  },
  "compile-place-lost": {
    title: "PDF の作成が、サーバー側で中断しました",
    next_step: "原稿ではなく、こちらのサーバーの問題です。ファイルはそのままです。もう一度お試しください",
  },
  "project-too-large": {
    title: "プロジェクトが大きすぎて、ここでは PDF を作れません",
    next_step: "論文で使わない大きなファイルを原稿のフォルダーから外して、もう一度お試しください",
  },
  "link-outside-project": {
    title: "プロジェクトの外につながるリンクがあります",
    next_step: "詳細に出ているリンクの場所に、ファイルそのもののコピーを置いて、もう一度お試しください",
  },
  "not-in-a-compile-place": {
    title: "このサーバーでは使えません",
    next_step: "版の比較、保管、書き出しは、このサーバーでは行えません。論文の PDF には影響しません",
  },
};

function japanese(doc: { documentElement?: { lang?: string } }): boolean {
  const code = (doc.documentElement?.lang || "").trim().toLowerCase();
  return code === "ja" || code.startsWith("ja-");
}

/** One line for a compile that waits for its turn. */
export function waitingText(
  queue: QueuePlace,
  doc: { documentElement?: { lang?: string } } = document,
): string {
  const words = WAITING[japanese(doc) ? "ja" : "en"];
  if (queue.behind_own) return words.own;
  if (queue.coming_back && queue.place <= 1) return words.back;
  return queue.place <= 1 ? words.next : words.other.replace("{place}", String(queue.place));
}

/** The server's failure in the page's language, where a compile place is the reason. */
export function localizePlaceFailure<T extends Wording & { reason: string }>(
  failure: T,
  doc: { documentElement?: { lang?: string } } = document,
): T {
  const words = japanese(doc) ? PLACE_REASONS_JA[failure.reason] : undefined;
  return words ? { ...failure, ...words } : failure;
}

/** Show (or take away) the waiting line beside the lamp. */
export function showWaiting(line: HTMLElement | null | undefined, queue: QueuePlace | null | undefined): void {
  if (!line) return;
  if (queue) {
    line.textContent = waitingText(queue);
    line.title = line.textContent;
    line.dataset.reason = "waiting";
    line.classList.add("compile-status-notice");
    line.classList.remove("u-hidden");
  } else if (line.dataset.reason === "waiting") {
    line.textContent = "";
    line.removeAttribute("title");
    delete line.dataset.reason;
    line.classList.remove("compile-status-notice");
    line.classList.add("u-hidden");
  }
}

/** How often a preview asks again for its turn (the server waits 20 s each time). */
const TURNS = 15;

/**
 * Send a preview with *ask*, and again while its turn does not come (it keeps
 * its place), as long as *current* says that the reader still wants it. Where it
 * stands is read with *readPlace* and shown in *line*. A question for the place
 * that fails is asked again; it is no failure of the compile.
 */
export async function askInTurn<T extends { failure?: { reason: string } | null }>(
  ask: () => Promise<T>,
  readPlace: () => Promise<QueuePlace | null | undefined>,
  line: HTMLElement | null | undefined,
  current: () => boolean,
  interval = 1500,
): Promise<T> {
  let done = false;
  const follow = async (): Promise<void> => {
    if (done || !current()) return;
    const queue = await readPlace().catch(() => undefined);
    if (done || !current()) return;
    if (queue !== undefined) showWaiting(line, queue);
    window.setTimeout(() => void follow(), interval);
  };
  window.setTimeout(() => void follow(), interval);
  try {
    let result = await ask();
    let again = true;
    for (let turn = 1; turn < TURNS && current(); turn += 1) {
      const reason = result.failure?.reason;
      if (reason === PLACE_DOWN && again) {
        // Once more by itself, before the reader is told that it cannot be done.
        again = false;
        await new Promise((resolve) => window.setTimeout(resolve, interval * 10));
      } else if (reason !== SERVER_BUSY) break;
      if (current()) result = await ask();
    }
    return result;
  } finally {
    done = true;
    if (current()) showWaiting(line, null);
  }
}

/**
 * How many comments and answers of others are new, at the button of the PDF:
 * who writes in the text sees that somebody has answered.
 *
 * Kept is one time for each person and PDF, of the server's own clock: the
 * last thing that was before the eyes. Another browser begins by itself.
 */

import type { Annotation } from "./annotations";
import { commentText } from "./comments-i18n";

export class SeenComments {
  /** For each PDF of the paper. */
  private readonly until: Record<string, number>;

  constructor(private readonly key: string) {
    this.until = this.kept();
  }

  count(comments: readonly Annotation[]): number {
    return ofOthers(comments).filter(({ paper, time }) => time > (this.until[paper] ?? 0)).length;
  }

  see(comments: readonly Annotation[]): void {
    if (!this.count(comments)) return;
    for (const { paper, time } of ofOthers(comments)) {
      this.until[paper] = Math.max(this.until[paper] ?? 0, time);
    }
    try {
      window.localStorage.setItem(this.key, JSON.stringify(this.until));
    } catch {
      // Not kept: they count as new at the next visit.
    }
  }

  private kept(): Record<string, number> {
    try {
      return { ...JSON.parse(window.localStorage.getItem(this.key) ?? "{}") };
    } catch {
      return {};
    }
  }
}

/** Times in milliseconds. What is still on its way from here has none, and is one's own. */
function ofOthers(comments: readonly Annotation[]): { paper: string; time: number }[] {
  return comments.flatMap(({ paper = "", me, ts, answers }) => [
    ...(me === false ? [{ paper, time: Date.parse(ts) }] : []),
    ...(answers ?? []).flatMap(({ me: own, at }) =>
      own === false && at ? [{ paper, time: Math.trunc(at * 1000) }] : [],
    ),
  ]);
}

/** The number at `buttons`; it goes when `panel` is before the eyes. */
export class NewComments {
  private readonly marks: HTMLElement[];
  private comments: readonly Annotation[] = [];
  private inSight = false;

  constructor(
    private readonly seen: SeenComments,
    buttons: Iterable<HTMLElement>,
    panel: HTMLElement,
  ) {
    this.marks = [...buttons].map((button) => {
      const mark = document.createElement("span");
      mark.className = "rail-count";
      mark.dataset.newComments = "";
      mark.hidden = true;
      button.append(mark);
      return mark;
    });
    new IntersectionObserver((looks) => {
      this.inSight = looks[looks.length - 1].isIntersecting;
      this.show();
    }).observe(panel);
    document.addEventListener("visibilitychange", () => this.show());
  }

  set(comments: readonly Annotation[]): void {
    this.comments = comments;
    this.show();
  }

  private show(): void {
    if (this.inSight && document.visibilityState === "visible") this.seen.see(this.comments);
    const count = this.seen.count(this.comments);
    for (const mark of this.marks) {
      mark.hidden = count === 0;
      mark.textContent = String(count);
      mark.title = `${count} ${commentText("fresh")}`;
    }
  }
}

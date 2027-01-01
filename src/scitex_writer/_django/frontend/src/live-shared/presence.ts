import * as awareness from "y-protocols/awareness";
import * as Y from "yjs";

export interface Writer {
  name: string;
  color: string;
  agent: boolean;
  /** Where the cursor is: another word when it moved. */
  at: string;
}

export class LivePresence {
  readonly awareness: awareness.Awareness;

  constructor(
    private readonly doc: Y.Doc,
    publish: (payload: Uint8Array) => void,
    private readonly showWriters: (
      writers: Map<number, Writer>,
      own: number,
    ) => void,
  ) {
    this.awareness = new awareness.Awareness(doc);
    this.awareness.on(
      "update",
      (
        {
          added,
          updated,
          removed,
        }: Record<"added" | "updated" | "removed", number[]>,
        origin: unknown,
      ) => {
        if (origin !== this) {
          publish(
            awareness.encodeAwarenessUpdate(this.awareness, [
              ...added,
              ...updated,
              ...removed,
            ]),
          );
        }
      },
    );
    this.awareness.on("change", () => this.show());
  }

  receive(payload: Uint8Array): void {
    awareness.applyAwarenessUpdate(this.awareness, payload, this);
  }

  announce(): void {
    this.awareness.setLocalState(this.awareness.getLocalState() ?? {});
  }

  forgetOthers(): void {
    const others = [...this.awareness.getStates().keys()].filter(
      (id) => id !== this.doc.clientID,
    );
    awareness.removeAwarenessStates(this.awareness, others, this);
  }

  show(): void {
    const writers = new Map<number, Writer>();
    this.awareness.getStates().forEach((state, id) => {
      const { user, selection } = state as {
        user?: Partial<Writer>;
        selection?: unknown;
      };
      if (!user) return;
      const at = `${JSON.stringify(selection ?? null)} ${Y.getState(this.doc.store, id)}`;
      writers.set(id, {
        name: String(user.name ?? ""),
        color: colorOf(user.color),
        agent: user.agent === true,
        at,
      });
    });
    this.showWriters(writers, this.doc.clientID);
  }
}

/** It goes into a style sheet: a color and nothing else. */
function colorOf(said: unknown): string {
  return typeof said === "string" && /^#[0-9a-f]{6}$/i.test(said)
    ? said
    : "#555555";
}

/**
 * The letters of a shared text for the browser to keep, each with its number:
 * brought into the same room again, none of them comes twice.
 *
 * Only those the file lacks. The numbers of a whole paper are several times as
 * long as the paper, and it is kept again after every word.
 */

import * as Y from "yjs";

/** `inFile`: how far the letters of each page are in the file. */
export function keptLetters(doc: Y.Doc, inFile: Map<number, number>): string {
  return base64(Y.encodeStateAsUpdate(doc, Y.encodeStateVector(inFile)));
}

/** False: some of them have no place here yet, because the letters beside them are missing. */
export function takeUpLetters(doc: Y.Doc, kept: string): boolean {
  Y.applyUpdate(doc, unbase64(kept));
  return withoutPlace(doc, kept) === 0;
}

/** Try the draft without putting its unresolved changes in the live document. */
export function placeableLetters(
  doc: Y.Doc,
  kept: string,
): { update?: Uint8Array; complete: boolean } {
  const trial = new Y.Doc({ gc: doc.gc });
  try {
    Y.applyUpdate(trial, Y.encodeStateAsUpdate(doc));
    const updates: Uint8Array[] = [];
    // Update events contain integrated changes. A state export also contains
    // Yjs's unresolved updates, even if they never reached the text.
    trial.on("update", (update: Uint8Array) => updates.push(update));
    const complete = takeUpLetters(trial, kept);
    return {
      complete,
      update: updates.length > 1 ? Y.mergeUpdates(updates) : updates[0],
    };
  } finally {
    trial.destroy();
  }
}

/** How many of them wait for the letters beside them; those of other people do not count. */
export function withoutPlace(doc: Y.Doc, kept: string): number {
  const { structs, ds } = Y.decodeUpdate(unbase64(kept));
  const deleted = [...ds.clients].flatMap(([page, gone]) =>
    gone.map(({ clock, len }) => [page, clock, len]),
  );
  return [
    ...structs.map(({ id, length }) => [id.client, id.clock, length]),
    ...deleted,
  ]
    .map(
      ([page, clock, length]) =>
        clock + length - Math.max(clock, Y.getState(doc.store, page)),
    )
    .reduce((all, missing) => all + Math.max(0, missing), 0);
}

/** Whose letters they are. */
export function writersOf(kept: string): number[] {
  return [
    ...new Set(
      Y.decodeUpdate(unbase64(kept)).structs.map(({ id }) => id.client),
    ),
  ];
}

function base64(bytes: Uint8Array): string {
  let letters = "";
  for (let at = 0; at < bytes.length; at += 8192)
    letters += String.fromCharCode(...bytes.subarray(at, at + 8192));
  return btoa(letters);
}
export const unbase64 = (text: string): Uint8Array =>
  Uint8Array.from(atob(text), (letter) => letter.charCodeAt(0));

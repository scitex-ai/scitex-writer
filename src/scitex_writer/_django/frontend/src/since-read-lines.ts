/** The pieces of a section as lines: only those with a change, and how many changes there are. */

export interface Piece {
  text: string;
  kind: "same" | "new" | "gone";
  step: number | null;
}

export interface ChangedLine {
  pieces: Piece[];
  /** The steps that changed it, the earliest first. */
  steps: number[];
  /** Lines without a change were left out before it. */
  gap: boolean;
}

/** One place is what lies between two words that stayed. */
export function countPlaces(pieces: Piece[], counts: (step: number) => boolean = () => true): number {
  let places = 0;
  let inside = false;
  for (const { kind, step } of pieces) {
    const changed = kind !== "same" && step !== null && counts(step);
    if (changed && !inside) places += 1;
    if (kind === "same" || changed) inside = changed;
  }
  return places;
}

export function changedLines(pieces: Piece[]): ChangedLine[] {
  const lines: Piece[][] = [[]];
  for (const piece of pieces) {
    piece.text.split(/(?<=\n)/).forEach((text) => {
      lines[lines.length - 1].push({ ...piece, text });
      if (text.endsWith("\n")) lines.push([]);
    });
  }
  const result: ChangedLine[] = [];
  let gap = false;
  for (const line of lines) {
    const steps = line.flatMap(({ kind, step }) => (kind === "same" || step === null ? [] : [step]));
    if (steps.length) {
      result.push({ pieces: line, steps: [...new Set(steps)].sort((a, b) => a - b), gap });
      gap = false;
    } else if (line.some(({ text }) => text.trim())) gap = true;
  }
  return result;
}

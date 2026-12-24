/**
 * Makes Monaco's diff editor find the differences in this page.
 *
 * Monaco asks a web worker for them. The shared Monaco loader gives it a worker
 * that never answers, so a diff editor would show two plain texts and, on a
 * phone, only one of them. The same computation runs here instead; it stops
 * after `maxComputationTimeMs`, and a section is a small text.
 */

import { linesDiffComputers } from "monaco-editor/esm/vs/editor/common/diff/linesDiffComputers.js";
import { WorkerBasedDocumentDiffProvider } from "monaco-editor/esm/vs/editor/browser/widget/diffEditor/workerBasedDocumentDiffProvider.js";

interface Model {
  getLinesContent(): string[];
}

WorkerBasedDocumentDiffProvider.prototype.computeDiff = async (
  original: Model,
  modified: Model,
  options: unknown,
) => {
  const result = linesDiffComputers
    .getDefault()
    .computeDiff(original.getLinesContent(), modified.getLinesContent(), options);
  return {
    identical: result.changes.length === 0,
    quitEarly: result.hitTimeout,
    changes: result.changes,
    moves: result.moves,
  };
};

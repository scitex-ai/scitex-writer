/** Parts of monaco-editor that ship without types; used by monaco-diff.ts only. */

declare module "monaco-editor/esm/vs/editor/common/diff/linesDiffComputers.js" {
  export const linesDiffComputers: {
    getDefault(): {
      computeDiff(
        original: string[],
        modified: string[],
        options: unknown,
      ): { changes: unknown[]; moves: unknown[]; hitTimeout: boolean };
    };
  };
}

declare module "monaco-editor/esm/vs/editor/browser/widget/diffEditor/workerBasedDocumentDiffProvider.js" {
  export const WorkerBasedDocumentDiffProvider: {
    prototype: { computeDiff: unknown };
  };
}

/**
 * Claims in the editor: reveal a \vclaim{id} (Claims tab "Find in source"),
 * and the "Link to source" context-menu action on a selected number. The
 * dialog and its logic live in link-source.ts.
 */

import { apiGet, apiPost } from "./api";
import type { AddClaimBody, AddClaimResult, wholeNumbers as WholeNumbers } from "./link-source";

export interface LinkToSourceOptions {
  /** Workspace-relative path of the open section (where the number is). */
  getTexFile: () => string | null;
  /** Called after a number became a claim (e.g. refresh the Claims tab). */
  onLinked?: (claimId: string) => void;
}

/** The Writer API calls the dialog uses (existing claim endpoint). */
export const linkSourceApi = {
  async listSources(): Promise<string[]> {
    const response = await apiGet<{ files?: string[] }>("api/claim-sources");
    return response.files || [];
  },
  addClaim(body: AddClaimBody): Promise<AddClaimResult> {
    return apiPost<AddClaimResult>("api/claims", body);
  },
};

/** Reveal the first \vclaim{claimId} of the open file and put the cursor there. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function revealClaim(mEditor: any, claimId: string): void {
  const model = mEditor?.getModel();
  if (!model) return;
  const matches = model.findMatches(
    `\\vclaim{${claimId}}`,
    false,
    false,
    true,
    null,
    false,
  ) as Array<{ range: { startLineNumber: number } }>;
  if (matches.length === 0) return;
  const line = matches[0].range.startLineNumber;
  mEditor.revealLineInCenter(line);
  mEditor.setPosition({ lineNumber: line, column: 1 });
  mEditor.focus();
}

/** The selection without a number cut in two (a double-click takes "31" of "31.9"). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function withWholeNumbers(wholeNumbers: typeof WholeNumbers, range: any, model: any): any {
  const first = wholeNumbers(
    model.getLineContent(range.startLineNumber),
    range.startColumn - 1,
    range.startColumn - 1,
  );
  const last = wholeNumbers(
    model.getLineContent(range.endLineNumber),
    range.endColumn - 1,
    range.endColumn - 1,
  );
  return {
    startLineNumber: range.startLineNumber,
    startColumn: first.start + 1,
    endLineNumber: range.endLineNumber,
    endColumn: last.end + 1,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function mountLinkToSource(mEditor: any, options: LinkToSourceOptions): void {
  if (!mEditor?.addAction) return;
  mEditor.addAction({
    id: "scitex.writer.linkToSource",
    label: "Link to source",
    contextMenuGroupId: "1_modification",
    contextMenuOrder: 0,
    precondition: "editorHasSelection && !editorReadonly",
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    run: async (editor: any) => {
      const chosen = editor.getSelection();
      const model = editor.getModel();
      if (!chosen || !model || chosen.isEmpty()) return;
      const { claimMarkup, openLinkSourceDialog, wholeNumbers } = await import("./link-source");
      const selection = withWholeNumbers(wholeNumbers, chosen, model);
      editor.setSelection(selection);
      const name = await openLinkSourceDialog(
        document,
        {
          selectedText: model.getValueInRange(selection),
          texFile: options.getTexFile(),
          lineNumber: selection.startLineNumber,
        },
        linkSourceApi,
      );
      if (!name) return;
      editor.executeEdits("link-source", [
        { range: selection, text: claimMarkup(name), forceMoveMarkers: true },
      ]);
      editor.focus();
      options.onLinked?.(name);
    },
  });
}

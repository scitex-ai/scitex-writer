import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import type { FileSaving } from "./file-saving";
import { ProposalsInText } from "./proposals-in-text";

export function mountProposalsInText(
  editor: MonacoEditor,
  before: HTMLElement,
  saving: FileSaving,
  stillOpen: (path: string) => boolean,
): ProposalsInText {
  return new ProposalsInText(editor, before, {
    prepare: (path) => stillOpen(path)
      ? saving.prepareProposal(path) : Promise.resolve(null),
    refresh: (path) => stillOpen(path)
      ? saving.refreshProposalDraft(path) : Promise.resolve(false),
  });
}

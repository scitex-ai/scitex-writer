import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import type { FileSaving } from "./file-saving";
import { ProposalsInText } from "./proposals-in-text";

export function mountProposalsInText(
  editor: MonacoEditor,
  before: HTMLElement,
  saving: FileSaving,
): ProposalsInText {
  return new ProposalsInText(editor, before, () => saving.settled());
}

/**
 * Drop a cite/ref card into Monaco at the drop position (split out of index.ts).
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";

export function wireInsertDrop(host: HTMLElement, editor: MonacoEditor): void {
  // Insert drop: drag a card/item into the Monaco host → insert at drop
  // position. Only accept our own custom MIME type so arbitrary text
  // drops (e.g. a paragraph from another tab) don't go through this path.
  // Cite cards carry \cite{...}; figure/table items carry \ref{...}.
  const INSERT_MIME = "application/x-scitex-insert";
  const CITE_MIME = "application/x-scitex-cite"; // legacy, kept reading
  host.addEventListener("dragover", (e) => {
    if (
      e.dataTransfer?.types.includes(INSERT_MIME) ||
      e.dataTransfer?.types.includes(CITE_MIME)
    ) {
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    }
  });
  host.addEventListener("drop", (e) => {
    const types = e.dataTransfer?.types ?? [];
    const mime = types.includes(INSERT_MIME)
      ? INSERT_MIME
      : types.includes(CITE_MIME)
        ? CITE_MIME
        : null;
    if (!mime) return;
    const payload = e.dataTransfer!.getData(mime);
    if (
      !payload ||
      !(payload.startsWith("\\cite") || payload.startsWith("\\ref"))
    )
      return;
    e.preventDefault();
    const mEditor = editor.getEditor();
    if (!mEditor) return;
    const target = mEditor.getTargetAtClientPoint?.(e.clientX, e.clientY);
    const position = target?.position || mEditor.getPosition();
    if (!position) return;
    mEditor.executeEdits("cite-drop", [
      {
        range: {
          startLineNumber: position.lineNumber,
          endLineNumber: position.lineNumber,
          startColumn: position.column,
          endColumn: position.column,
        },
        text: payload,
        forceMoveMarkers: true,
      },
    ]);
    mEditor.focus();
  });
}

/**
 * Ctrl/middle-button + wheel steps the editor font (split out of index.ts).
 */

export function wireFontZoom(
  root: HTMLElement,
  editorContainer: HTMLElement,
): void {
  // Operator 2026-10-23: ctrl+wheel (or the middle button held while
  // wheeling) steps the editor font through the toolbar select's own
  // sizes (desktop IDE behavior). Reusing the select keeps the control
  // and the editor in sync with no new state. Middle-drag scrolling (no
  // button held) is untouched — only an explicit hold zooms.
  const fontSizeEl = root.querySelector<HTMLSelectElement>(
    "#font-size-select",
  );
  let middleZoomHeld = false;
  editorContainer.addEventListener("mousedown", (event: MouseEvent) => {
    if (event.button === 1) {
      middleZoomHeld = true;
      event.preventDefault();
    }
  });
  window.addEventListener("mouseup", (event: MouseEvent) => {
    if (event.button === 1) middleZoomHeld = false;
  });
  editorContainer.addEventListener(
    "wheel",
    (event: WheelEvent) => {
      if (
        (!event.ctrlKey && !middleZoomHeld) ||
        !fontSizeEl ||
        fontSizeEl.options.length === 0
      )
        return;
      event.preventDefault();
      event.stopPropagation();
      const step = event.deltaY < 0 ? 1 : -1;
      const next = Math.min(
        fontSizeEl.options.length - 1,
        Math.max(0, fontSizeEl.selectedIndex + step),
      );
      if (next !== fontSizeEl.selectedIndex) {
        fontSizeEl.selectedIndex = next;
        fontSizeEl.dispatchEvent(new Event("change"));
      }
    },
    // Monaco consumes bubbling wheel events; capture the explicit font
    // gesture before its scroll layer so the select and editor stay in sync.
    { passive: false, capture: true },
  );
}

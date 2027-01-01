/**
 * How wide the text of a PDF page is, without what stands in its margin.
 *
 * The SDK's fit takes the outermost text of the page. A small mark in the right
 * margin (a version, a stamp) then leaves an empty strip beside every line. So
 * the texts farthest to the right that together hold less than two hundredths
 * of all text do not count.
 */

export interface Span {
  left: number;
  right: number;
}

const MARGIN_SHARE = 0.02;
/** The SDK's layer with the words of a page. */
const TEXT_LAYER = '[data-stx-pdf-layer="text"] span';

/** ``[left, right]`` of the text block; ``[0, 0]`` when there is no text. */
export function textRange(spans: readonly Span[]): [number, number] {
  const width = (span: Span): number => Math.max(0, span.right - span.left);
  const total = spans.reduce((sum, span) => sum + width(span), 0);
  if (!(total > 0)) return [0, 0];
  let right = 0;
  let outside = 0;
  for (const span of [...spans].sort((a, b) => b.right - a.right)) {
    outside += width(span);
    right = span.right;
    if (outside >= total * MARGIN_SHARE) break;
  }
  return [Math.min(...spans.map((span) => span.left)), right];
}

/** The text of the first page as it lies on the screen, from the page's edge. */
export function shownTextRange(container: HTMLElement): [number, number] {
  const page = container.querySelector<HTMLElement>(".stx-pdf-page");
  if (!page) return [0, 0];
  const edge = page.getBoundingClientRect().left;
  const spans = [...page.querySelectorAll<HTMLElement>(TEXT_LAYER)]
    .filter((span) => span.childElementCount === 0 && span.textContent?.trim())
    .map((span) => span.getBoundingClientRect())
    .map((box) => ({ left: box.left - edge, right: box.right - edge }));
  return textRange(spans);
}

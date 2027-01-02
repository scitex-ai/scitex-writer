/**
 * The PDF and the text at the same section, whichever of the two is shown.
 * The server says on which page each section begins; without an answer the
 * two stay where they are.
 */

import type { PDFViewer } from "./pdf-viewer";

export interface SectionPage {
  path: string;
  page: number;
}

/** The sections that can be read on `page`: that go on there from before, or begin there. */
export function sectionsOn(places: SectionPage[], page: number): string[] {
  const begin = places.filter((place) => place.page === page);
  const earlier = places.filter((place) => place.page < page);
  const last = earlier.length ? [earlier[earlier.length - 1]] : [];
  return [...last, ...begin].map(({ path }) => path);
}

/** Prefer sections beginning on the page, or the last heading on a continuation page. */
export function sectionFor(
  places: SectionPage[],
  page: number,
  open: string | null,
): string | null {
  const starting = places
    .filter((place) => place.page === page)
    .map(({ path }) => path);
  const there = starting.length ? starting : sectionsOn(places, page);
  if (!there.length || (open !== null && there.includes(open))) return null;
  return there[there.length - 1];
}

/** The page to go to for `path`; null when the section can be read on the shown one, or nobody knows. */
export function pageFor(
  places: SectionPage[],
  path: string,
  shown: number,
): number | null {
  if (sectionsOn(places, shown).includes(path)) return null;
  return places.find((place) => place.path === path)?.page ?? null;
}

export async function followEditorInPdf(
  viewer: Pick<PDFViewer, "sectionPages" | "pageShown" | "goToPage"> | null,
  ready: Promise<void> | undefined,
  open: () => string | null,
): Promise<void> {
  const path = open();
  if (!viewer || !path) return;
  await ready;
  if (open() !== path) return;
  const places = await viewer.sectionPages();
  if (open() !== path) return;
  const page = pageFor(places, path, viewer.pageShown);
  if (page !== null) viewer.goToPage(page);
}

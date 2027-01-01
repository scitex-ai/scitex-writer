/**
 * The PDF and the text at the same section, whichever of the two is shown.
 * The server says on which page each section begins; without an answer the
 * two stay where they are.
 */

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

/** The section to open beside `page`; null when the open one can be read there, or nobody knows. */
export function sectionFor(places: SectionPage[], page: number, open: string | null): string | null {
  const there = sectionsOn(places, page);
  if (!there.length || (open !== null && there.includes(open))) return null;
  return there[there.length - 1];
}

/** The page to go to for `path`; null when the section can be read on the shown one, or nobody knows. */
export function pageFor(places: SectionPage[], path: string, shown: number): number | null {
  if (sectionsOn(places, shown).includes(path)) return null;
  return places.find((place) => place.path === path)?.page ?? null;
}

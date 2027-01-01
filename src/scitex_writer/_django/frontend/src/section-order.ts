/**
 * The sections as a paper has them: the text from the abstract to the
 * conclusion first, then what goes beside it.
 */

import type { SectionEntry } from "./api";

const TEXT = [
  "title", "authors", "abstract", "keywords", "introduction", "background", "related_work", "theory",
  "methods", "materials_and_methods", "methods_and_materials", "results",
  "results_and_discussion", "discussion", "limitations", "conclusion", "conclusions",
];
const BESIDE = [
  "highlights", "graphical_abstract", "acknowledgements", "acknowledgments",
  "author_contributions", "funding", "data_availability", "code_availability",
  "additional_info", "competing_interests", "conflicts_of_interest", "wordcount",
];

/** "01_introduction" and "Introduction" are the same section. */
function key(section: SectionEntry): string {
  const name = section.copy_of || section.name;
  return name.replace(/^\d+[_-]?/, "").toLowerCase().replace(/-/g, "_");
}

/** The paper's own order; a paper that numbers its files has one already. */
export function inPaperOrder(sections: readonly SectionEntry[]): SectionEntry[] {
  const own = sections.filter(({ name }) => name !== "title" && name !== "authors");
  if (own.every(({ name }) => /^\d/.test(name))) return [...sections];
  const place = (section: SectionEntry): number => {
    const name = key(section);
    const text = TEXT.indexOf(name);
    if (text >= 0) return text;
    // A name of the paper's own belongs to the text, after the known ones.
    const beside = BESIDE.indexOf(name);
    return TEXT.length + 1 + beside;
  };
  return sections
    .map((section, given) => ({ section, given, at: place(section) }))
    .sort((a, b) => a.at - b.at || a.given - b.given)
    .map(({ section }) => section);
}

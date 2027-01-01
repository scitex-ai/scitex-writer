/** Where this person was last in this paper, in this browser. */

import { EARLIER_NAMES, PERSON, PROJECT_DIR, PROJECT_ID } from "./api";

const keyOf = (person: string) => `writer-last-section:${person}:${PROJECT_ID || PROJECT_DIR}`;
const KEY = keyOf(PERSON);

export interface Place {
  docType: string;
  section: string;
}

/** Empty names when nothing is known. */
export function lastPlace(): Place {
  try {
    const { docType, section } = JSON.parse(
      [PERSON, ...EARLIER_NAMES].map((name) => localStorage.getItem(keyOf(name))).find(Boolean) ?? "{}",
    );
    return { docType: String(docType ?? ""), section: String(section ?? "") };
  } catch {
    return { docType: "", section: "" };
  }
}

export function keepPlace(place: Place): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(place));
  } catch {
    // Not kept: the paper opens at its beginning next time.
  }
}

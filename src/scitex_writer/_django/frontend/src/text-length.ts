/** How long a section is: its words, or its characters in Japanese and Chinese. */
import { countsCharacters } from "./paper-language";

export interface TextLength {
  words: number;
  characters: number;
}

/** What is printed of a LaTeX text, about: without comments and commands. As in `_text_length.py`. */
export function lengthOf(text: string): TextLength {
  const printed = (between: string): string =>
    text
      .replace(/(?<!\\)%.*$/gm, "")
      .replace(/\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})?/g, between);
  return {
    words: printed(" ").replace(/[{}]/g, " ").match(/\S+/g)?.length ?? 0,
    characters: Array.from(printed("").replace(/[{}\\\s]/g, "")).length,
  };
}

const japanesePage = (): boolean => document.documentElement.lang.toLowerCase().startsWith("ja");

function words(count: number): string {
  const n = count.toLocaleString("en-US");
  return japanesePage() ? `${n}語` : `${n} ${count === 1 ? "word" : "words"}`;
}

function characters(count: number): string {
  const n = count.toLocaleString("en-US");
  return japanesePage() ? `${n}字` : `${n} ${count === 1 ? "character" : "characters"}`;
}

/** "1,234字" or "210 words", by the language of the text. */
export function lengthText(length: TextLength, language: string): string {
  return countsCharacters(language) ? characters(length.characters) : words(length.words);
}

/** Both numbers, for the mouse. */
export function bothLengths(length: TextLength): string {
  const between = japanesePage() ? "・" : ", ";
  return characters(length.characters) + between + words(length.words);
}

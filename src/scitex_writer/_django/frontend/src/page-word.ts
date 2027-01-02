let madeUp = "";

/** This page among all open pages; made up anew each time it is loaded. */
export function pageWord(): string {
  madeUp ||= Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  return madeUp;
}

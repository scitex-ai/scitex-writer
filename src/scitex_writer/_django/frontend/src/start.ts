/**
 * What `editor.html` loads, as `static/writer/assets/index.js`: the editor itself
 * comes under an address with its hash, which is the same for the page and for
 * every part that is loaded later. Named here directly, it would start twice.
 */

async function start(): Promise<void> {
  // The server may be away for a moment, between the page and its parts.
  for (const pause of [1000, 2000, 4000, 8000]) {
    try {
      return void (await import("./index"));
    } catch (error) {
      console.error("[writer] the editor did not load", error);
      await new Promise((resolve) => setTimeout(resolve, pause));
    }
  }
  await import("./index");
}

void start();

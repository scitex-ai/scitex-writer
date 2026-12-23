/**
 * Mermaid from our own bundle, loaded when the first graph is drawn.
 *
 * A <script> from a CDN stood before the editor's module: with the CDN not
 * answering, the editor never started.
 */
import type { Mermaid } from "mermaid";

let loading: Promise<Mermaid> | null = null;

export function loadMermaid(): Promise<Mermaid> {
  loading ??= import("mermaid")
    .then(({ default: mermaid }) => {
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme:
          document.documentElement.getAttribute("data-theme") === "light"
            ? "default"
            : "dark",
      });
      return mermaid;
    })
    .catch((error: unknown) => {
      loading = null; // the next graph tries again
      throw error;
    });
  return loading;
}

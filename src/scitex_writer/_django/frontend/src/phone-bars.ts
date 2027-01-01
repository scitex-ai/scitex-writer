/**
 * The phone's one bar above and one below.
 *
 * Above: the section, the language of the text, whether it is saved. Below:
 * Contents, Text, PDF, More. Every other control of the toolbar stands under
 * "More": the template has a place for each (`data-phone-slot` names it), and
 * the control itself moves there and back. It is one element all the time, so
 * what it does and what it shows stays with it.
 *
 * The host's own bars (site header, dock) go away by the contract every host
 * knows: `data-stx-immersive` on <html>. Under "More" they are back, so the
 * way to the rest of the site is two taps from the text.
 */

import type { MobilePane } from "./mobile";
import { MOBILE_BREAKPOINT } from "./mobile";
import { phoneText, type PhoneWord } from "./phone-i18n";
import { icon, showWithIcon, type IconName } from "./phone-icons";

const IMMERSIVE = "data-stx-immersive";
/** What a host may lay over the bottom of the page. */
const HOST_FLOATS = "[data-site-dock], .site-agent-launcher";

export class PhoneBars {
  private readonly phone = window.matchMedia(MOBILE_BREAKPOINT);
  private readonly moved = new Map<HTMLElement, Comment>();
  private readonly floats: MutationObserver;
  private pane: MobilePane = "editor";

  constructor(
    private readonly root: HTMLElement,
    private readonly onChange: () => void = () => {},
  ) {
    for (const element of root.querySelectorAll<HTMLElement>("[data-phone-word]"))
      element.textContent = phoneText(element.dataset.phoneWord as PhoneWord);
    const below = root.querySelector("#writer-mobile-panes");
    below?.setAttribute("aria-label", phoneText("bar"));
    for (const button of below?.querySelectorAll<HTMLElement>("[data-phone-word]") ?? []) {
      const word = button.dataset.phoneWord as PhoneWord & IconName;
      showWithIcon(button, word, phoneText(word));
    }
    // The menu of the PDF has no word beside it, so its name is spoken.
    const menu = root.querySelector("#btn-pdf-menu");
    menu?.setAttribute("aria-label", phoneText("pdfMenu"));
    menu?.append(icon("menu"));
    this.floats = new MutationObserver(() => this.keepClear());
    this.phone.addEventListener("change", () => {
      this.place();
      this.onChange();
    });
    this.place();
  }

  paneChanged(pane: MobilePane): void {
    this.pane = pane;
    this.askHost();
  }

  /** The whole screen for the paper; the host's bars beside "More" only. */
  private askHost(): void {
    const html = document.documentElement;
    const whole = this.phone.matches && this.pane !== "more";
    if (whole) html.setAttribute(IMMERSIVE, "phone");
    else if (html.getAttribute(IMMERSIVE) === "phone") html.removeAttribute(IMMERSIVE);
    this.floats.disconnect();
    if (this.phone.matches && !whole) {
      for (const float of document.querySelectorAll(HOST_FLOATS))
        this.floats.observe(float, { attributes: true });
    }
    this.keepClear();
  }

  /** The bar below stands above what the host lays over the bottom. */
  private keepClear(): void {
    let covered = 0;
    if (this.phone.matches && this.pane === "more") {
      const bottom = window.innerHeight;
      for (const float of document.querySelectorAll(HOST_FLOATS)) {
        const box = float.getBoundingClientRect();
        // One that was dragged up the screen covers no bar.
        if (box.height > 0 && box.bottom > bottom - 60) covered = Math.max(covered, bottom - box.top);
      }
    }
    this.root.style.paddingBottom = covered ? `${Math.ceil(covered) + 4}px` : "";
  }

  private place(): void {
    if (this.phone.matches) this.toPhone();
    else this.back();
    this.askHost();
  }

  private toPhone(): void {
    for (const slot of this.root.querySelectorAll<HTMLElement>("[data-phone-slot]")) {
      const control = this.root.querySelector<HTMLElement>(slot.dataset.phoneSlot ?? "");
      if (!control || this.moved.has(control)) continue;
      const home = document.createComment("");
      control.before(home);
      slot.append(control);
      this.moved.set(control, home);
    }
  }

  private back(): void {
    for (const [control, home] of this.moved) home.replaceWith(control);
    this.moved.clear();
  }
}

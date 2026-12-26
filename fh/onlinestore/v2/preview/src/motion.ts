// Movement in the storefront: the visitor's motion setting, the colour they tapped,
// and the flight of a garment into the bag. Nothing here runs when motion is off.

import { useSyncExternalStore } from "react";

const query = matchMedia("(prefers-reduced-motion: reduce)");
const KEY = "label01-motion";

let paused = readPaused();
const listeners = new Set<() => void>();

function readPaused(): boolean {
  try { return localStorage.getItem(KEY) === "off"; } catch { return false; }
}

export const motionOn = (): boolean => !query.matches && !paused;

function announce(): void {
  document.documentElement.dataset.motion = motionOn() ? "on" : "off";
  listeners.forEach((l) => l());
}

query.addEventListener("change", announce);
announce();

export function setPaused(next: boolean): void {
  paused = next;
  try { localStorage.setItem(KEY, next ? "off" : "on"); } catch { /* storage blocked: the choice lasts until reload */ }
  announce();
}

const snapshot = (): string => (query.matches ? "reduced" : paused ? "paused" : "on");

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** "reduced" comes from the device setting, "paused" from the button on the home page. */
export function useMotion(): { on: boolean; reduced: boolean } {
  const state = useSyncExternalStore(subscribe, snapshot);
  return { on: state === "on", reduced: state === "reduced" };
}

// What a shopper taps is what the product page should open with.
let tapped: { slug: string; color: string } | null = null;
export const tapColor = (slug: string, color: string): void => { tapped = { slug, color }; };
export const tappedColor = (slug: string): string | null => (tapped?.slug === slug ? tapped.color : null);

/** Sends a copy of a garment drawing on an arc into the bag button. */
export function flyToBag(picture: Element | null, fallback: Element | null): Promise<void> {
  const bag = document.querySelector(".cart-button");
  if (!picture || !bag || !motionOn() || !("animate" in picture)) return Promise.resolve();
  let from = picture.getBoundingClientRect();
  // The picture has often scrolled away on a phone; take off from the button instead.
  if (fallback && (from.bottom < 120 || from.top > innerHeight - 80)) {
    const b = fallback.getBoundingClientRect();
    from = new DOMRect(b.left + b.width / 2 - 40, b.top - 60, 80, 100);
  }
  const to = bag.getBoundingClientRect();
  const box = document.createElement("div");
  box.className = "flyer";
  box.setAttribute("aria-hidden", "true");
  box.appendChild(picture.cloneNode(true));
  Object.assign(box.style, { left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px` });
  document.body.appendChild(box);
  const dx = to.left + to.width / 2 - (from.left + from.width / 2);
  const dy = to.top + to.height / 2 - (from.top + from.height / 2);
  const small = 34 / Math.max(from.width, 1);
  const flight = box.animate(
    [
      { transform: "translate(0px, 0px) scale(1) rotate(0deg)", opacity: 1 },
      { transform: `translate(${dx * 0.3}px, ${dy * 0.3 - 70}px) scale(${Math.max(small, 0.5)}) rotate(-10deg)`, opacity: 1, offset: 0.4 },
      { transform: `translate(${dx}px, ${dy}px) scale(${small}) rotate(24deg)`, opacity: 0.7 },
    ],
    { duration: 640, easing: "cubic-bezier(.5,0,.4,1)" },
  );
  const land = () => box.remove();
  return flight.finished.then(land, land);
}

/** Marks the one picture that should travel into the next page's view. */
export function carry(picture: HTMLElement | null): void {
  document.querySelectorAll<HTMLElement>(".stage, [data-carry]").forEach((n) => n.style.setProperty("view-transition-name", "none"));
  if (!picture) return;
  picture.style.setProperty("view-transition-name", "garment");
  picture.dataset.carry = "";
}

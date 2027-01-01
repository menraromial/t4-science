import { useSyncExternalStore } from "react";
import type { Theme } from "./api";
import { remember, remembered } from "./remember";

const system = window.matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();
system.addEventListener("change", () => listeners.forEach((l) => l()));

const isTheme = (value: string): value is Theme => ["system", "light", "dark"].includes(value);

/** The attribute drives `color-scheme`, and with it every light-dark() colour of the styles. */
export function applyTheme(theme: Theme) {
  if (document.documentElement.dataset.theme === theme) return;
  document.documentElement.dataset.theme = theme;
  remember("theme", theme);
  listeners.forEach((l) => l());
}

/** Before the first answer of the server, to avoid a flash of the other theme. */
export function restoreTheme() {
  const saved = remembered("theme");
  document.documentElement.dataset.theme = isTheme(saved) ? saved : "system";
}

const isDark = () => {
  const theme = document.documentElement.dataset.theme;
  return theme === "dark" || (theme !== "light" && system.matches);
};

/** For the parts that are not coloured by the style sheet. */
export const useDark = () =>
  useSyncExternalStore((listener) => {
    listeners.add(listener);
    return () => void listeners.delete(listener);
  }, isDark);

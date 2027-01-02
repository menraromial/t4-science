import { fr } from "./fr";

/** English texts are the keys. A text missing from fr.ts does not compile. */
export type TextKey = keyof typeof fr;
export type Language = "en" | "fr";
type Values = Record<string, string | number>;

export const LANGUAGES: { id: Language; name: string }[] = [
  { id: "en", name: "English" },
  { id: "fr", name: "Français" },
];

let current: Language = "en";

/** Called by the root component before it renders: every text is read again. */
export function setLanguage(language: Language) {
  current = language;
  document.documentElement.lang = language;
}

export function t(key: TextKey, values: Values = {}): string {
  const text: string = current === "fr" ? fr[key] : key;
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ""));
}

/** Singular or plural. French uses the singular for zero. `{n}` is the number. */
export function count(n: number, one: TextKey, many: TextKey) {
  return t(n === 1 || (n === 0 && current === "fr") ? one : many, { n: formatNumber(n) });
}

/** Making one takes longer than writing a hundred numbers with it. */
const formats = new Map<string, Intl.NumberFormat>();

export function formatNumber(value: number, options: Intl.NumberFormatOptions = {}) {
  const key = `${current} ${JSON.stringify(options)}`;
  let format = formats.get(key);
  if (!format) formats.set(key, (format = new Intl.NumberFormat(locale(), { maximumSignificantDigits: 6, ...options })));
  return format.format(value);
}

/** Measure with one decimal: 12.3. */
export const formatTenth = (value: number) =>
  formatNumber(Math.round(value * 10) / 10 || 0, { maximumSignificantDigits: 21, minimumFractionDigits: 1, maximumFractionDigits: 1, roundingPriority: "lessPrecision" });

/** Day written as 2027-01-31, in words. */
export const formatDay = (day: string) =>
  new Intl.DateTimeFormat(locale(), { dateStyle: "long", timeZone: "UTC" }).format(new Date(day));

/** Unit written after a number. English does not put a space before the percent sign. */
export const withUnit = (unit: string) =>
  unit === "%" && current === "en" ? unit : `\u00a0${unit}`;

const locale = () => (current === "fr" ? "fr-FR" : "en-US");

/** Name of a language in the language of the interface. */
export function languageName(code: string) {
  const name = new Intl.DisplayNames([locale()], { type: "language" }).of(code) ?? code;
  return name.charAt(0).toLocaleUpperCase(locale()) + name.slice(1);
}

const STEPS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["minute", 60],
  ["hour", 3600],
  ["day", 86_400],
  ["month", 2_592_000],
  ["year", 31_536_000],
];

/** Time elapsed since a date in seconds, e.g. "3 h" in the sidebar. */
export function ago(seconds: number, style: "narrow" | "long" = "narrow") {
  const elapsed = Math.max(0, Date.now() / 1000 - seconds);
  if (elapsed < 60) return t("now");
  const [unit, length] = STEPS.findLast(([, size]) => elapsed >= size)!;
  const value = Math.floor(elapsed / length);
  if (style === "long") {
    return new Intl.RelativeTimeFormat(locale(), { numeric: "auto" }).format(-value, unit);
  }
  return new Intl.NumberFormat(locale(), { style: "unit", unit, unitDisplay: "narrow" }).format(value);
}

export function fileSize(bytes: number) {
  const units: TextKey[] = ["{n} B", "{n} kB", "{n} MB", "{n} GB", "{n} TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000;
    unit += 1;
  }
  const digits = value >= 100 ? 3 : 2;
  return t(units[unit]!, { n: formatNumber(value, { maximumSignificantDigits: digits }) });
}

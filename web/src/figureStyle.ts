import type { TextKey } from "./i18n";
import { t } from "./i18n";
import { isNeutral } from "./presets";
import type { AxesPart, FigurePart, Fonts, LineStyle, Preview, Style } from "./style";

/** What a figure style changes in the drawing. A missing setting keeps that of the kit. */
export interface Look {
  font?: string;
  fonts?: Fonts;
  colors?: string[];
  ink?: string;
  background?: string;
  line_width?: number;
  marker_size?: number;
  axis_width?: number;
  frame?: NonNullable<AxesPart["frame"]>;
  ticks?: NonNullable<AxesPart["ticks"]>;
  grid?: NonNullable<AxesPart["grid"]>;
  grid_line?: LineStyle;
  grid_color?: string;
  legend_frame?: boolean;
}

export type FigureWidth = "column" | "full";

/** Settings that the user can give to a style of their own. */
export interface FigureStyleDraft {
  name: string;
  widths_in: { column?: number; full: number };
  max_height_in?: number;
  text_pt?: [number, number];
  size: number;
  style: "paper" | "nature";
  look: Look;
  notes: string;
  /** Web pages that the style was made from, and the day they were read. */
  sources?: string[];
  read_on?: string;
}

export interface FigureStyle extends FigureStyleDraft {
  kind: "publication" | "general" | "own";
  source: string;
  read_on: string;
}

/** Hues of the kit, used when a style has no colours. Same lists as in paperfig.py. */
const KIT_COLORS = {
  paper: ["#4daf4a", "#e9b824", "#e4544b", "#f08a3e", "#8c4a2b", "#7a5ba8", "#b3326b", "#2f6db5"],
  nature: [
    "#f28c3a", "#9c2348", "#d6325a", "#dd5db6", "#9a63ac", "#d6b6de",
    "#a9c3e3", "#3a8dc4", "#1d5a8a", "#2f7d45", "#4daa62", "#a8d88e",
  ],
};
/** Font of the figures whose style names none. It depends on the machine. */
export let kitFont = "";
export const setKitFont = (name: string) => {
  kitFont = name;
};

/** Every setting of a look, with those of the kit where the style says nothing. */
export function fullLook({ look, style }: FigureStyleDraft): Required<Look> {
  const nature = style === "nature";
  return {
    font: kitFont,
    fonts: {},
    colors: KIT_COLORS[style],
    ink: "#1a1a1a",
    background: "#ffffff",
    line_width: nature ? 1.6 : 1.2,
    marker_size: nature ? 5 : 3.5,
    axis_width: nature ? 0.8 : 0.6,
    frame: "open",
    ticks: "out",
    grid: "none",
    grid_line: "-",
    grid_color: "#e6e6e6",
    legend_frame: false,
    ...look,
  };
}

/** Name of a font chosen on a figure. */
export const fontName = (font: string) => ({ sans: kitFont, serif: "Liberation Serif" })[font] ?? font;

/** Texts that can have a font of their own. */
export const FONT_ROLES: { key: keyof Fonts; label: TextKey }[] = [
  { key: "title", label: "Titles" },
  { key: "labels", label: "Names of the axes" },
  { key: "ticks", label: "Numbers of the axes" },
  { key: "legend", label: "Legend" },
  { key: "annotations", label: "Annotations" },
];

/** Font that a kind of text takes when nothing is chosen for it. */
export function inheritedFont(key: keyof Fonts, { font }: FigurePart, preview: Preview) {
  return font ? fontName(font) : (preview.fonts?.[key] ?? preview.font ?? kitFont);
}

/** The same fonts with one more, or one less. */
export function withFont(fonts: Fonts | undefined, key: keyof Fonts, font: string | undefined): Fonts | undefined {
  const { [key]: _before, ...others } = fonts ?? {};
  const next = font ? { ...others, [key]: font } : others;
  return Object.keys(next).length > 0 ? next : undefined;
}

const MM = 25.4;
export const toMm = (inches: number) => Number((inches * MM).toFixed(1));
export const toInches = (mm: number) => Number((mm / MM).toFixed(4));

const GENERAL: Record<string, TextKey> = {
  auto: "Automatic",
  article: "Article",
  thesis: "Thesis or report",
  slides: "Slides (16:9)",
  talk: "Talk",
  course: "Course",
};
/** The general styles have a name to translate; the others are proper nouns. */
export const styleName = (id: string, name: string) => (GENERAL[id] ? t(GENERAL[id]) : name);

export const widthName = (width: string) => (width === "column" ? t("one column") : t("full width"));
export const widthsOf = (style?: FigureStyleDraft): FigureWidth[] =>
  !style ? [] : style.widths_in.column ? ["column", "full"] : ["full"];

const GROUPS: { kind: FigureStyle["kind"]; title: TextKey }[] = [
  { kind: "own", title: "My styles" },
  { kind: "general", title: "General" },
  { kind: "publication", title: "Publications" },
];

/** Styles by origin, without the empty groups. */
export function grouped(styles: Record<string, FigureStyle>) {
  return GROUPS.map(({ kind, title }) => ({
    title,
    styles: Object.entries(styles).filter(([, style]) => style.kind === kind),
  })).filter((group) => group.styles.length > 0);
}

/** Settings of a style to start from, without what belongs to it only. */
export function copyOf({ kind: _k, source: _s, ...draft }: FigureStyle, name = ""): FigureStyleDraft {
  const { read_on, ...others } = draft;
  return { ...others, name, ...(draft.sources?.length && { read_on }) };
}

/** Style that gives to any figure the look this one got by hand. */
export function withEdits(draft: FigureStyleDraft, edits: Style, preview: Preview | null): FigureStyleDraft {
  const { figure = {}, axes = {}, series = {} } = edits;
  const before = fullLook(draft);
  const look: Look = { ...draft.look };
  if (figure.font) {
    look.font = fontName(figure.font);
    delete look.fonts;
  }
  if (figure.fonts) look.fonts = { ...look.fonts, ...figure.fonts };
  if (figure.background) look.background = figure.background;
  if (figure.lines) look.line_width = Number((before.line_width * figure.lines).toFixed(1));
  for (const key of ["frame", "ticks", "grid", "grid_line", "grid_color"] as const) {
    if (axes[key] !== undefined) Object.assign(look, { [key]: axes[key] });
  }
  if (axes.color) look.ink = axes.color;
  if (axes.width) look.axis_width = axes.width;
  if (Object.values(series).some((trace) => trace.color)) {
    const shown = (preview?.series ?? []).map((s) => s.key).filter((key) => !isNeutral(key));
    const chosen = [...shown, ...before.colors.filter((c) => !shown.includes(c))];
    look.colors = [...new Set(chosen.map((c) => series[c]?.color ?? c))].slice(0, 24);
  }
  const size = Number((draft.size * (figure.text ?? 1)).toFixed(1));
  return { ...draft, size, look };
}

/** Edits left to the figure once its style holds the others. Colours stay, since a script may fix its own. */
export function withoutEdits({ figure, axes: _axes, ...rest }: Style): Style {
  const { width, height } = figure ?? {};
  return { ...rest, ...((width || height) && { figure: { ...(width && { width }), ...(height && { height }) } }) };
}

import type { TextKey } from "./i18n";
import type { AxesPart, LineStyle, Marker, Preview, Style, Trace } from "./style";

export interface AxesPreset {
  id: string;
  name: TextKey;
  axes: AxesPart;
}

/** Looks of the axes. The first one leaves them to the script. */
export const AXES_PRESETS: AxesPreset[] = [
  { id: "original", name: "Original", axes: {} },
  {
    id: "lines",
    name: "Light lines",
    axes: { grid: "y", grid_line: "-", grid_color: "#e0e0e0", frame: "open" },
  },
  {
    id: "minimal",
    name: "Minimal",
    axes: { grid: "y", grid_line: "-", grid_color: "#d9d9d9", frame: "none", ticks: "none" },
  },
  {
    id: "frame",
    name: "Closed frame",
    axes: { grid: "none", frame: "closed", ticks: "in" },
  },
  {
    id: "dotted",
    name: "Frame and dots",
    axes: { grid: "xy", grid_line: ":", grid_color: "#9a9a9a", frame: "closed", ticks: "out" },
  },
  {
    id: "full-grid",
    name: "Full grid",
    axes: { grid: "xy", grid_line: "-", grid_color: "#e0e0e0", frame: "closed", ticks: "none" },
  },
];

export interface Palette {
  id: string;
  name: TextKey;
  colors: string[];
  /** Distinct lines and markers, to be read without colour. */
  patterns?: boolean;
}

export const PALETTES: Palette[] = [
  {
    // Okabe and Ito, readable by colour-blind people
    id: "accessible",
    name: "Colour-blind safe",
    colors: ["#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00", "#000000"],
  },
  {
    id: "bright",
    name: "Bright",
    colors: ["#2f6db5", "#e4544b", "#4daf4a", "#e9b824", "#7a5ba8", "#f08a3e", "#b3326b", "#8c4a2b"],
  },
  {
    id: "muted",
    name: "Muted",
    colors: ["#1f4e6b", "#a8322d", "#3fa58a", "#b3a12e", "#7b2f3b", "#5b7f95", "#8c6d46"],
  },
  {
    id: "grey",
    name: "Black and white",
    colors: ["#111111", "#6e6e6e", "#a3a3a3", "#3f3f3f", "#8a8a8a"],
    patterns: true,
  },
];

const LINES: LineStyle[] = ["-", "--", ":", "-."];
const MARKERS: Marker[] = ["o", "s", "^", "D", "v"];

/** True for a grey, a black or a white: marks and controls keep their shade. */
export function isNeutral(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
  return Math.max(r, g, b) - Math.min(r, g, b) < 24;
}

/** Give a colour of the palette to each coloured series. */
export function withPalette(style: Style, preview: Preview, palette: Palette | null): Style {
  const series: Record<string, Trace> = { ...style.series };
  const colored = preview.series.filter(({ key }) => !isNeutral(key));
  colored.forEach(({ key }, i) => {
    const { color: _c, line, marker, ...rest } = series[key] ?? {};
    const members = preview.elements.filter((e) => e.series.includes(key));
    const next: Trace = { ...rest };
    if (palette) {
      next.color = palette.colors[i % palette.colors.length];
      if (palette.patterns) {
        next.line = LINES[i % LINES.length];
        // a marker is changed only where there is already one
        if (members.some((e) => e.marker !== undefined && e.marker !== "none")) {
          next.marker = MARKERS[i % MARKERS.length];
        }
      } else {
        next.line = line;
        next.marker = marker;
      }
    }
    series[key] = next;
  });
  return { ...style, series };
}

export const SWATCHES = [
  "#1a1a1a", "#6b6b6b", "#bdbdbd", "#2f6db5", "#0072b2", "#56b4e9", "#3fa58a", "#4daf4a",
  "#e9b824", "#f08a3e", "#e4544b", "#a8322d", "#b3326b", "#7a5ba8", "#8c4a2b",
];

export const COLORMAPS = [
  "viridis", "cividis", "magma", "inferno", "Blues", "Greys", "YlGnBu", "RdBu_r", "coolwarm", "PiYG_r",
];

import type { AxesPart, LineStyle, Marker, Preview, Style, Trace } from "./style";

export interface AxesPreset {
  id: string;
  name: string;
  axes: AxesPart;
}

/** Habillages des axes. Le premier rend la main au script. */
export const AXES_PRESETS: AxesPreset[] = [
  { id: "origine", name: "Origine", axes: {} },
  {
    id: "lignes",
    name: "Lignes claires",
    axes: { grille: "y", grille_trait: "-", grille_couleur: "#e0e0e0", cadre: "ouvert" },
  },
  {
    id: "epure",
    name: "Épuré",
    axes: { grille: "y", grille_trait: "-", grille_couleur: "#d9d9d9", cadre: "sans", graduations: "aucune" },
  },
  {
    id: "cadre",
    name: "Cadre fermé",
    axes: { grille: "aucune", cadre: "ferme", graduations: "dedans" },
  },
  {
    id: "pointille",
    name: "Cadre et pointillés",
    axes: { grille: "xy", grille_trait: ":", grille_couleur: "#9a9a9a", cadre: "ferme", graduations: "dehors" },
  },
  {
    id: "quadrille",
    name: "Quadrillage",
    axes: { grille: "xy", grille_trait: "-", grille_couleur: "#e0e0e0", cadre: "ferme", graduations: "aucune" },
  },
];

export interface Palette {
  id: string;
  name: string;
  colors: string[];
  /** Traits et marqueurs distincts, pour une lecture sans couleur. */
  patterns?: boolean;
}

export const PALETTES: Palette[] = [
  {
    // Okabe et Ito, lisible par les daltoniens
    id: "accessible",
    name: "Accessible",
    colors: ["#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00", "#000000"],
  },
  {
    id: "vive",
    name: "Vive",
    colors: ["#2f6db5", "#e4544b", "#4daf4a", "#e9b824", "#7a5ba8", "#f08a3e", "#b3326b", "#8c4a2b"],
  },
  {
    id: "sobre",
    name: "Sobre",
    colors: ["#1f4e6b", "#a8322d", "#3fa58a", "#b3a12e", "#7b2f3b", "#5b7f95", "#8c6d46"],
  },
  {
    id: "gris",
    name: "Noir et blanc",
    colors: ["#111111", "#6e6e6e", "#a3a3a3", "#3f3f3f", "#8a8a8a"],
    patterns: true,
  },
];

const LINES: LineStyle[] = ["-", "--", ":", "-."];
const MARKERS: Marker[] = ["o", "s", "^", "D", "v"];

/** Vrai pour un gris, un noir ou un blanc : repères et témoins gardent leur teinte. */
export function isNeutral(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
  return Math.max(r, g, b) - Math.min(r, g, b) < 24;
}

/** Donne une couleur de la palette à chaque série colorée. */
export function withPalette(style: Style, preview: Preview, palette: Palette | null): Style {
  const series: Record<string, Trace> = { ...style.series };
  const colored = preview.series.filter(({ cle }) => !isNeutral(cle));
  colored.forEach(({ cle }, i) => {
    const { couleur: _c, trait, marqueur, ...rest } = series[cle] ?? {};
    const members = preview.elements.filter((e) => e.series.includes(cle));
    const next: Trace = { ...rest };
    if (palette) {
      next.couleur = palette.colors[i % palette.colors.length];
      if (palette.patterns) {
        next.trait = LINES[i % LINES.length];
        // un marqueur n'est changé que là où il y en a déjà
        if (members.some((e) => e.marqueur !== undefined && e.marqueur !== "aucun")) {
          next.marqueur = MARKERS[i % MARKERS.length];
        }
      } else {
        next.trait = trait;
        next.marqueur = marqueur;
      }
    }
    series[cle] = next;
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

import { useCallback, useEffect, useRef, useState } from "react";
import { message, type ProjectApi } from "./api";
import { t } from "./i18n";

export type LineStyle = "-" | "--" | ":" | "-.";
export type Marker = "none" | "o" | "s" | "^" | "v" | "D" | "P" | "X" | "*";

/** Fonts of some texts only. */
export type Fonts = Partial<Record<"title" | "labels" | "ticks" | "legend" | "annotations", string>>;

export interface FigurePart {
  /** In inches. */
  width?: number;
  height?: number;
  text?: number;
  lines?: number;
  /** Name of a font. "sans" and "serif" are in the files of the first versions. */
  font?: string;
  fonts?: Fonts;
  background?: string;
}
export interface AxesPart {
  grid?: "none" | "x" | "y" | "xy";
  grid_line?: LineStyle;
  grid_color?: string;
  grid_width?: number;
  frame?: "open" | "closed" | "none";
  ticks?: "out" | "in" | "none";
  color?: string;
  width?: number;
  background?: string;
}
/** Axes of one panel, and its share of the figure compared with the script. */
export interface PanelPart extends AxesPart {
  wide?: number;
  high?: number;
}
export type ScaleName = "linear" | "log" | "symlog";
/** One axis of a panel. */
export interface ScalePart {
  min?: number;
  max?: number;
  scale?: ScaleName;
  reversed?: boolean;
  step?: number;
  numbers?: boolean;
  rotation?: number;
  size?: number;
  names?: Record<string, string>;
}
export interface LegendPart {
  visible?: boolean;
  size?: number;
  frame?: boolean;
  columns?: number;
  position?: [number, number];
}
export type Hatch = "none" | "/" | "\\" | "x" | "-" | "|" | "." | "o" | "+" | "*";
export interface Trace {
  visible?: boolean;
  color?: string;
  width?: number;
  line?: LineStyle;
  marker?: Marker;
  size?: number;
  opacity?: number;
  fill?: number;
  colormap?: string;
  path?: "straight" | "smooth" | "steps";
  area?: number;
  every?: number;
  hollow?: boolean;
  edge?: string;
  edge_width?: number;
  hatch?: Hatch;
  thick?: number;
  order?: number;
}
export interface TextPart {
  visible?: boolean;
  text?: string;
  size?: number;
  bold?: boolean;
  italic?: boolean;
  font?: string;
  color?: string;
  rotation?: number;
  offset?: [number, number];
}

export type MarkKind =
  | "text" | "object" | "arrow" | "line" | "bracket" | "box" | "ellipse" | "triangle" | "diamond"
  | "hexagon" | "star" | "band" | "rule" | "pen";
export type Place = [number, number];
/** Annotation added to the figure. Its places are in the units of the axes of its panel. */
export interface Mark {
  kind: MarkKind;
  /** From 1, or 0 for the whole figure. */
  panel?: number;
  units?: "data" | "panel";
  at?: Place;
  start?: Place;
  end?: Place;
  to?: Place;
  points?: Place[];
  x?: number | Place;
  y?: number | Place;
  text?: string;
  name?: string;
  color?: string;
  fill?: string;
  width?: number;
  line?: LineStyle;
  opacity?: number;
  head?: "end" | "both" | "none";
  bend?: number;
  round?: number;
  size?: number;
  bold?: boolean;
  italic?: boolean;
  font?: string;
  rotation?: number;
  order?: "front" | "back";
}

/** Changes made on the image, which are lines of the script. A missing setting follows the rest of it. */
export interface Style {
  figure?: FigurePart;
  axes?: AxesPart;
  panels?: Record<string, PanelPart>;
  scales?: Record<string, ScalePart>;
  legends?: Record<string, LegendPart>;
  series?: Record<string, Trace>;
  elements?: Record<string, Trace>;
  texts?: Record<string, TextPart>;
  marks?: Mark[];
}

export type TextRole =
  | "title"
  | "x_label"
  | "y_label"
  | "annotation"
  | "figure_text"
  | "legend"
  | "legend_title";

export type Kind =
  | "curve"
  | "points"
  | "band"
  | "bars"
  | "shape"
  | "map"
  | "handle"
  | "text"
  | "legend";

/** Element of the figure and its current settings. */
export interface FigureElement {
  id: string;
  kind: Kind;
  panel: number;
  series: string[];
  color: string | null;
  role?: TextRole;
  text?: string;
  size?: number | null;
  bold?: boolean;
  font?: string;
  italic?: boolean;
  width?: number | null;
  line?: LineStyle | "" | null;
  marker?: Marker | "";
  opacity?: number;
  colormap?: string;
  visible: boolean;
  order: number;
  rotation?: number;
  /** Of a text. */
  box?: Box;
}

/** Axis of a panel as it is drawn. */
export interface Scale {
  min: number;
  max: number;
  scale: string;
  /** Neither dates nor categories. */
  plain: boolean;
  reversed: boolean;
  numbers: boolean;
  rotation: number;
  size: number;
  /** Labels that are words. */
  names: string[];
  box?: Box;
}
export interface Panel extends Required<AxesPart> {
  id: string;
  name: string;
  /** Its places are values of its axes. */
  measured: boolean;
  /** It has a place in a grid, where its share can change. */
  in_grid: boolean;
  box: Box;
  x: Scale;
  y: Scale;
}

export interface Preview {
  svg: string;
  elements: FigureElement[];
  series: Series[];
  axes: Required<Omit<AxesPart, "background">> | null;
  panels: Panel[];
  /** Annotations that can be seen, named by their rank from 1: "mark1". */
  marks: { id: string; box: Box }[];
  legends: {
    id: string;
    visible: boolean;
    frame: boolean;
    columns: number;
    entries: number;
    size: number;
    box: Box;
  }[];
  /** In inches. */
  width: number;
  height: number;
  /** Fonts of the figure, then those that its style gives to some texts. */
  font?: string;
  fonts?: Fonts;
  area: Box;
}
/** Colour of the script, and its name. Without one, the panel and the rank of the colour. */
export interface Series {
  key: string;
  name: string;
  panel?: number;
  rank?: number;
}

/** x, y, width, height, in the units of the SVG. */
export type Box = [number, number, number, number];

const EXPORT_DELAY = 900;
const MERGE_DELAY = 900;
const HISTORY = 100;

/** Remove the missing settings and the empty parts, to compare two styles. */
export function clean(style: Style): Style {
  const prune = (value: unknown): unknown => {
    if (Array.isArray(value)) return value.length ? value.map(prune) : undefined;
    if (!isRecord(value)) return value;
    const kept = Object.entries(value)
      .map(([k, v]) => [k, prune(v)] as const)
      .filter(([, v]) => v !== undefined && !(isRecord(v) && Object.keys(v).length === 0));
    return Object.fromEntries(kept);
  };
  return prune(style) as Style;
}
const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const same = (a: Style, b: Style) => JSON.stringify(a) === JSON.stringify(b);

export interface StyleEditor {
  style: Style;
  preview: Preview | null;
  busy: boolean;
  error: string;
  /** False for a diagram, whose look is in its source. */
  editable: boolean;
  /** Code of the figure with the changes, and the line of each one. */
  script: string;
  lines: Record<string, number>;
  canUndo: boolean;
  canRedo: boolean;
  /** `merge` groups the steps of one slider into a single step of the history. */
  change: (next: Style, merge?: string) => void;
  undo: () => void;
  redo: () => void;
}

/** Style of a figure: immediate preview, history, then update of the exports. */
export function useStyle(
  api: ProjectApi,
  name: string,
  revision: number,
  onExported: () => void,
): StyleEditor {
  const [style, setStyle] = useState<Style>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editable, setEditable] = useState(true);
  const [code, setCode] = useState({ script: "", lines: {} as Record<string, number> });
  const [past, setPast] = useState<Style[]>([]);
  const [future, setFuture] = useState<Style[]>([]);
  const session = useRef(newSession(api, name));
  const exported = useRef(onExported);
  exported.current = onExported;

  const flush = useCallback(async () => {
    const s = session.current;
    if (s.sending) return;
    s.sending = true;
    const shown = () => session.current === s;
    setBusy(true);
    // an edit already requested is saved even if another figure is opened meanwhile
    while (s.queued) {
      const wanted = s.queued;
      s.queued = null;
      try {
        const result = await s.api.setStyle(s.name, wanted);
        if (result.ok) {
          s.saved = wanted;
          s.dirty = true;
        }
        if (!shown()) continue;
        if (result.ok) {
          if (!s.queued) setPreview(result.preview);
          setCode({ script: result.script, lines: result.lines });
          setError("");
        } else if (!s.queued) {
          setStyle(s.saved);
          setError(explain(result.output));
        }
      } catch (e) {
        if (!shown()) continue;
        if (!s.queued) setStyle(s.saved);
        setError(message(e));
      }
    }
    s.sending = false;
    if (!shown()) return finish(s, exported.current);
    setBusy(false);
    window.clearTimeout(s.timer);
    s.timer = window.setTimeout(() => finish(s, exported.current), EXPORT_DELAY);
  }, []);

  // change of figure: the previous one is exported at once if it was edited
  useEffect(() => {
    const s = newSession(api, name);
    session.current = s;
    setStyle({});
    setPreview(null);
    setCode({ script: "", lines: {} });
    setPast([]);
    setFuture([]);
    setError("");
    setBusy(false);
    return () => {
      window.clearTimeout(s.timer);
      finish(s, exported.current);
    };
  }, [api, name]);

  useEffect(() => {
    const s = session.current;
    if (!name) return;
    api.style(name).then(
      (found) => {
        if (session.current !== s || s.sending || s.queued) return;
        s.saved = found.style;
        setEditable(found.editable);
        setCode({ script: found.script, lines: found.lines });
        if (!found.editable) return;
        setStyle(found.style);
        setError("");
        if (found.preview) setPreview(found.preview);
        else {
          // figure that has no drawing to edit yet: it is drawn once
          s.queued = found.style;
          void flush();
        }
      },
      () => undefined,
    );
  }, [api, name, revision, flush]);

  const apply = useCallback(
    (next: Style) => {
      setStyle(next);
      session.current.queued = next;
      window.clearTimeout(session.current.timer);
      void flush();
    },
    [flush],
  );

  const change = useCallback(
    (raw: Style, merge = "") => {
      const next = clean(raw);
      const s = session.current;
      if (same(next, style)) return;
      const now = Date.now();
      const merged = merge !== "" && s.merge === merge && now - s.changedAt < MERGE_DELAY;
      s.merge = merge;
      s.changedAt = now;
      if (!merged) setPast((p) => [...p.slice(-HISTORY), style]);
      setFuture([]);
      apply(next);
    },
    [style, apply],
  );

  const undo = useCallback(() => {
    const previous = past[past.length - 1];
    if (!previous) return;
    session.current.merge = "";
    setPast(past.slice(0, -1));
    setFuture([style, ...future]);
    apply(previous);
  }, [past, future, style, apply]);

  const redo = useCallback(() => {
    const next = future[0];
    if (!next) return;
    session.current.merge = "";
    setFuture(future.slice(1));
    setPast([...past, style]);
    apply(next);
  }, [past, future, style, apply]);

  return {
    style,
    preview,
    busy,
    error,
    editable,
    ...code,
    canUndo: past.length > 0,
    canRedo: future.length > 0,
    change,
    undo,
    redo,
  };
}

interface Session {
  api: ProjectApi;
  name: string;
  saved: Style;
  queued: Style | null;
  sending: boolean;
  dirty: boolean;
  timer: number;
  merge: string;
  changedAt: number;
}

const newSession = (api: ProjectApi, name: string): Session => ({
  api,
  name,
  saved: {},
  queued: null,
  sending: false,
  dirty: false,
  timer: 0,
  merge: "",
  changedAt: 0,
});

/** Last line of the output of the script, or a clear sentence for a badly written formula. */
function explain(output: string) {
  const last = output.trim().split("\n").pop() ?? "";
  return /Parse\w*Exception|mathtext/.test(output) ? t("the LaTeX formula is not valid.") : last;
}

/** Write PDF, SVG and PNG again. If it fails, the server does it at download time. */
function finish(s: Session, done: () => void) {
  if (!s.dirty) return;
  s.dirty = false;
  s.api.exportStyle(s.name).then(done, () => undefined);
}

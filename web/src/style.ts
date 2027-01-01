import { useCallback, useEffect, useRef, useState } from "react";
import { message, type ProjectApi } from "./api";
import { t } from "./i18n";

export type LineStyle = "-" | "--" | ":" | "-.";
export type Marker = "none" | "o" | "s" | "^" | "v" | "D" | "P" | "X" | "*";

/** Fonts of some texts only. */
export type Fonts = Partial<Record<"title" | "labels" | "ticks" | "legend" | "annotations", string>>;

export interface FigurePart {
  height?: number;
  text?: number;
  lines?: number;
  /** Name of a font. "sans" and "serif" are in the files of the first versions. */
  font?: string;
  fonts?: Fonts;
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
}
export interface LegendPart {
  visible?: boolean;
  frame?: boolean;
  columns?: number;
  position?: [number, number];
}
export interface Trace {
  color?: string;
  width?: number;
  line?: LineStyle;
  marker?: Marker;
  size?: number;
  opacity?: number;
  fill?: number;
  colormap?: string;
}
export interface TextPart {
  text?: string;
  size?: number;
  bold?: boolean;
  italic?: boolean;
  font?: string;
  color?: string;
  offset?: [number, number];
}

/** Edits saved in style.json. A missing setting follows the script. */
export interface Style {
  figure?: FigurePart;
  axes?: AxesPart;
  legends?: Record<string, LegendPart>;
  series?: Record<string, Trace>;
  elements?: Record<string, Trace>;
  texts?: Record<string, TextPart>;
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
}

export interface Preview {
  svg: string;
  elements: FigureElement[];
  series: Series[];
  axes: Required<AxesPart> | null;
  legends: {
    id: string;
    visible: boolean;
    frame: boolean;
    columns: number;
    entries: number;
    box: Box;
  }[];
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

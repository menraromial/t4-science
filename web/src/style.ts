import { useCallback, useEffect, useRef, useState } from "react";
import { api, message } from "./api";

export type LineStyle = "-" | "--" | ":" | "-.";
export type Marker = "aucun" | "o" | "s" | "^" | "v" | "D" | "P" | "X" | "*";

export interface FigurePart {
  hauteur?: number;
  texte?: number;
  traits?: number;
  police?: "sans" | "serif";
}
export interface AxesPart {
  grille?: "aucune" | "x" | "y" | "xy";
  grille_trait?: LineStyle;
  grille_couleur?: string;
  grille_epaisseur?: number;
  cadre?: "ouvert" | "ferme" | "sans";
  graduations?: "dehors" | "dedans" | "aucune";
  couleur?: string;
  epaisseur?: number;
}
export interface LegendPart {
  visible?: boolean;
  cadre?: boolean;
  colonnes?: number;
  position?: [number, number];
}
export interface Trace {
  couleur?: string;
  epaisseur?: number;
  trait?: LineStyle;
  marqueur?: Marker;
  taille?: number;
  opacite?: number;
  remplissage?: number;
  palette?: string;
}
export interface TextPart {
  texte?: string;
  taille?: number;
  gras?: boolean;
  italique?: boolean;
  couleur?: string;
  decalage?: [number, number];
}

/** Retouches enregistrées dans style.json. Un réglage absent suit le script. */
export interface Style {
  figure?: FigurePart;
  axes?: AxesPart;
  legendes?: Record<string, LegendPart>;
  series?: Record<string, Trace>;
  elements?: Record<string, Trace>;
  textes?: Record<string, TextPart>;
}

export type Genre =
  | "courbe"
  | "points"
  | "bande"
  | "barres"
  | "forme"
  | "carte"
  | "repere"
  | "texte"
  | "legende";

/** Élément de la figure et ses réglages actuels. */
export interface FigureElement {
  id: string;
  genre: Genre;
  panneau: number;
  series: string[];
  couleur: string | null;
  role?: string;
  texte?: string;
  taille?: number | null;
  gras?: boolean;
  italique?: boolean;
  epaisseur?: number | null;
  trait?: LineStyle | "" | null;
  marqueur?: Marker | "";
  opacite?: number;
  palette?: string;
}

export interface Preview {
  svg: string;
  elements: FigureElement[];
  series: { cle: string; nom: string }[];
  axes: Required<AxesPart> | null;
  legendes: {
    id: string;
    visible: boolean;
    cadre: boolean;
    colonnes: number;
    entrees: number;
    boite: Box;
  }[];
  hauteur: number;
  zone: Box;
}
/** x, y, largeur, hauteur, dans les unités du SVG. */
export type Box = [number, number, number, number];

const EXPORT_DELAY = 900;
const MERGE_DELAY = 900;
const HISTORY = 100;

/** Retire les réglages absents et les parties vides, pour comparer deux styles. */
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
  canUndo: boolean;
  canRedo: boolean;
  /** `merge` réunit en une seule étape d'historique les pas d'un même curseur. */
  change: (next: Style, merge?: string) => void;
  undo: () => void;
  redo: () => void;
}

/** Style d'une figure : aperçu immédiat, historique, puis mise à jour des exports. */
export function useStyle(name: string, revision: number, onExported: () => void): StyleEditor {
  const [style, setStyle] = useState<Style>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [past, setPast] = useState<Style[]>([]);
  const [future, setFuture] = useState<Style[]>([]);
  const session = useRef(newSession(name));
  const exported = useRef(onExported);
  exported.current = onExported;

  const flush = useCallback(async () => {
    const s = session.current;
    if (s.sending) return;
    s.sending = true;
    const shown = () => session.current === s;
    setBusy(true);
    // une retouche déjà demandée est enregistrée même si l'on change de figure entre-temps
    while (s.queued) {
      const wanted = s.queued;
      s.queued = null;
      try {
        const result = await api.setStyle(s.name, wanted);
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

  // changement de figure : la précédente est exportée tout de suite si elle a été retouchée
  useEffect(() => {
    const s = newSession(name);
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
  }, [name]);

  useEffect(() => {
    const s = session.current;
    if (!name) return;
    api.style(name).then(
      (found) => {
        if (session.current !== s || s.sending || s.queued) return;
        s.saved = found.style;
        setStyle(found.style);
        setError("");
        if (found.preview) setPreview(found.preview);
        else {
          // figure produite avant les retouches à la souris : elle est dessinée une fois
          s.queued = found.style;
          void flush();
        }
      },
      () => undefined,
    );
  }, [name, revision, flush]);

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
    canUndo: past.length > 0,
    canRedo: future.length > 0,
    change,
    undo,
    redo,
  };
}

interface Session {
  name: string;
  saved: Style;
  queued: Style | null;
  sending: boolean;
  dirty: boolean;
  timer: number;
  merge: string;
  changedAt: number;
}

const newSession = (name: string): Session => ({
  name,
  saved: {},
  queued: null,
  sending: false,
  dirty: false,
  timer: 0,
  merge: "",
  changedAt: 0,
});

/** Dernière ligne de la sortie du script, ou une phrase claire pour une formule mal écrite. */
function explain(output: string) {
  const last = output.trim().split("\n").pop() ?? "";
  return /Parse\w*Exception|mathtext/.test(output) ? "la formule LaTeX n'est pas valide." : last;
}

/** Réécrit PDF, SVG et PNG. En cas d'échec, le serveur les refera au téléchargement. */
function finish(s: Session, done: () => void) {
  if (!s.dirty) return;
  s.dirty = false;
  api.exportStyle(s.name).then(done, () => undefined);
}

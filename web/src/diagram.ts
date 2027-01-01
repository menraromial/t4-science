import { useCallback, useEffect, useRef, useState } from "react";
import { api as application, message, type Figure, type ProjectApi, type RunResult } from "./api";

/** Block, label or line of the source of a diagram. */
export interface DiagramElement {
  /** Rank in the source, which the edits refer to. */
  id: number;
  kind: "node" | "line";
  line: number;
  name: string;
  text: string;
  look: string;
  colour: string;
  movable: boolean;
  /** Written once in a loop, drawn several times. */
  repeated: boolean;
  connector: string;
  /** Element that holds the text of a line, or -1. */
  label: number;
  /** Elements that a container surrounds. */
  members: number[];
}

export type Point = [number, number];

/** Place of an element on the image, in millimetres from its top left corner. */
export interface Shape {
  id: number;
  line: number;
  name: string;
  /** Left, top, width, height. */
  box: [number, number, number, number] | null;
  /** Size of a drawn object, whose box also holds its text. */
  drawing: [number, number] | null;
  routes: Point[][];
}

export interface Sketch {
  width: number;
  height: number;
  /** Coordinates of the top left corner in the source, where y goes up. */
  left: number;
  top: number;
  count: number;
  colours: Record<string, string>;
  /** Objects that the source draws itself. */
  objects: string[];
  shapes: Shape[];
}

export const LOOKS = ["block", "box", "flat", "strong block", "decision", "database", "chip", "state"] as const;
export const LINES = ["flow", "dashed flow", "two-way flow", "thick flow", "link"] as const;
export const CONNECTORS = ["--", "-|", "|-"] as const;

/** One change, as the server reads it. Lengths are in millimetres, y goes up. */
export interface DiagramEdit {
  do: "set" | "move" | "delete" | "add" | "connect" | "attach";
  id?: number;
  also?: number[];
  alone?: boolean;
  end?: "start" | "end";
  other?: number;
  name?: string;
  other_name?: string;
  x?: number;
  y?: number;
  text?: string;
  look?: string;
  colour?: string;
  width?: number;
  height?: number;
  connector?: string;
}

/** A line break is `\\` in the source, and a real one in the fields. The server writes `%` as `\%` again. */
export const shownText = (text: string) => text.replace(/\s*\\\\(?!\[)\s*/g, "\n").replace(/\\([%&#_])/g, "$1");
export const typedText = (text: string) => text.trim().replace(/\s*\n\s*/g, "\\\\");
/** Text without its commands, to name a block. */
export const plainText = (text: string) =>
  text
    .replace(/\\\\(\[[^\]]*\])?/g, " ")
    .replace(/\\([%&#_$])/g, "$1")
    .replace(/\\([A-Za-z]+\s*|.)/g, "")
    .replace(/[{}$]/g, "")
    .trim();

/** Place of the drawing of an object without its text, and of the whole of another block. */
export function solid({ box, drawing }: Shape): [number, number, number, number] {
  const [x, y, width, height] = box!;
  return drawing ? [x + (width - drawing[0]) / 2, y, drawing[0], Math.min(drawing[1], height)] : [x, y, width, height];
}

/** Delete elements, the last ones first: the ranks of the others do not change. */
export const deletion = (sketch: Sketch, ids: number[]): DiagramEdit[] =>
  [...ids]
    .sort((a, b) => b - a)
    .map((id) => {
      const shape = sketch.shapes.find((s) => s.id === id && s.box);
      const box = shape && solid(shape);
      return { do: "delete", id, ...(box && { width: box[2], height: box[3] }) };
    });

type Moves = Record<number, Point>;

interface Props {
  api: ProjectApi;
  figure: Figure | null;
  /** Source typed in the editor, or null. */
  edited: string | null;
  setEdited: (source: string | null) => void;
  onDrawn: (result: RunResult) => Promise<unknown>;
}

export interface SketchEditor {
  sketch: Sketch | null;
  elements: DiagramElement[];
  /** False while the blocks of the image are not those of the source. */
  ready: boolean;
  /** Blocks already moved in the source, that the image does not show yet. */
  moves: Moves;
  drawing: boolean;
  error: string;
  canUndo: boolean;
  canRedo: boolean;
  /** `moves` is what the image shows until it is drawn again. */
  apply: (edits: DiagramEdit[], moves?: Moves) => void;
  undo: () => void;
  redo: () => void;
}

const HISTORY = 200;
const NOTHING: never[] = [];

/** Changes made on the image of a diagram: its source at once, then its drawing. */
export function useSketch({ api, figure, edited, setEdited, onDrawn }: Props): SketchEditor {
  const name = figure?.name ?? "";
  const script = figure?.script ?? "";
  const [known, setKnown] = useState<{ source: string; elements: DiagramElement[] } | null>(null);
  const [past, setPast] = useState<string[]>([]);
  const [future, setFuture] = useState<string[]>([]);
  const [moved, setMoved] = useState<{ source: string; moves: Moves }[]>([]);
  const [drawing, setDrawing] = useState(false);
  const [error, setError] = useState("");
  const source = edited ?? script;
  // the edits follow each other, each one on the source left by the one before
  const latest = useRef(source);
  const edits = useRef(Promise.resolve());
  const saving = useRef(false);
  const wanted = useRef<string | null>(null);
  const drawn = useRef(onDrawn);
  drawn.current = onDrawn;
  latest.current = source;

  // another source than ours: the agent, the editor or a former version
  const ours = useRef(new Set<string>());
  useEffect(() => {
    if (!figure) return;
    if (!ours.current.has(script)) {
      ours.current = new Set([script]);
      setPast([]);
      setFuture([]);
      setMoved([]);
    }
    setMoved((all) => all.slice(all.findLastIndex((m) => m.source === script) + 1));
  }, [figure, script]);

  const save = useCallback(
    async (next: string) => {
      wanted.current = next;
      if (saving.current) return;
      saving.current = true;
      setDrawing(true);
      while (wanted.current !== null) {
        const now: string = wanted.current;
        wanted.current = null;
        try {
          const result = await api.saveScript(name, now, true);
          if (wanted.current !== null) continue; // a later change is on its way
          if (!result.ok) setMoved([]);
          await drawn.current(result);
        } catch (e) {
          setMoved([]);
          setError(message(e));
        }
      }
      saving.current = false;
      setDrawing(false);
    },
    [api, name],
  );

  const show = useCallback(
    (next: string) => {
      latest.current = next;
      ours.current.add(next);
      setEdited(next);
      void save(next);
    },
    [save, setEdited],
  );

  const apply = useCallback(
    (changes: DiagramEdit[], moves?: Moves) => {
      edits.current = edits.current.then(async () => {
        const before = latest.current;
        setError("");
        try {
          const made = await application.editDiagram(before, changes);
          if (made.source === before) return;
          setKnown(made);
          setPast((p) => [...p.slice(-HISTORY), before]);
          setFuture([]);
          // kept even without a move: this source can be the only one drawn of several
          setMoved((all) => [...all, { source: made.source, moves: moves ?? {} }]);
          show(made.source);
        } catch (e) {
          setError(message(e));
        }
      });
    },
    [show],
  );

  const travel = (from: string[], to: (sources: string[]) => void, rest: (sources: string[]) => void, other: string[]) => {
    const next = from[from.length - 1];
    if (next === undefined) return;
    rest(from.slice(0, -1));
    to([...other, latest.current]);
    setMoved([]);
    setError("");
    show(next);
  };

  const elements = known?.source === source ? known.elements : source === script ? (figure?.elements ?? NOTHING) : null;
  const sketch = figure?.sketch ?? null;
  const moves = moved.reduce<Moves>((all, one) => {
    const sum = { ...all };
    for (const [id, [x, y]] of Object.entries(one.moves)) {
      const [dx, dy] = sum[Number(id)] ?? [0, 0];
      sum[Number(id)] = [dx + x, dy + y];
    }
    return sum;
  }, {});
  return {
    sketch,
    elements: elements ?? NOTHING,
    ready: elements !== null && elements.length === sketch?.count,
    moves,
    drawing,
    error,
    canUndo: past.length > 0,
    canRedo: future.length > 0,
    apply,
    undo: () => travel(past, setFuture, setPast, future),
    redo: () => travel(future, setPast, setFuture, past),
  };
}

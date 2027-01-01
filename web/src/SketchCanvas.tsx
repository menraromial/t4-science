import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { deletion, plainText, shownText, solid, typedText, type DiagramElement, type Point, type Shape, type SketchEditor } from "./diagram";
import { DRAGGED } from "./DiagramPalette";
import { t } from "./i18n";
import { pictureOf } from "./objects";

export type Tool = "select" | "add" | "connect";
type Box = [number, number, number, number];

interface Props {
  src: string;
  alt: string;
  /** Width of the image on the screen, in pixels. */
  width: number;
  /** Form or object that the tool "add" places. */
  adding: string;
  editor: SketchEditor;
  tool: Tool;
  onTool: (tool: Tool) => void;
  /** Elements that are selected. */
  selected: number[];
  onSelect: (ids: number[]) => void;
  /** A click on what can only be changed in the source. */
  onLine: (line: number) => void;
}

/** What the pointer is doing. Positions are in millimetres of the image. */
type Action =
  | { kind: "move"; from: Point; by: Point; moving: boolean }
  | { kind: "size"; from: Point; id: number; box: Box; drawn: boolean; by: Point }
  | { kind: "connect"; from: Shape; to: Point; over: Shape | null }
  | { kind: "attach"; id: number; end: "start" | "end"; fixed: Point; to: Point; over: Shape | null };

/** Text being typed on the image: of an element, or of a new block. */
interface Typing {
  id: number;
  at: Point;
  box: Box | null;
  text: string;
  /** Form of a new block. */
  look?: string;
}

const START = 3; // pixels before a press becomes a move
const SNAP = 6; // pixels
const NUDGE = 0.5; // millimetres
const MARGIN = 0.4; // millimetres around a block, for the width of its edge
const SMALLEST = 2; // millimetres
const NEW_BLOCK: Point = [16, 6]; // size shown before a new block is drawn, in millimetres
const NEW_OBJECT = 11;
const area = (shape: Shape) => (shape.box ? shape.box[2] * shape.box[3] : 0);
const ALONE = { x: null, y: null } as { x: number | null; y: number | null };

/** Image of a diagram whose blocks and lines can be changed. */
export function SketchCanvas({ src, alt, width, adding, editor, tool, onTool, selected, onSelect, onLine }: Props) {
  const { elements, ready, moves, apply } = editor;
  const sketch = editor.sketch!;
  const surface = useRef<SVGSVGElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const [action, setAction] = useState<Action | null>(null);
  const [typing, setTyping] = useState<Typing | null>(null);
  const [guides, setGuides] = useState(ALONE);
  const [hover, setHover] = useState<Point | null>(null);
  // the surface holds the pointer: a double click never reaches the shapes
  const pressed = useRef<{ shape: Shape | null; at: number; twice: boolean }>({ shape: null, at: 0, twice: false });
  const nudge = useRef<{ by: Point; timer: number }>({ by: [0, 0], timer: 0 });
  const [nudged, setNudged] = useState<Point>([0, 0]);

  const element = (id: number): DiagramElement | undefined => (ready && id >= 0 ? elements[id] : undefined);
  const labels = useMemo(() => new Set(elements.map((e) => e.label).filter((id) => id >= 0)), [elements]);
  const { nodes, lines } = useMemo(() => {
    // the smallest blocks last, above those that contain them
    const boxes = sketch.shapes.filter((s) => s.box && elements[s.id]?.look !== "spacer").sort((a, b) => area(b) - area(a));
    return { nodes: boxes, lines: sketch.shapes.filter((s) => s.routes.length > 0) };
  }, [sketch, elements]);
  const around = (shape: Shape) => (element(shape.id)?.members.length ?? 0) > 0;
  const inside = (ids: number[]) => new Set(ids.flatMap((id) => [id, ...(element(id)?.members ?? [])]));
  const movable = selected.filter((id) => element(id)?.movable);

  useEffect(() => () => window.clearTimeout(nudge.current.timer), []);

  /** Position of the pointer, in millimetres of the image. */
  const place = (e: { clientX: number; clientY: number }): Point => {
    const box = surface.current!.getBoundingClientRect();
    return [((e.clientX - box.left) / box.width) * sketch.width, ((e.clientY - box.top) / box.height) * sketch.height];
  };
  const pixel = () => sketch.width / surface.current!.getBoundingClientRect().width;
  const under = ([x, y]: Point) =>
    nodes.findLast(({ id, box }) => {
      const found = element(id);
      if (!found || labels.has(id) || !box) return false;
      return x >= box[0] && x <= box[0] + box[2] && y >= box[1] && y <= box[1] + box[3];
    }) ?? null;

  /** Bring a move to the edges and centres of the other blocks. */
  const snapped = ([dx, dy]: Point): Point => {
    const gone = inside(movable);
    const first = nodes.find((s) => s.id === movable[0]);
    const main = first && solid(first);
    if (!main) return [dx, dy];
    const reach = SNAP * pixel();
    const others = nodes.filter((s) => s.id >= 0 && !gone.has(s.id) && !labels.has(s.id) && !around(s)).map(solid);
    const along = (axis: 0 | 1, by: number) => {
      const size = main[axis + 2]!;
      let best = { by, at: null as number | null, far: reach };
      for (const other of others) {
        const start = other[axis]!;
        const length = other[axis + 2]!;
        for (const share of [0.5, 0, 1]) {
          const goal = start + length * share;
          const far = Math.abs(main[axis]! + size * share + by - goal);
          if (far < best.far) best = { by: goal - main[axis]! - size * share, at: goal, far };
        }
      }
      return best;
    };
    const [x, y] = [along(0, dx), along(1, dy)];
    setGuides({ x: x.at, y: y.at });
    return [x.by, y.by];
  };

  /** A new block goes in the row or the column of another one when it is close to it. */
  const aligned = (point: Point): Point => {
    const reach = 2 * SNAP * pixel();
    const centres = nodes.filter((s) => s.id >= 0 && !labels.has(s.id) && !around(s)).map((s) => centre(solid(s)));
    const along = (axis: 0 | 1) =>
      centres.reduce((best, c) => (Math.abs(c[axis] - point[axis]) < Math.abs(best - point[axis]) ? c[axis] : best), point[axis] + reach);
    const found = [along(0), along(1)].map((v, axis) => (Math.abs(v - point[axis]!) < reach ? v : point[axis]!)) as Point;
    const there = under(found);
    return there && !around(there) ? point : found; // not on top of another one
  };

  const move = ([dx, dy]: Point, alone: boolean) => {
    if (!movable.length || Math.hypot(dx, dy) < 0.05) return;
    const shown = Object.fromEntries([...inside(movable)].map((id) => [id, [dx, dy] as Point]));
    apply([{ do: "move", id: movable[0], also: movable.slice(1), x: dx, y: -dy, alone }], shown);
  };
  const remove = () => {
    if (!selected.length) return;
    apply(deletion(sketch, selected));
    onSelect([]);
  };

  const press = (shape: Shape, e: PointerEvent) => {
    if (e.button !== 0) return;
    const found = element(shape.id);
    if (!found) {
      if (ready && shape.line) onLine(shape.line);
      return;
    }
    e.stopPropagation();
    frame.current?.focus({ preventScroll: true });
    surface.current!.setPointerCapture(e.pointerId);
    const from = place(e);
    const { shape: before, at: last } = pressed.current;
    pressed.current = { shape, at: e.timeStamp, twice: before === shape && e.timeStamp - last < 400 };
    if (tool === "connect") {
      if (found.kind === "node") setAction({ kind: "connect", from: shape, to: from, over: null });
      return;
    }
    if (tool === "add") return;
    if (e.shiftKey) {
      onSelect(selected.includes(shape.id) ? selected.filter((id) => id !== shape.id) : [...selected, shape.id]);
      return;
    }
    if (!selected.includes(shape.id)) onSelect([shape.id]);
    if (found.movable) setAction({ kind: "move", from, by: [0, 0], moving: false });
  };

  const drag = (e: PointerEvent) => {
    const at = place(e);
    if (tool === "add") setHover(aligned(at));
    if (!action) return;
    if (action.kind === "connect" || action.kind === "attach") {
      return setAction({ ...action, to: at, over: under(at) });
    }
    const by: Point = [at[0] - action.from[0], at[1] - action.from[1]];
    if (action.kind === "size") return setAction({ ...action, by });
    if (!action.moving && Math.hypot(...by) < START * pixel()) return;
    setAction({ ...action, by: snapped(by), moving: true });
  };

  const release = (e: PointerEvent) => {
    const done = action;
    setAction(null);
    setGuides(ALONE);
    if (tool === "add") {
      if (ready && !typing) start(adding, place(e));
      return;
    }
    const { shape, twice } = pressed.current;
    if (done?.kind === "move" && done.moving) return move(done.by, !e.altKey);
    if (twice && shape && tool === "select") {
      pressed.current = { shape: null, at: 0, twice: false };
      return write(shape);
    }
    if (!done) return;
    if (done.kind === "size") {
      if (Math.hypot(...done.by) < 0.3) return;
      // a block grows from its centre or from its side: only its size is known
      const [width, height] = grown(done.box, done.by, done.drawn);
      return apply([{ do: "set", id: done.id, width, height }]);
    }
    if (done.kind === "connect" && done.over && done.over !== done.from) {
      const [a, b] = [done.from, done.over];
      apply([{ do: "connect", id: a.id, other: b.id, name: a.name, other_name: b.name, connector: between(solid(a), solid(b)) }]);
      onTool("select");
    }
    if (done.kind === "attach" && done.over) {
      apply([{ do: "attach", id: done.id, end: done.end, other: done.over.id, other_name: done.over.name }]);
    }
  };

  /** A new block waits for its text. */
  const start = (look: string, point: Point) => setTyping({ id: -1, at: aligned(point), box: null, text: "", look });
  const write = (shape: Shape) => {
    const found = element(shape.id);
    if (!found) return;
    const text = found.kind === "line" ? (element(found.label)?.text ?? "") : found.text;
    const { box, drawing } = shape;
    // the text of an object is below its drawing
    const above = drawing ? Math.min(drawing[1], box![3] - 1) : 0;
    const at: Point = box ? [box[0] + box[2] / 2, box[1] + (above + box[3]) / 2] : middle(shape.routes);
    setTyping({ id: shape.id, at, box: shape.box, text: shownText(text) });
  };
  const written = (text: string | null) => {
    const done = typing;
    setTyping(null);
    setHover(null);
    frame.current?.focus({ preventScroll: true });
    if (!done || text === null) return;
    if (done.id >= 0) return text === done.text ? undefined : apply([{ do: "set", id: done.id, text: typedText(text) }]);
    onSelect([elements.length]); // written after the others
    const [x, y] = [sketch.left + done.at[0], sketch.top - done.at[1]];
    apply([{ do: "add", x, y, text: typedText(text), look: done.look }]);
    onTool("select");
  };

  const key = (e: KeyboardEvent) => {
    if (typing) return;
    const control = e.ctrlKey || e.metaKey;
    const step = e.shiftKey ? 4 * NUDGE : NUDGE;
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (control && e.key.toLowerCase() === "z") (e.shiftKey ? editor.redo : editor.undo)();
    else if (control && e.key.toLowerCase() === "y") editor.redo();
    else if (e.key === "Escape") {
      setAction(null);
      onTool("select");
      onSelect([]);
    } else if (!ready || !selected.length) return;
    else if (e.key === "Delete" || e.key === "Backspace") remove();
    else if (e.key === "Enter") {
      const shape = sketch.shapes.find((s) => s.id === selected[0]);
      if (shape) write(shape);
    } else if (way && movable.length) {
      const waiting = nudge.current;
      waiting.by = [waiting.by[0] + way[0]! * step, waiting.by[1] + way[1]! * step];
      setNudged(waiting.by);
      window.clearTimeout(waiting.timer);
      waiting.timer = window.setTimeout(() => {
        move(waiting.by, true);
        waiting.by = [0, 0];
        setNudged([0, 0]);
      }, 450);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  };

  const going = action?.kind === "move" ? action.by : nudged;
  const leaving = inside(action?.kind === "move" || nudged[0] || nudged[1] ? movable : []);
  const offset = (id: number): Point => {
    const [x, y] = moves[id] ?? [0, 0];
    return leaving.has(id) ? [x + going[0], y + going[1]] : [x, y];
  };
  const moved = (box: Box, id: number): Box => {
    const [x, y] = offset(id);
    return [box[0] + x, box[1] + y, box[2], box[3]];
  };
  const ghosts = nodes.filter((s) => s.id >= 0 && offset(s.id).some((v) => Math.abs(v) > 0.01));
  const only = selected.length === 1 ? element(selected[0]!) : undefined;
  const chosen = only && sketch.shapes.find((s) => s.id === only.id);
  const resizable = only?.kind === "node" && !only.members.length && !labels.has(only.id) && chosen?.box;
  const sized = action?.kind === "size" ? action : null;
  const fresh = typing?.look ? typing : tool === "add" && hover && !typing ? { at: hover, look: adding } : null;
  const over = action?.kind === "connect" || action?.kind === "attach" ? action.over : null;

  return (
    <div
      ref={frame}
      className="sketch"
      data-tool={tool}
      data-ready={ready}
      style={{ width, aspectRatio: `${sketch.width} / ${sketch.height}` }}
      tabIndex={0}
      role="application"
      aria-label={t("Image of the diagram, to change its blocks and arrows")}
      onKeyDown={key}
    >
      <img src={src} alt={alt} draggable={false} />
      <svg
        ref={surface}
        viewBox={`0 0 ${sketch.width} ${sketch.height}`}
        preserveAspectRatio="none"
        onPointerDown={(e) => {
          if (e.button !== 0) return;
          frame.current?.focus({ preventScroll: true });
          if (tool === "select") onSelect([]);
        }}
        onPointerMove={drag}
        onPointerLeave={() => setHover(null)}
        onDragOver={(e) => {
          if (!ready || !e.dataTransfer.types.includes(DRAGGED)) return;
          e.preventDefault();
          e.dataTransfer.dropEffect = "copy";
        }}
        onDrop={(e) => {
          const look = e.dataTransfer.getData(DRAGGED);
          if (!look || !ready) return;
          e.preventDefault();
          start(look, place(e));
        }}
        onPointerUp={release}
        onPointerCancel={() => {
          setAction(null);
          setGuides(ALONE);
        }}
      >
        {/* a block can go around the drawing, which then grows */}
        <rect className="around" x={-sketch.width} y={-sketch.height} width={3 * sketch.width} height={3 * sketch.height} />
        {nodes.filter(around).map((shape, index) => block(shape, `c${index}`))}
        {lines.map((shape, index) => {
          const d = shape.routes.map((r) => `M${r.map(([x, y]) => `${x} ${y}`).join("L")}`).join("");
          return (
            <g
              key={`l${index}`}
              className="sketch-line"
              data-selected={selected.includes(shape.id) || undefined}
              onPointerDown={(e) => press(shape, e)}
            >
              <path className="seen" d={d} />
              <path className="reach" d={d} />
            </g>
          );
        })}
        {ghosts.map(({ box }, index) => (
          <rect key={index} className="veil" x={box![0]} y={box![1]} width={box![2]} height={box![3]} />
        ))}
        {ghosts.map(({ id, box }, index) => {
          const [x, y, width, height] = padded(box!);
          const [dx, dy] = offset(id);
          return (
            <svg key={index} x={x + dx} y={y + dy} width={width} height={height} viewBox={`${x} ${y} ${width} ${height}`}>
              <image href={src} width={sketch.width} height={sketch.height} preserveAspectRatio="none" />
            </svg>
          );
        })}
        {nodes.filter((s) => !around(s)).map((shape, index) => block(shape, `n${index}`))}
        {guides.x !== null && <path className="guide" d={`M${guides.x} 0V${sketch.height}`} />}
        {guides.y !== null && <path className="guide" d={`M0 ${guides.y}H${sketch.width}`} />}
        {sized && (
          <rect
            className="sizing"
            x={sized.box[0]}
            y={sized.box[1]}
            width={grown(sized.box, sized.by, sized.drawn)[0]}
            height={grown(sized.box, sized.by, sized.drawn)[1]}
          />
        )}
        {action?.kind === "connect" && <Pull from={centre(solid(action.from))} to={action.to} />}
        {action?.kind === "attach" && <Pull from={action.fixed} to={action.to} />}
        {fresh && <Fresh look={fresh.look!} at={fresh.at} />}
        {over?.box && <rect className="target" x={over.box[0]} y={over.box[1]} width={over.box[2]} height={over.box[3]} />}
      </svg>
      {ready && !action && !typing && resizable && (
        <button
          type="button"
          className="handle corner"
          tabIndex={-1}
          aria-label={t("Change the size")}
          title={t("Change the size")}
          style={at(moved(solid(chosen), chosen.id), 1, 1)}
          onPointerDown={(e) => {
            e.preventDefault();
            surface.current!.setPointerCapture(e.pointerId);
            setAction({ kind: "size", from: place(e), id: only.id, box: solid(chosen), drawn: chosen.drawing !== null, by: [0, 0] });
          }}
        />
      )}
      {ready && !action && !typing && only?.kind === "line" && !only.repeated && chosen?.routes.length === 1 &&
        (["start", "end"] as const).map((end) => {
          const route = chosen.routes[0]!;
          const point = end === "start" ? route[0]! : route[route.length - 1]!;
          const fixed = end === "start" ? route[route.length - 1]! : route[0]!;
          return (
            <button
              key={end}
              type="button"
              className="handle"
              tabIndex={-1}
              aria-label={t("Bring this end to another block")}
              title={t("Bring this end to another block")}
              style={at([point[0], point[1], 0, 0], 0, 0)}
              onPointerDown={(e) => {
                e.preventDefault();
                surface.current!.setPointerCapture(e.pointerId);
                setAction({ kind: "attach", id: only.id, end, fixed, to: point, over: null });
              }}
            />
          );
        })}
      {typing && <TextField key={typing.id} typing={typing} style={at([...below(typing), 0, 0], 0, 0)} width={typing.box ? typing.box[2] / sketch.width : 0} onDone={written} />}
    </div>
  );

  function at([x, y, width, height]: Box, right: number, bottom: number) {
    return { left: `${(100 * (x + right * width)) / sketch.width}%`, top: `${(100 * (y + bottom * height)) / sketch.height}%` };
  }

  function block(shape: Shape, name: string) {
    const [x, y, width, height] = moved(shape.box!, shape.id);
    const found = element(shape.id);
    return (
      <rect
        key={name}
        className="sketch-block"
        data-selected={(found && selected.includes(shape.id)) || undefined}
        data-fixed={!found?.movable || undefined}
        {...{ x, y, width, height }}
        onPointerDown={(e) => press(shape, e)}
      >
        <title>
          {found ? plainText(found.text) || found.name : t("Line {line} of the source", { line: shape.line })}
        </title>
      </rect>
    );
  }
}

/** The name of a new object is typed below it. */
const below = ({ at, look }: Typing): Point => [at[0], at[1] + (look && pictureOf(look) ? NEW_OBJECT / 2 + 4 : 0)];

/** Size of a block whose corner is dragged. A drawing keeps its proportions. */
function grown([, , width, height]: Box, [dx, dy]: Point, drawn: boolean): Point {
  if (!drawn) return [Math.max(SMALLEST, width + dx), Math.max(SMALLEST, height + dy)];
  const ratio = Math.max((width + dx) / width, (height + dy) / height, SMALLEST / Math.min(width, height));
  return [width * ratio, height * ratio];
}

/** What is about to be placed. */
function Fresh({ look, at: [x, y] }: { look: string; at: Point }) {
  const picture = pictureOf(look);
  const [width, height] = picture ? [1.5 * NEW_OBJECT, NEW_OBJECT] : NEW_BLOCK;
  const place = { x: x - width / 2, y: y - height / 2, width, height };
  return picture ? <image className="fresh" href={picture} {...place} /> : <rect className="fresh" {...place} />;
}

const Pull = ({ from, to }: { from: Point; to: Point }) => (
  <path className="pull" d={`M${from[0]} ${from[1]}L${to[0]} ${to[1]}`} />
);

interface FieldProps {
  typing: Typing;
  style: { left: string; top: string };
  /** Share of the width of the image that the block takes. */
  width: number;
  /** Null when the user gives up. */
  onDone: (text: string | null) => void;
}

/** Text typed in its place. Enter keeps it, Shift+Enter starts a line, Escape gives up. */
function TextField({ typing, style, width, onDone }: FieldProps) {
  const [text, setText] = useState(typing.text);
  const done = useRef(false);
  const finish = (value: string | null) => {
    if (done.current) return;
    done.current = true;
    onDone(value);
  };
  return (
    <textarea
      className="sketch-text"
      autoFocus
      aria-label={t("Text")}
      placeholder={typing.id < 0 ? t("Its text") : undefined}
      value={text}
      rows={Math.max(1, text.split("\n").length)}
      style={{ ...style, width: `max(150px, ${100 * width}%)` }}
      onFocus={(e) => e.currentTarget.select()}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => finish(text)}
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === "Escape") finish(null);
        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
          e.preventDefault();
          finish(text);
        }
      }}
    />
  );
}

const padded = ([x, y, width, height]: Box): Box => [x - MARGIN, y - MARGIN, width + 2 * MARGIN, height + 2 * MARGIN];
const centre = ([x, y, width, height]: Box): Point => [x + width / 2, y + height / 2];

/** Straight when the blocks face each other, else with a corner. */
function between(a: Box, b: Box) {
  const facing = (axis: 0 | 1) => a[axis] < b[axis] + b[(axis + 2) as 2 | 3] && b[axis] < a[axis] + a[(axis + 2) as 2 | 3];
  return facing(0) || facing(1) ? "--" : "-|";
}

/** Point in the middle of a line. */
function middle(routes: Point[][]): Point {
  const route = routes[0] ?? [[0, 0]];
  const index = Math.floor((route.length - 1) / 2);
  const [a, b] = [route[index]!, route[index + 1] ?? route[index]!];
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}

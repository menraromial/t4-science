import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { DRAGGED } from "./DiagramPalette";
import { t } from "./i18n";
import { pictureOf } from "./objects";
import {
  frameOf, handlesOf, isFormName, isSpan, movedMark, newMark, OBJECT_SIZE, placeOf, rankOfMark, regular, spanOf,
  type Handle, type Point,
} from "./plot";
import type { Box, FigureElement, Mark, Preview, Style, StyleEditor } from "./style";
import { InlineText } from "./WorkPlane";

const PREFIX = "t4-";
const SVG = "http://www.w3.org/2000/svg";
const START = 4; // pixels before a press becomes a move
const LINE_TARGET = 9; // points: what can be clicked of a thin line
const TWICE = 400; // milliseconds
const INCHES = 1 / 72;

interface Props {
  name: string;
  preview: Preview;
  editor: StyleEditor;
  /** Width of the image on the screen, in pixels. */
  width: number;
  /** "select", or what a press places. */
  tool: string;
  onTool: (tool: string) => void;
  selected: string;
  onSelect: (id: string) => void;
  /** The code was typed in and has not been run: the image can only be looked at. */
  locked: boolean;
}

type Action =
  | { kind: "move"; id: string; from: Point; by: Point; moving: boolean }
  | { kind: "handle"; handle: Handle; rank: number; to: Point; even: boolean }
  | { kind: "draw"; form: string; stroke: Point[]; even: boolean }
  | { kind: "sheet"; from: Point; by: Point; ways: [number, number] };

interface Typing {
  /** Text that is changed, or "" for a new one. */
  id: string;
  at: Point;
  text: string;
  width: number;
}

const SHADOW_CSS = `
  :host { display: block; width: 100%; height: 100%; }
  svg { display: block; width: 100%; height: 100%; user-select: none; }
  *{stroke-linejoin: round; stroke-linecap: butt}
  [id^="${PREFIX}"] { cursor: pointer; }
  [data-movable] { cursor: move; }
  .hover, .chosen { filter: drop-shadow(0 0 1.1px #2f7be0) drop-shadow(0 0 1.1px #2f7be0); }
  .hit { fill: transparent !important; stroke: none !important; pointer-events: all; }
  .hit-line { fill: none !important; stroke: transparent !important; stroke-width: ${LINE_TARGET} !important; stroke-dasharray: none !important; pointer-events: stroke; }
`;

const idOf = (node: Element) => node.id.slice(PREFIX.length);
const groupsOf = (root: ParentNode, id: string) => [...root.querySelectorAll<SVGGElement>(`[id="${PREFIX}${id}"]`)];
const isPlace = (id: string) => id === "axes" || /^p\d+(\.[xy])?$/.test(id) || id === "map";

/** Elements shown together: the whole series, or the element alone. */
function related(id: string, elements: FigureElement[]) {
  const hit = elements.find((e) => e.id === id);
  const series = hit && hit.kind !== "text" ? hit.series[0] : undefined;
  return series ? elements.filter((e) => e.kind !== "text" && e.series.includes(series)).map((e) => e.id) : [id];
}

function addTarget(group: SVGGElement, [x, y, width, height]: Box) {
  const rect = document.createElementNS(SVG, "rect");
  rect.setAttribute("class", "hit");
  for (const [key, value] of Object.entries({ x: x - 1, y: y - 1, width: width + 2, height: height + 2 })) {
    rect.setAttribute(key, String(value));
  }
  group.prepend(rect);
}
function widen(group: SVGGElement) {
  for (const path of [...group.querySelectorAll("path")]) {
    if (path.closest("defs")) continue;
    const wide = path.cloneNode() as SVGPathElement;
    wide.setAttribute("class", "hit-line");
    path.after(wide);
  }
}
const boxOfGroup = (group: SVGGElement): Box => {
  const { x, y, width, height } = group.getBBox();
  return [x, y, width, height];
};

/** Image of a figure whose parts can be picked, moved and annotated. */
export function PlotCanvas({ name, preview, editor, width, tool, onTool, selected, onSelect, locked }: Props) {
  const root = useRef<HTMLDivElement>(null);
  const host = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<[number, number]>([1, 1]);
  const [action, setAction] = useState<Action | null>(null);
  const [draft, setDraft] = useState<Mark | null>(null);
  const [typing, setTyping] = useState<Typing | null>(null);
  const [hover, setHover] = useState<Point | null>(null);
  const hovered = useRef("");
  const pressed = useRef({ id: "", at: 0 });
  const { style, change, busy } = editor;
  const marks = style.marks ?? [];
  const rank = rankOfMark(selected);
  const mark = marks[rank];
  const svg = () => host.current?.shadowRoot?.querySelector("svg") ?? null;

  useLayoutEffect(() => {
    const box = host.current!;
    const shadow = box.shadowRoot ?? box.attachShadow({ mode: "open" });
    const drawn = new DOMParser().parseFromString(preview.svg, "image/svg+xml").documentElement as unknown as SVGSVGElement;
    if (drawn.tagName !== "svg") return;
    for (const node of drawn.querySelectorAll("script, style, foreignObject, metadata")) node.remove();
    setSize([drawn.viewBox.baseVal.width, drawn.viewBox.baseVal.height]);
    drawn.removeAttribute("width");
    drawn.removeAttribute("height");
    const css = document.createElement("style");
    css.textContent = SHADOW_CSS;
    shadow.replaceChildren(css, drawn);
    hovered.current = "";
    for (const element of preview.elements) {
      for (const group of groupsOf(drawn, element.id)) {
        if (element.kind === "text" || element.kind === "legend") {
          addTarget(group, boxOfGroup(group));
          group.dataset.movable = "";
        } else if (element.kind === "curve") widen(group);
      }
    }
    for (const panel of preview.panels) {
      for (const axis of ["x", "y"] as const) {
        const place = panel[axis].box;
        if (place) for (const group of groupsOf(drawn, `${panel.id}.${axis}`)) addTarget(group, place);
      }
    }
    for (const { id, box: place } of preview.marks) {
      for (const [index, group] of groupsOf(drawn, id).entries()) {
        group.dataset.movable = "";
        widen(group);
        const kind = style.marks?.[rankOfMark(id)]?.kind;
        if (index === 0 && (kind === "object" || kind === "text")) addTarget(group, kind === "object" ? place : boxOfGroup(group));
      }
    }
    setDraft(null);
    // the marks are those of this image
  }, [preview]); // eslint-disable-line react-hooks/exhaustive-deps

  // what was moved goes back to its place when it could not be drawn
  useEffect(() => {
    if (busy) return;
    setDraft(null);
    svg()?.querySelectorAll("[data-gone]").forEach((node) => {
      node.removeAttribute("transform");
      node.removeAttribute("data-gone");
    });
  }, [busy]);

  const light = useCallback(
    (id: string, kind: "hover" | "chosen") => {
      const drawn = svg();
      if (!drawn) return;
      drawn.querySelectorAll(`.${kind}`).forEach((node) => node.classList.remove(kind));
      if (!id || isPlace(id)) return;
      const others = related(id, preview.elements);
      const plain = others.filter((other) => preview.elements.find((e) => e.id === other)?.kind !== "band");
      // the halo of a see-through band changes its colour
      for (const other of plain.length > 0 ? plain : others) {
        for (const group of groupsOf(drawn, other)) group.classList.add(kind);
      }
    },
    [preview],
  );
  const chosen = preview.elements.find((e) => e.id === selected);
  const boxed = !chosen || chosen.kind === "text" || chosen.kind === "legend";
  useEffect(() => light(boxed ? "" : selected, "chosen"), [light, selected, boxed]);

  /** Position of the pointer, in points of the image. */
  const pointOf = (e: { clientX: number; clientY: number }): Point => {
    const box = root.current!.getBoundingClientRect();
    return [((e.clientX - box.left) / box.width) * size[0], ((e.clientY - box.top) / box.height) * size[1]];
  };
  const points = (pixels: number) => (pixels * size[0]) / root.current!.getBoundingClientRect().width;
  const under = (e: PointerEvent | globalThis.PointerEvent): SVGGElement | null => {
    const target = ("nativeEvent" in e ? e.nativeEvent : e).composedPath()[0];
    return target instanceof Element ? target.closest<SVGGElement>(`[id^="${PREFIX}"]`) : null;
  };
  /** What a press takes: the legend moves as a whole, whichever word is grabbed. */
  const taken = (id: string) => {
    if (/^legend\d+\./.test(id)) return id.split(".")[0]!;
    return rankOfMark(id) >= 0 || preview.elements.some((e) => e.id === id && e.kind === "text") || /^legend\d+$/.test(id) ? id : "";
  };

  const setMarks = (next: Mark[], merge?: string) => change({ ...style, marks: next }, merge);
  const replace = (at: number, next: Mark, merge?: string) =>
    setMarks(marks.map((m, i) => (i === at ? next : m)), merge);
  const place = (made: Mark) => {
    setDraft(made);
    setMarks([...marks, made]);
    onTool("select");
    onSelect(`mark${marks.length + 1}`);
  };

  /** Shift of an element, in points to the right and to the bottom. */
  const moved = (id: string, [dx, dy]: Point, merge?: string) => {
    const at = rankOfMark(id);
    if (at >= 0) return marks[at] && replace(at, movedMark(marks[at], [dx, dy], preview), merge);
    if (id.startsWith("legend") && !id.includes(".")) {
      const legend = preview.legends.find((l) => l.id === id);
      if (!legend) return;
      const [left, top, wide, high] = preview.area;
      const [x, y, w, h] = legend.box;
      const now = style.legends?.[id]?.position ?? [(x + w / 2 - left) / wide, 1 - (y + h / 2 - top) / high];
      const position: Point = [round(now[0] + dx / wide), round(now[1] - dy / high)];
      return change({ ...style, legends: { ...style.legends, [id]: { ...style.legends?.[id], position } } }, merge);
    }
    const before = style.texts?.[id]?.offset ?? [0, 0];
    const offset: Point = [round(before[0] + dx, 1), round(before[1] - dy, 1)];
    change({ ...style, texts: { ...style.texts, [id]: { ...style.texts?.[id], offset } } }, merge);
  };

  const remove = () => {
    if (rank >= 0) setMarks(marks.filter((_, i) => i !== rank));
    else change(hidden(style, selected, preview));
    onSelect("");
  };

  const write = (id: string) => {
    const at = rankOfMark(id);
    if (at >= 0) {
      const found = marks[at];
      const where = found && placeOf(found, preview);
      if (found?.kind === "text" && where) setTyping({ id, at: where, text: found.text ?? "", width: 0 });
      return;
    }
    const element = preview.elements.find((e) => e.id === id && e.kind === "text");
    const box = element?.box;
    if (!element || !box) return;
    setTyping({ id, at: [box[0] + box[2] / 2, box[1] + box[3] / 2], text: element.text ?? "", width: box[2] / size[0] });
  };
  const wrote = (text: string | null) => {
    const done = typing;
    setTyping(null);
    root.current?.focus({ preventScroll: true });
    if (!done || text === null || text === done.text) return;
    if (!done.id) return text.trim() && place(newMark("text", [done.at], preview, text));
    if (!text.trim()) return change(hidden(style, done.id, preview));
    const at = rankOfMark(done.id);
    if (at >= 0) return replace(at, { ...marks[at]!, text });
    change({ ...style, texts: { ...style.texts, [done.id]: { ...style.texts?.[done.id], text } } });
  };

  const press = (e: PointerEvent) => {
    if (e.button !== 0 || typing || (e.target as Element).closest("button, textarea")) return;
    root.current!.focus({ preventScroll: true });
    const at = pointOf(e);
    if (tool !== "select") {
      if (locked) return;
      e.preventDefault();
      root.current!.setPointerCapture(e.pointerId);
      return setAction({ kind: "draw", form: tool, stroke: [at], even: e.shiftKey });
    }
    const id = under(e) ? idOf(under(e)!) : "";
    const grabbed = taken(id);
    const twice = pressed.current.id === id && e.timeStamp - pressed.current.at < TWICE;
    pressed.current = { id, at: e.timeStamp };
    if (twice && !locked && (chosen?.kind === "text" || mark?.kind === "text" || id.includes(".text"))) {
      e.preventDefault(); // the focus goes to the text
      return write(id);
    }
    // a second press on the legend takes one of its words
    onSelect(grabbed && grabbed !== id && selected !== grabbed ? grabbed : id);
    if (!grabbed || locked) return;
    root.current!.setPointerCapture(e.pointerId);
    setAction({ kind: "move", id: grabbed, from: at, by: [0, 0], moving: false });
  };

  const drag = (e: PointerEvent) => {
    const at = pointOf(e);
    if (tool !== "select") setHover(at);
    if (!action) {
      if (tool !== "select") return;
      const group = under(e);
      const id = group ? idOf(group) : "";
      if (id !== hovered.current) light((hovered.current = id), "hover");
      return;
    }
    if (action.kind === "handle") return setAction({ ...action, to: at, even: e.shiftKey });
    if (action.kind === "sheet") return setAction({ ...action, by: [at[0] - action.from[0], at[1] - action.from[1]] });
    if (action.kind === "draw") {
      const stroke = action.form === "pen" ? [...action.stroke, at] : [action.stroke[0]!, at];
      return setAction({ ...action, stroke, even: e.shiftKey });
    }
    let by: Point = [at[0] - action.from[0], at[1] - action.from[1]];
    if (!action.moving && Math.hypot(...by) < points(START)) return;
    if (e.shiftKey) by = Math.abs(by[0]) > Math.abs(by[1]) ? [by[0], 0] : [0, by[1]];
    const span = marks[rankOfMark(action.id)];
    if (span && isSpan(span)) by = spanOf(span).axis === 0 ? [by[0], 0] : [0, by[1]];
    if (!action.moving) light("", "hover");
    for (const group of groupsOf(svg()!, action.id)) {
      group.setAttribute("transform", `translate(${by[0]} ${by[1]})`);
      group.setAttribute("data-gone", "");
    }
    setAction({ ...action, by, moving: true });
  };

  const release = () => {
    const done = action;
    setAction(null);
    if (!done) return;
    if (done.kind === "move") return done.moving ? moved(done.id, done.by) : undefined;
    if (done.kind === "handle") {
      const next = done.handle.change(done.to, done.even);
      setDraft(next);
      return replace(done.rank, next);
    }
    if (done.kind === "sheet") return resized(done.by, done.ways);
    setHover(null);
    if (done.form === "text") return setTyping({ id: "", at: done.stroke[0]!, text: "", width: 0 });
    place(newMark(done.form, strokeOf(done), preview));
  };
  const cancel = () => {
    setAction(null);
    svg()?.querySelectorAll("[data-gone]").forEach((node) => node.removeAttribute("transform"));
  };

  const sheetSize = ([dx, dy]: Point, [x, y]: [number, number]): Point => [
    clamp(preview.width + dx * x * INCHES, 0.8, 40),
    clamp(preview.height + dy * y * INCHES, 0.5, 40),
  ];
  const resized = (by: Point, ways: [number, number]) => {
    if (Math.hypot(...by) < points(START)) return;
    const [wide, high] = sheetSize(by, ways);
    change({ ...style, figure: { ...style.figure, ...(ways[0] && { width: wide }), ...(ways[1] && { height: high }) } });
  };

  const key = (e: KeyboardEvent) => {
    if (typing || (e.target as Element).closest("textarea")) return;
    const control = e.ctrlKey || e.metaKey;
    const step = e.shiftKey ? 5 : 1;
    const way = ({ ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] } as Record<string, Point>)[e.key];
    if (control && e.key.toLowerCase() === "z") (e.shiftKey ? editor.redo : editor.undo)();
    else if (control && e.key.toLowerCase() === "y") editor.redo();
    else if (e.key === "Escape") {
      if (!selected && tool === "select" && !action) return;
      cancel();
      onTool("select");
      onSelect("");
    } else if (locked || !selected) return;
    else if (control && e.key.toLowerCase() === "d" && mark) {
      setMarks([...marks, movedMark(mark, [8, 8], preview)]);
      onSelect(`mark${marks.length + 1}`);
    } else if (e.key === "Delete" || e.key === "Backspace") {
      if (isPlace(selected)) return;
      remove();
    } else if (e.key === "Enter") write(selected);
    else if (way && taken(selected)) moved(selected, way, `nudge ${selected}`);
    else return;
    e.preventDefault();
    e.stopPropagation();
  };

  // --- drawing ---------------------------------------------------------------

  const still = !action && !typing && !draft && !busy;
  const box = preview.marks.find((m) => m.id === selected)?.box;
  const handles = mark && tool === "select" && !locked ? handlesOf(mark, box, preview) : [];
  const held = action?.kind === "handle" ? action.handle.change(action.to, action.even) : null;
  const drawing = action?.kind === "draw" ? action : null;
  const shown = held ?? draft ?? (drawing && drawing.form !== "text" ? newMark(drawing.form, strokeOf(drawing), preview) : null);
  const frames = selectionBoxes(selected, preview);
  const leaving: Point = action?.kind === "move" && action.id === selected ? action.by : [0, 0];
  const sheet = action?.kind === "sheet" ? sheetSize(action.by, action.ways) : null;
  const fresh = tool !== "select" && !drawing && !typing && hover ? pictureOf(tool) : undefined;
  const percent = ([x, y]: Point) => ({ left: `${(100 * x) / size[0]}%`, top: `${(100 * y) / size[1]}%` });
  const grow = ([x, y]: [number, number], label: string, cursor: string) => (
    <button
      type="button"
      className="sheet-handle"
      data-way={cursor}
      tabIndex={-1}
      aria-label={label}
      title={label}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        root.current!.setPointerCapture(e.pointerId);
        setAction({ kind: "sheet", from: pointOf(e), by: [0, 0], ways: [x, y] });
      }}
    />
  );

  return (
    <div
      ref={root}
      className="sketch plot"
      data-tool={tool === "select" ? "select" : "draw"}
      style={{ width, aspectRatio: `${size[0]} / ${size[1]}` }}
      tabIndex={0}
      role="application"
      aria-label={t("Image of the figure, to change what it shows")}
      onKeyDown={key}
      onPointerDown={press}
      onPointerMove={drag}
      onPointerUp={release}
      onPointerCancel={cancel}
      onPointerLeave={() => {
        setHover(null);
        if (hovered.current) light((hovered.current = ""), "hover");
      }}
      onDragOver={(e) => {
        if (locked || !e.dataTransfer.types.includes(DRAGGED)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      }}
      onDrop={(e) => {
        const form = e.dataTransfer.getData(DRAGGED);
        if (!form || locked) return;
        e.preventDefault();
        const at = pointOf(e);
        if (form === "text") setTyping({ id: "", at, text: "", width: 0 });
        else place(newMark(form, form === "pen" ? [at, [at[0] + 20, at[1] - 6], [at[0] + 40, at[1]]] : [at], preview));
      }}
    >
      <div ref={host} className="plot-image" role="img" aria-label={t("Figure {name}", { name })} />
      <svg className="plot-over" viewBox={`0 0 ${size[0]} ${size[1]}`} preserveAspectRatio="none" aria-hidden="true">
        {!held && !draft &&
          frames.map(([x, y, w, h], index) => (
            <rect key={index} className="chosen-box" x={x - 1.5 + leaving[0]} y={y - 1.5 + leaving[1]} width={w + 3} height={h + 3} />
          ))}
        {shown && <Draft mark={shown} preview={preview} />}
        {fresh && hover && (
          <image className="fresh" href={fresh} x={hover[0] - OBJECT_SIZE} y={hover[1] - OBJECT_SIZE / 2} width={2 * OBJECT_SIZE} height={OBJECT_SIZE} />
        )}
      </svg>
      {sheet && (
        <div className="new-size" style={{ width: `${(100 * sheet[0]) / preview.width}%`, height: `calc(100% + ${(100 * (sheet[1] - preview.height)) / (INCHES * size[1])}%)` }}>
          <span>{t("{width} × {height} mm", { width: Math.round(sheet[0] * 25.4), height: Math.round(sheet[1] * 25.4) })}</span>
        </div>
      )}
      {still && handles.map((handle) => (
        <button
          key={handle.id}
          type="button"
          className="handle"
          data-cursor={handle.cursor}
          tabIndex={-1}
          aria-label={t(HANDLES[handle.cursor])}
          title={t(HANDLES[handle.cursor])}
          style={percent(handle.at)}
          onPointerDown={(e) => {
            if (e.button !== 0) return;
            e.preventDefault();
            root.current!.setPointerCapture(e.pointerId);
            setAction({ kind: "handle", handle, rank, to: handle.at, even: false });
          }}
        />
      ))}
      {!locked && !selected && tool === "select" && (!action || action.kind === "sheet") && (
        <>
          {grow([1, 0], t("Change the width"), "ew")}
          {grow([0, 1], t("Change the height"), "ns")}
          {grow([1, 1], t("Change the size"), "nwse")}
        </>
      )}
      {typing && (
        <InlineText key={typing.id} text={typing.text} placeholder={t("Its text")} style={percent(typing.at)} width={typing.width} onDone={wrote} />
      )}
    </div>
  );
}

const HANDLES = {
  move: "Move this end",
  size: "Change the size",
  bend: "Bend it",
  across: "Move this edge",
  along: "Move this edge",
} as const;
const round = (value: number, digits = 4) => Number(value.toFixed(digits));
const clamp = (value: number, low: number, high: number) => round(Math.min(high, Math.max(low, value)), 3);

function strokeOf({ form, stroke, even }: { form: string; stroke: Point[]; even: boolean }): Point[] {
  const from = stroke[0]!;
  const last = stroke[stroke.length - 1]!;
  if (!even || form === "pen" || !isFormName(form)) return stroke;
  return [from, regular(from, last, form.includes("arrow") || form === "line" || form === "bracket")];
}

/** Style without an element, which is hidden. A curve takes its whole series with it. */
export function hidden(style: Style, id: string, preview: Preview): Style {
  const rank = rankOfMark(id);
  if (rank >= 0) return { ...style, marks: (style.marks ?? []).filter((_, i) => i !== rank) };
  const element = preview.elements.find((e) => e.id === id);
  if (!element) return style;
  if (element.kind === "text") return { ...style, texts: { ...style.texts, [id]: { ...style.texts?.[id], visible: false } } };
  if (element.kind === "legend") return { ...style, legends: { ...style.legends, [id]: { ...style.legends?.[id], visible: false } } };
  const key = element.series[0];
  if (!key) return { ...style, elements: { ...style.elements, [id]: { ...style.elements?.[id], visible: false } } };
  return { ...style, series: { ...style.series, [key]: { ...style.series?.[key], visible: false } } };
}

/** Rectangles around what is selected, when it is not lit by itself. */
function selectionBoxes(id: string, preview: Preview): Box[] {
  if (!id) return [];
  const mark = preview.marks.find((m) => m.id === id);
  if (mark) return [mark.box];
  const legend = preview.legends.find((l) => l.id === id);
  if (legend) return [legend.box];
  const text = preview.elements.find((e) => e.id === id && e.kind === "text");
  if (text?.box) return [text.box];
  const [panel, axis] = id.split(".");
  const found = preview.panels.find((p) => p.id === panel);
  if (!found) return [];
  if (!axis) return [found.box];
  const place = axis === "x" || axis === "y" ? found[axis].box : undefined;
  return place ? [place] : [];
}

/** What is being drawn or changed, until the figure shows it. */
function Draft({ mark, preview }: { mark: Mark; preview: Preview }) {
  const frame = frameOf(mark, preview);
  if (!frame) return null;
  const look = { className: "draft", stroke: mark.color ?? "#1a1a1a", strokeWidth: mark.width ?? 1, strokeDasharray: { "--": "4 2", ":": "1 1.6", "-.": "6 2 1 2" }[mark.line as string] };
  const fill = mark.fill ?? "none";
  if (isSpan(mark)) {
    const { axis, values } = spanOf(mark);
    const [left, top, width, height] = mark.panel === 0 ? preview.area : (preview.panels.find((p) => p.id === `p${mark.panel ?? 1}`)?.box ?? preview.area);
    const origin = frame.toPlace([left, top]);
    const ends = values.map((value) => frame.toPoint(axis === 0 ? [value, origin[1]] : [origin[0], value])[axis]);
    const [a, b] = [Math.min(...ends), Math.max(...ends)];
    if (mark.kind === "rule") return <path {...look} fill="none" d={axis === 0 ? `M${a} ${top}v${height}` : `M${left} ${a}h${width}`} />;
    const place = axis === 0 ? { x: a, y: top, width: b - a, height } : { x: left, y: a, width, height: b - a };
    return <rect className="draft" {...place} fill={mark.fill ?? "#8fa3c4"} fillOpacity="0.3" />;
  }
  if (mark.kind === "object" && mark.at) {
    const [x, y] = frame.toPoint(mark.at);
    const high = mark.size ?? OBJECT_SIZE;
    return <image className="fresh" href={pictureOf(mark.name ?? "")} x={x - 1.5 * high} y={y - high / 2} width={3 * high} height={high} />;
  }
  if (mark.points) return <path {...look} fill={fill} d={`M${mark.points.map((p) => frame.toPoint(p).join(" ")).join("L")}`} />;
  if (mark.kind === "text" && mark.at) {
    const [x, y] = frame.toPoint(mark.at);
    const end = mark.to && frame.toPoint(mark.to);
    return (
      <>
        {end && <path {...look} fill="none" d={`M${x} ${y}L${end.join(" ")}`} />}
        <text className="draft-text" x={x} y={y} fontSize={mark.size ?? 7} fill={mark.color ?? "#1a1a1a"}>{mark.text}</text>
      </>
    );
  }
  if (!mark.start || !mark.end) return null;
  const [a, b] = [frame.toPoint(mark.start), frame.toPoint(mark.end)];
  if (mark.kind === "arrow" || mark.kind === "line" || mark.kind === "bracket") {
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const bend = mark.bend ?? 0;
    return <path {...look} fill="none" d={`M${a.join(" ")}Q${(a[0] + b[0]) / 2 - bend * dy} ${(a[1] + b[1]) / 2 + bend * dx} ${b.join(" ")}`} />;
  }
  const [x, y] = [Math.min(a[0], b[0]), Math.min(a[1], b[1])];
  const [width, height] = [Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])];
  const centre: Point = [x + width / 2, y + height / 2];
  const transform = mark.rotation ? `rotate(${-mark.rotation} ${centre.join(" ")})` : undefined;
  if (mark.kind === "box") return <rect {...look} {...{ x, y, width, height, transform }} rx={mark.round ?? 0} fill={fill} />;
  if (mark.kind === "ellipse") return <ellipse {...look} cx={centre[0]} cy={centre[1]} rx={width / 2} ry={height / 2} fill={fill} transform={transform} />;
  const outline = OUTLINES[mark.kind as keyof typeof OUTLINES] ?? [];
  const d = `M${outline.map(([px, py]) => `${centre[0] + (px * width) / 2} ${centre[1] - (py * height) / 2}`).join("L")}Z`;
  return <path {...look} d={d} fill={fill} transform={transform} />;
}

// corners in a square from -1 to 1, as in the kit
const OUTLINES = {
  triangle: [[-1, -1], [1, -1], [0, 1]],
  diamond: [[0, -1], [1, 0], [0, 1], [-1, 0]],
  hexagon: [[-0.5, -1], [0.5, -1], [1, 0], [0.5, 1], [-0.5, 1], [-1, 0]],
  star: Array.from({ length: 10 }, (_, k) => {
    const radius = k % 2 ? 0.42 : 1;
    return [radius * Math.sin((k * Math.PI) / 5), radius * Math.cos((k * Math.PI) / 5)];
  }),
} as Record<"triangle" | "diamond" | "hexagon" | "star", Point[]>;

import type { Box, Mark, MarkKind, Panel, Place, Preview, Scale } from "./style";

/** Positions on the image, in points from its top left corner. */
export type Point = [number, number];

/** How the places of an annotation are written. */
export interface Frame {
  panel: number;
  units: "data" | "panel";
  toPoint: (place: Place) => Point;
  toPlace: (point: Point) => Place;
}

const KNOWN = new Set(["linear", "log"]);
const FINE = 0.1; // points: what a place may lose when it is rounded

/** Share of an axis that a value is at, from 0 on the left or at the bottom. */
function shareOf(scale: Scale, value: number) {
  const [low, high] = [scale.min, scale.max];
  const share =
    scale.scale === "log" ? Math.log(value / low) / Math.log(high / low) : (value - low) / (high - low);
  return scale.reversed ? 1 - share : share;
}
/** Value at a share of an axis of this length, without digits that cannot be seen. */
function valueAt(scale: Scale, share: number, length: number) {
  const along = scale.reversed ? 1 - share : share;
  const { min, max } = scale;
  const fine = FINE / length;
  if (scale.scale === "log") {
    const value = min * (max / min) ** along;
    return rounded(value, value * Math.log(max / min) * fine);
  }
  return rounded(min + along * (max - min), (max - min) * fine);
}
function rounded(value: number, step: number) {
  const digits = Math.ceil(-Math.log10(step));
  if (digits >= 0) return Number(value.toFixed(Math.min(digits, 15)));
  return Math.round(value / 10 ** -digits) * 10 ** -digits;
}

const known = ({ measured, x, y }: Panel) => measured && KNOWN.has(x.scale) && KNOWN.has(y.scale);

function inBox(panel: number, units: Frame["units"], [left, top, width, height]: Box): Frame {
  return {
    panel,
    units,
    toPoint: ([x, y]) => [left + x * width, top + (1 - y) * height],
    toPlace: ([x, y]) => [rounded((x - left) / width, FINE / width), rounded(1 - (y - top) / height, FINE / height)],
  };
}
function inData(rank: number, { x, y, box: [left, top, width, height] }: Panel): Frame {
  return {
    panel: rank,
    units: "data",
    toPoint: ([vx, vy]) => [left + shareOf(x, vx) * width, top + (1 - shareOf(y, vy)) * height],
    toPlace: ([px, py]) => [
      valueAt(x, (px - left) / width, width),
      valueAt(y, 1 - (py - top) / height, height),
    ],
  };
}
const ranked = (preview: Preview, rank: number) => preview.panels.find((p) => p.id === `p${rank}`);
const rankOf = (panel: Panel) => Number(panel.id.slice(1));
const inside = ([x, y]: Point, [left, top, width, height]: Box) =>
  x >= left && x <= left + width && y >= top && y <= top + height;

/** Frame of a new annotation: the panel under it, the smallest one for an inset. */
export function frameAt(point: Point, preview: Preview): Frame {
  const under = preview.panels
    .filter((p) => inside(point, p.box))
    .sort((a, b) => a.box[2] * a.box[3] - b.box[2] * b.box[3])[0];
  if (!under) return inBox(0, "data", preview.area);
  return known(under) ? inData(rankOf(under), under) : inBox(rankOf(under), "panel", under.box);
}

/** Frame of an annotation, or null when its axes cannot be read here. */
export function frameOf(mark: Mark, preview: Preview): Frame | null {
  const rank = mark.panel ?? 1;
  if (rank === 0) return inBox(0, "data", preview.area);
  const panel = ranked(preview, rank);
  if (!panel) return null;
  if (mark.units === "panel" || !panel.measured) return inBox(rank, "panel", panel.box);
  return known(panel) ? inData(rank, panel) : null;
}

/** Where an annotation is, as it is written. */
const written = ({ panel, units }: Frame): Partial<Mark> => ({
  panel: panel === 1 ? undefined : panel,
  units: panel && units === "panel" ? "panel" : undefined,
});

export const isSpan = (mark: Mark) => mark.kind === "band" || mark.kind === "rule";
export const isLine = (kind: MarkKind) => kind === "arrow" || kind === "line" || kind === "bracket";
export const isForm = (kind: MarkKind) =>
  ["box", "ellipse", "triangle", "diamond", "hexagon", "star"].includes(kind);

/** Values of a band or a rule along its axis. */
export function spanOf(mark: Mark): { axis: 0 | 1; values: number[] } {
  const axis = mark.x !== undefined ? 0 : 1;
  const value = axis === 0 ? mark.x! : mark.y!;
  return { axis, values: Array.isArray(value) ? value : [value] };
}
function withSpan(mark: Mark, frame: Frame, change: (point: number, index: number) => number): Mark {
  const { axis, values } = spanOf(mark);
  const next = values.map((value, index) => {
    const other = frame.toPlace([0, 0]);
    const place: Place = axis === 0 ? [value, other[1]] : [other[0], value];
    const point = frame.toPoint(place);
    point[axis] = change(point[axis], index);
    return frame.toPlace(point)[axis];
  });
  const value = Array.isArray(axis === 0 ? mark.x : mark.y) ? (next as Place) : next[0]!;
  return axis === 0 ? { ...mark, x: value } : { ...mark, y: value };
}

/** An annotation moved on the image. What a text points at stays. */
export function movedMark(mark: Mark, [dx, dy]: Point, preview: Preview): Mark {
  const frame = frameOf(mark, preview);
  if (!frame) return mark;
  if (isSpan(mark)) {
    const { axis } = spanOf(mark);
    return withSpan(mark, frame, (point) => point + (axis === 0 ? dx : dy));
  }
  const shift = (place: Place): Place => {
    const [x, y] = frame.toPoint(place);
    return frame.toPlace([x + dx, y + dy]);
  };
  return {
    ...mark,
    ...(mark.at && { at: shift(mark.at) }),
    ...(mark.start && { start: shift(mark.start) }),
    ...(mark.end && { end: shift(mark.end) }),
    ...(mark.points && { points: mark.points.map(shift) }),
  };
}

/** Point of an annotation that can be taken with the mouse. */
export interface Handle {
  id: string;
  at: Point;
  cursor: "move" | "size" | "bend" | "across" | "along";
  change: (to: Point, regular: boolean) => Mark;
}

const middle = ([ax, ay]: Point, [bx, by]: Point): Point => [(ax + bx) / 2, (ay + by) / 2];
function turned([x, y]: Point, degrees: number): Point {
  const angle = (degrees * Math.PI) / 180;
  return [x * Math.cos(angle) + y * Math.sin(angle), -x * Math.sin(angle) + y * Math.cos(angle)];
}
/** The same direction, or the same sides, when Shift is held. */
export function regular([ax, ay]: Point, [bx, by]: Point, line: boolean): Point {
  const [dx, dy] = [bx - ax, by - ay];
  if (!line) {
    const side = Math.max(Math.abs(dx), Math.abs(dy));
    return [ax + Math.sign(dx || 1) * side, ay + Math.sign(dy || 1) * side];
  }
  const angle = Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) * (Math.PI / 4);
  const length = Math.hypot(dx, dy);
  return [ax + Math.cos(angle) * length, ay + Math.sin(angle) * length];
}

export function handlesOf(mark: Mark, box: Box | undefined, preview: Preview): Handle[] {
  const frame = frameOf(mark, preview);
  if (!frame) return [];
  const { toPoint, toPlace } = frame;
  if (mark.kind === "band") {
    const { axis, values } = spanOf(mark);
    return values.map((value, index) => {
      const point = toPoint(axis === 0 ? [value, toPlace([0, 0])[1]] : [toPlace([0, 0])[0], value]);
      const [left, top, width, height] = box ?? preview.area;
      return {
        id: `edge${index}`,
        at: axis === 0 ? [point[0], top + height / 2] : [left + width / 2, point[1]],
        cursor: axis === 0 ? "across" : "along",
        change: (to) => withSpan(mark, frame, (now, i) => (i === index ? to[axis] : now)),
      };
    });
  }
  if (isLine(mark.kind) && mark.start && mark.end) {
    const ends: Record<"start" | "end", Point> = { start: toPoint(mark.start), end: toPoint(mark.end) };
    const found: Handle[] = (["start", "end"] as const).map((key) => ({
      id: key,
      at: ends[key],
      cursor: "move",
      change: (to, even) => ({
        ...mark,
        [key]: toPlace(even ? regular(ends[key === "start" ? "end" : "start"], to, true) : to),
      }),
    }));
    if (mark.kind === "bracket") return found;
    const centre = middle(ends.start, ends.end);
    const [dx, dy] = [ends.end[0] - ends.start[0], ends.end[1] - ends.start[1]];
    const bend = (mark.bend ?? 0) / 2;
    found.push({
      id: "bend",
      at: [centre[0] - bend * dy, centre[1] + bend * dx],
      cursor: "bend",
      change: ([x, y]) => {
        const wanted = (2 * (-(x - centre[0]) * dy + (y - centre[1]) * dx)) / (dx * dx + dy * dy || 1);
        const next = Math.max(-2, Math.min(2, Number(wanted.toFixed(2))));
        return { ...mark, bend: Math.abs(next) < 0.04 ? undefined : next };
      },
    });
    return found;
  }
  if (isForm(mark.kind) && mark.start && mark.end) {
    const [a, b] = [toPoint(mark.start), toPoint(mark.end)];
    const centre = middle(a, b);
    const turn = mark.rotation ?? 0;
    const out = ([x, y]: Point): Point => {
      const [tx, ty] = turned([x - centre[0], y - centre[1]], turn);
      return [centre[0] + tx, centre[1] + ty];
    };
    const corners: Point[] = [[a[0], a[1]], [b[0], a[1]], [b[0], b[1]], [a[0], b[1]]];
    return corners.map((corner, index) => ({
      id: `corner${index}`,
      at: out(corner),
      cursor: "size",
      change: (to, even) => {
        const fixed = out(corners[(index + 2) % 4]!);
        const end = even ? regular(fixed, to, false) : to;
        const c = middle(fixed, end);
        const [hx, hy] = turned([(end[0] - fixed[0]) / 2, (end[1] - fixed[1]) / 2], -turn);
        return { ...mark, start: toPlace([c[0] - hx, c[1] - hy]), end: toPlace([c[0] + hx, c[1] + hy]) };
      },
    }));
  }
  const found: Handle[] = [];
  if (mark.to) found.push({ id: "to", at: toPoint(mark.to), cursor: "move", change: (to) => ({ ...mark, to: toPlace(to) }) });
  if ((mark.kind === "object" || mark.kind === "text") && box && mark.at && !mark.to) {
    const centre = toPoint(mark.at);
    const reach = Math.hypot(box[0] + box[2] - centre[0], box[1] + box[3] - centre[1]);
    const size = mark.size ?? (mark.kind === "object" ? OBJECT_SIZE : 7);
    found.push({
      id: "size",
      at: [box[0] + box[2], box[1] + box[3]],
      cursor: "size",
      change: (to) => {
        const ratio = Math.hypot(to[0] - centre[0], to[1] - centre[1]) / (reach || 1);
        return { ...mark, size: Math.max(4, Math.min(400, Number((size * ratio).toFixed(1)))) };
      },
    });
  }
  return found;
}

export const OBJECT_SIZE = 26; // points
const LENGTH = 42; // points, of what is placed by a click

/** Annotations that a click or a stroke places. The others are the names of drawn objects. */
export const FORMS = [
  "text", "arrow", "two-way arrow", "line", "bracket", "box", "ellipse", "triangle", "diamond", "hexagon",
  "star", "band", "rule x", "rule y", "pen",
] as const;
export type FormName = (typeof FORMS)[number];
export const isFormName = (name: string): name is FormName => (FORMS as readonly string[]).includes(name);

/** Annotation made by a stroke, or by a click when it has no length. */
export function newMark(form: string, stroke: Point[], preview: Preview, text = ""): Mark {
  const from = stroke[0]!;
  const last = stroke[stroke.length - 1]!;
  const clicked = Math.hypot(last[0] - from[0], last[1] - from[1]) < 3;
  const frame = frameAt(from, preview);
  const place = written(frame);
  if (!isFormName(form)) return { kind: "object", ...place, at: frame.toPlace(from), name: form, size: OBJECT_SIZE };
  if (form === "text") return { kind: "text", ...place, at: frame.toPlace(from), text };
  if (form === "pen") return { kind: "pen", ...place, points: thinned(stroke, 0.5).map(frame.toPlace) };
  if (form === "rule x") return { kind: "rule", ...place, x: frame.toPlace(from)[0], line: "--" };
  if (form === "rule y") return { kind: "rule", ...place, y: frame.toPlace(from)[1], line: "--" };
  const line = isLine(form as MarkKind) || form === "two-way arrow";
  const half = LENGTH / 2;
  const [a, b]: [Point, Point] = clicked
    ? line
      ? [[from[0] - half, from[1]], [from[0] + half, from[1]]]
      : [[from[0] - half, from[1] - 0.6 * half], [from[0] + half, from[1] + 0.6 * half]]
    : [from, last];
  if (form === "band") {
    const axis = Math.abs(b[0] - a[0]) >= Math.abs(b[1] - a[1]) ? 0 : 1;
    const pair = [frame.toPlace(a)[axis], frame.toPlace(b)[axis]].sort((p, q) => p - q) as Place;
    return { kind: "band", ...place, [axis === 0 ? "x" : "y"]: pair, order: "back" };
  }
  const kind = form === "two-way arrow" ? "arrow" : (form as MarkKind);
  const head = form === "two-way arrow" ? { head: "both" as const } : {};
  return { kind, ...place, start: frame.toPlace(a), end: frame.toPlace(b), ...head };
}

/** Line drawn by hand with fewer points (Douglas and Peucker). */
function thinned(points: Point[], tolerance: number): Point[] {
  let near = tolerance;
  let kept = simplified(points, near);
  while (kept.length > 200) kept = simplified(points, (near *= 1.6));
  return kept.length > 1 ? kept : [points[0]!, [points[0]![0] + 1, points[0]![1]]];
}
function simplified(points: Point[], tolerance: number): Point[] {
  if (points.length < 3) return points;
  const [a, b] = [points[0]!, points[points.length - 1]!];
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const length = Math.hypot(dx, dy);
  let [far, at] = [0, 0];
  for (let i = 1; i < points.length - 1; i++) {
    const [x, y] = [points[i]![0] - a[0], points[i]![1] - a[1]];
    const away = length ? Math.abs(x * dy - y * dx) / length : Math.hypot(x, y);
    if (away > far) [far, at] = [away, i];
  }
  if (far <= tolerance) return [a, b];
  return [...simplified(points.slice(0, at + 1), tolerance).slice(0, -1), ...simplified(points.slice(at), tolerance)];
}

/** Rank of an annotation from 0, or -1. */
export const rankOfMark = (id: string) => (/^mark\d+$/.test(id) ? Number(id.slice(4)) - 1 : -1);

/** Where a text that does not exist yet goes, and the one of an annotation. */
export function placeOf(mark: Mark, preview: Preview): Point | null {
  const frame = frameOf(mark, preview);
  return frame && mark.at ? frame.toPoint(mark.at) : null;
}

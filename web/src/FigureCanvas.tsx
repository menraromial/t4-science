import { useEffect, useRef } from "react";
import type { FigureElement, Preview } from "./style";
import { t } from "./i18n";

const PREFIX = "t4-";
const SVG = "http://www.w3.org/2000/svg";
const DRAG_START = 4; // pixels before a click becomes a move
const LINE_TARGET = 8; // clickable width of a curve, in points

interface Props {
  name: string;
  preview: Preview;
  selected: string;
  onSelect: (id: string) => void;
  onMoveText: (id: string, dx: number, dy: number) => void;
  onMoveLegend: (id: string, x: number, y: number) => void;
}

const SHADOW_CSS = `
  :host { display: block; }
  svg { display: block; width: 100%; height: auto; touch-action: none; user-select: none; }
  *{stroke-linejoin: round; stroke-linecap: butt}
  [id^="${PREFIX}"] { cursor: pointer; }
  [data-movable] { cursor: move; }
  .hover { filter: drop-shadow(0 0 1.2px #2f7be0) drop-shadow(0 0 1.2px #2f7be0); }
  .frame { fill: none; stroke: #2f7be0; stroke-width: 0.7; stroke-dasharray: 2.5 1.5; pointer-events: none; }
  .hit { fill: transparent; stroke: none; pointer-events: all; }
  .hit-line { fill: none !important; stroke: transparent !important; stroke-width: ${LINE_TARGET} !important; stroke-dasharray: none !important; pointer-events: stroke; }
`;

const idOf = (node: Element) => node.id.slice(PREFIX.length);
const find = (root: ParentNode, id: string) =>
  [...root.querySelectorAll<SVGGElement>(`[id="${PREFIX}${id}"]`)];

/** Elements highlighted together: the whole series, or the element alone. */
function related(id: string, elements: FigureElement[]) {
  const hit = elements.find((e) => e.id === id);
  const serie = hit && hit.kind !== "text" ? hit.series[0] : undefined;
  return serie
    ? elements.filter((e) => e.kind !== "text" && e.series.includes(serie)).map((e) => e.id)
    : [id];
}

function addTarget(group: SVGGElement) {
  const box = group.getBBox();
  if (!box.width || !box.height) return;
  const rect = document.createElementNS(SVG, "rect");
  rect.setAttribute("class", "hit");
  rect.setAttribute("x", String(box.x - 1));
  rect.setAttribute("y", String(box.y - 1));
  rect.setAttribute("width", String(box.width + 2));
  rect.setAttribute("height", String(box.height + 2));
  group.prepend(rect);
}

/** Draw the figure and make its elements clickable. Texts and legend can be moved. */
export function FigureCanvas(props: Props) {
  const { name, preview, selected } = props;
  const host = useRef<HTMLDivElement>(null);
  const current = useRef(props);
  current.current = props;

  useEffect(() => {
    const box = host.current!;
    const root = box.shadowRoot ?? box.attachShadow({ mode: "open" });
    const parsed = new DOMParser().parseFromString(preview.svg, "image/svg+xml");
    const svg = parsed.documentElement as unknown as SVGSVGElement;
    if (svg.tagName !== "svg") return;
    for (const node of svg.querySelectorAll("script, style, foreignObject, metadata")) node.remove();
    // a tall figure is reduced to fit the screen, and its sheet with it
    const { width, height } = svg.viewBox.baseVal;
    box.style.width = `min(100%, calc(66vh * ${(width / height).toFixed(4)} + 28px))`;
    svg.removeAttribute("width");
    svg.removeAttribute("height");
    const css = document.createElement("style");
    css.textContent = SHADOW_CSS;
    root.replaceChildren(css, svg);

    for (const element of preview.elements) {
      for (const group of find(svg, element.id)) {
        if (element.kind === "text" || element.kind === "legend") {
          addTarget(group);
          group.dataset.movable = "";
        } else if (element.kind === "curve") {
          for (const path of group.querySelectorAll(":scope > path")) {
            const wide = path.cloneNode() as SVGPathElement;
            wide.setAttribute("class", "hit-line");
            group.append(wide);
          }
        }
      }
    }
    return attachPointer(svg, current);
  }, [preview]);

  useEffect(() => {
    const svg = host.current?.shadowRoot?.querySelector("svg");
    if (!svg) return;
    svg.querySelectorAll(".frame").forEach((n) => n.remove());
    const element = preview.elements.find((e) => e.id === selected);
    if (element?.kind !== "text" && element?.kind !== "legend") return;
    for (const group of find(svg, selected)) {
      const box = group.getBBox();
      const frame = document.createElementNS(SVG, "rect");
      frame.setAttribute("class", "frame");
      frame.setAttribute("x", String(box.x - 1));
      frame.setAttribute("y", String(box.y - 1));
      frame.setAttribute("width", String(box.width + 2));
      frame.setAttribute("height", String(box.height + 2));
      group.append(frame);
    }
  }, [preview, selected]);

  return <div ref={host} className="paper live" role="img" aria-label={t("Figure {name}", { name })} />;
}

function attachPointer(svg: SVGSVGElement, props: { current: Props }) {
  let hovered = "";
  let drag: { group: SVGGElement; x: number; y: number; moved: boolean } | null = null;

  const closest = (target: EventTarget | null) =>
    (target as Element | null)?.closest?.<SVGGElement>(`[id^="${PREFIX}"]`) ?? null;
  const toPoints = (pixels: number) =>
    pixels / Math.min(
      svg.getBoundingClientRect().width / svg.viewBox.baseVal.width,
      svg.getBoundingClientRect().height / svg.viewBox.baseVal.height,
    );
  const hover = (id: string) => {
    if (id === hovered) return;
    hovered = id;
    svg.querySelectorAll(".hover").forEach((n) => n.classList.remove("hover"));
    if (!id || id === "axes") return;
    for (const other of related(id, props.current.preview.elements)) {
      for (const group of find(svg, other)) group.classList.add("hover");
    }
  };

  const down = (e: PointerEvent) => {
    const hit = closest(e.target);
    if (!hit || e.button !== 0) return;
    // inside a legend, the legend itself moves, whichever word is grabbed
    const legend = hit.closest<SVGGElement>(`[id^="${PREFIX}legend"]:not([id*="."])`);
    const group = legend ?? (hit.hasAttribute("data-movable") ? hit : null);
    if (group) drag = { group, x: e.clientX, y: e.clientY, moved: false };
  };
  const move = (e: PointerEvent) => {
    if (!drag) {
      const hit = closest(e.target);
      hover(hit ? idOf(hit) : "");
      return;
    }
    const dx = e.clientX - drag.x;
    const dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < DRAG_START) return;
    if (!drag.moved) {
      drag.moved = true;
      hover("");
      svg.setPointerCapture(e.pointerId);
    }
    drag.group.setAttribute("transform", `translate(${toPoints(dx)} ${toPoints(dy)})`);
  };
  const up = (e: PointerEvent) => {
    const done = drag;
    drag = null;
    if (!done?.moved) return;
    // the click that follows a move must not change the selection
    const swallow = (c: Event) => c.stopImmediatePropagation();
    svg.addEventListener("click", swallow, { capture: true });
    window.setTimeout(() => svg.removeEventListener("click", swallow, { capture: true }));
    const dx = toPoints(e.clientX - done.x);
    const dy = toPoints(e.clientY - done.y);
    const { preview, onMoveLegend, onMoveText } = props.current;
    if (idOf(done.group).includes(".")) return onMoveText(idOf(done.group), dx, -dy);
    const id = idOf(done.group);
    const box = preview.legends.find((l) => l.id === id)?.box;
    const [zx, zy, zw, zh] = preview.area;
    if (box) {
      onMoveLegend(
        id,
        (box[0] + box[2] / 2 + dx - zx) / zw,
        1 - (box[1] + box[3] / 2 + dy - zy) / zh,
      );
    }
  };
  const cancel = () => {
    drag?.group.removeAttribute("transform");
    drag = null;
  };
  const click = (e: MouseEvent) => {
    const hit = closest(e.target);
    props.current.onSelect(hit ? idOf(hit) : "");
  };
  const leave = () => hover("");

  svg.addEventListener("pointerdown", down);
  svg.addEventListener("pointermove", move);
  svg.addEventListener("pointerup", up);
  svg.addEventListener("pointercancel", cancel);
  svg.addEventListener("pointerleave", leave);
  svg.addEventListener("click", click);
  return () => {
    drag = null;
  };
}

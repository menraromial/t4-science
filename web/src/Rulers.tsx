import { useCallback, useEffect, useRef, type RefObject } from "react";
import { formatTenth, t } from "./i18n";
import { useDark } from "./theme";

export const PIXELS = 96 / 25.4; // of the screen in a millimetre
const THICK = 20; // as in bench.css
const STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500];
const LABEL_ROOM = 46; // pixels between two numbers, at least
const TICK_ROOM = 5;

/** Millimetres between two numbers of the rulers. */
export const stepOf = (zoom: number) => STEPS.find((s) => s * PIXELS * zoom >= LABEL_ROOM) ?? STEPS.at(-1)!;

interface Props {
  plane: RefObject<HTMLDivElement | null>;
  zoom: number;
  /** Size of the image, in millimetres. */
  width: number;
  height: number;
  /** Where the position of the pointer is written. */
  place: RefObject<HTMLElement | null>;
}

/** Rulers in millimetres of the paper. Their zero is the top left corner of the image. */
export function Rulers({ plane, zoom, width, height, place }: Props) {
  const across = useRef<HTMLCanvasElement>(null);
  const along = useRef<HTMLCanvasElement>(null);
  const markX = useRef<HTMLElement>(null);
  const markY = useRef<HTMLElement>(null);
  const dark = useDark();

  /** Where the image begins on the plane, as last drawn. */
  const origin = useRef<[number, number] | null>(null);

  const draw = useCallback(() => {
    const image = plane.current?.querySelector(".sketch")?.getBoundingClientRect();
    const frame = plane.current?.getBoundingClientRect();
    if (!image || !frame || !across.current || !along.current) return;
    origin.current = [image.left - frame.left, image.top - frame.top];
    drawRuler(across.current, frame.width, image.left - frame.left, zoom, width, false);
    drawRuler(along.current, frame.height, image.top - frame.top, zoom, height, true);
  }, [plane, zoom, width, height]);

  useEffect(draw, [draw, dark]);

  // nothing here goes through React: the pointer and the scroll move too often
  useEffect(() => {
    const box = plane.current!;
    let asked = 0;
    let moved = false; // the image, under the rulers
    let edges: DOMRect | null = null;
    let pointer: PointerEvent | null = null;
    const update = () => {
      asked = 0;
      if (moved) draw();
      moved = false;
      const inside = pointer !== null && origin.current !== null;
      for (const mark of [markX.current!, markY.current!]) if (mark.hidden === inside) mark.hidden = !inside;
      if (!inside) {
        if (place.current) place.current.textContent = "";
        return;
      }
      edges ??= box.getBoundingClientRect();
      const [x, y] = [pointer!.clientX - edges.left, pointer!.clientY - edges.top];
      markX.current!.style.transform = `translateX(${x + THICK}px)`;
      markY.current!.style.transform = `translateY(${y + THICK}px)`;
      const mm = (pixels: number) => formatTenth(pixels / (PIXELS * zoom));
      if (place.current) place.current.textContent = `${mm(x - origin.current![0])} × ${mm(y - origin.current![1])} mm`;
    };
    const ask = () => (asked ||= requestAnimationFrame(update));
    const shift = () => {
      moved = true;
      edges = null;
      ask();
    };
    const move = (e: PointerEvent) => {
      pointer = e.pointerType === "touch" ? null : e;
      ask();
    };
    const leave = () => {
      pointer = null;
      edges = null; // the window can change before the pointer comes back
      ask();
    };
    const watch = new ResizeObserver(shift);
    watch.observe(box);
    watch.observe(box.firstElementChild!);
    box.addEventListener("scroll", shift, { passive: true });
    box.addEventListener("pointermove", move, { passive: true });
    box.addEventListener("pointerleave", leave, { passive: true });
    return () => {
      cancelAnimationFrame(asked);
      watch.disconnect();
      box.removeEventListener("scroll", shift);
      box.removeEventListener("pointermove", move);
      box.removeEventListener("pointerleave", leave);
    };
  }, [plane, place, draw, zoom]);

  return (
    <div className="rulers" aria-hidden="true" title={t("Millimetres on the paper")}>
      <canvas ref={across} className="ruler-x" />
      <canvas ref={along} className="ruler-y" />
      <span className="ruler-corner">mm</span>
      <i ref={markX} className="mark-x" hidden />
      <i ref={markY} className="mark-y" hidden />
    </div>
  );
}

/** One ruler. `start` is where the image begins on it, in pixels of the screen. */
function drawRuler(canvas: HTMLCanvasElement, length: number, start: number, zoom: number, size: number, upright: boolean) {
  const ratio = window.devicePixelRatio;
  const [wide, high] = upright ? [THICK, length] : [length, THICK];
  const pixels = [Math.round(wide * ratio), Math.round(high * ratio)] as const;
  if (canvas.width !== pixels[0] || canvas.height !== pixels[1]) [canvas.width, canvas.height] = pixels;
  const pen = canvas.getContext("2d")!;
  pen.setTransform(ratio, 0, 0, ratio, 0, 0);
  pen.clearRect(0, 0, wide, high);
  const look = getComputedStyle(canvas);
  const scale = PIXELS * zoom;
  const step = stepOf(zoom);
  const fine = [10, 5, 2].map((n) => step / n).find((s) => s * scale >= TICK_ROOM) ?? step;

  // the part that the image takes
  pen.fillStyle = look.caretColor; // a colour of the style sheet, resolved for the theme
  if (upright) pen.fillRect(0, start, THICK, size * scale);
  else pen.fillRect(start, 0, size * scale, THICK);

  pen.fillStyle = look.color;
  pen.font = `9.5px ${look.fontFamily}`;
  const first = Math.ceil(-start / scale / fine);
  const last = Math.floor((length - start) / scale / fine);
  const each = Math.round(step / fine);
  for (let n = first; n <= last; n += 1) {
    const at = Math.round((start + n * fine * scale) * ratio) / ratio;
    const named = n % each === 0;
    const tick = named ? THICK : 2 * n % each === 0 ? 7 : 4;
    pen.globalAlpha = named ? 0.5 : 0.38;
    if (upright) pen.fillRect(THICK - tick, at, tick, 1 / ratio);
    else pen.fillRect(at, THICK - tick, 1 / ratio, tick);
    if (!named) continue;
    pen.globalAlpha = 1;
    if (upright) {
      pen.save();
      pen.translate(9, at - 3);
      pen.rotate(-Math.PI / 2);
      pen.fillText(String(n * fine), 0, 0);
      pen.restore();
    } else pen.fillText(String(n * fine), at + 3, 9);
  }
  pen.globalAlpha = 1;
}

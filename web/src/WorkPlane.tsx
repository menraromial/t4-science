import { Maximize, Minimize, Minus, Plus, Redo2, Undo2 } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { t } from "./i18n";
import { PIXELS, Rulers, stepOf } from "./Rulers";
import { IconButton, Spinner, Tip } from "./ui";

const AROUND = 48; // pixels between the drawing and the edges of the work plane
const LARGEST_FIT = 2.4;
const ZOOMS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4, 6, 8];

interface Props {
  label: string;
  /** Size of the image on paper, in millimetres. */
  width: number;
  height: number;
  busy: boolean;
  drawing: boolean;
  error: string;
  history: { canUndo: boolean; canRedo: boolean; undo: () => void; redo: () => void };
  /** On the left and on the right of the tool bar. */
  tools: ReactNode;
  more?: ReactNode;
  /** What can be added, on the left of the plane. */
  palette?: ReactNode;
  /** Settings, on the right of the plane. */
  side?: ReactNode;
  /** Over the plane: the settings of the selection. */
  over?: ReactNode;
  /** What the pointer does now, in the line below the plane. */
  hint: string;
  /** A press next to the sheet, or Escape when something is selected. */
  onOutside: () => void;
  selecting: boolean;
  plane: RefObject<HTMLDivElement | null>;
  /** The image, whose element has the class "sketch". */
  children: (zoom: number) => ReactNode;
}

/** Work plane of a figure: its tools, its image on a sheet, and what is around them. */
export function WorkPlane({ label, width, height, busy, drawing, error, history, tools, more, palette, side, over, hint, onOutside, selecting, plane, children }: Props) {
  const [whole, setWhole] = useState(false);
  const { zoom, fitted, change, fit } = useZoom(plane, width, height);
  const place = useRef<HTMLOutputElement>(null);

  useEffect(() => {
    if (!whole) return;
    const leave = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if (selecting) onOutside();
      else setWhole(false);
    };
    window.addEventListener("keydown", leave);
    return () => window.removeEventListener("keydown", leave);
  }, [whole, selecting, onOutside]);

  return (
    <section className="figure-editor" data-whole={whole || undefined} aria-label={label} aria-busy={busy}>
      <div className="editor-tools">
        {tools}
        <span className="space" />
        <div className="tool-group">
          <IconButton icon={Undo2} label={t("Undo (Ctrl+Z)")} disabled={!history.canUndo} onClick={history.undo} />
          <IconButton icon={Redo2} label={t("Redo (Ctrl+Shift+Z)")} disabled={!history.canRedo} onClick={history.redo} />
        </div>
        <div className="tool-group">
          <IconButton icon={Minus} label={t("Smaller on the screen")} disabled={zoom <= ZOOMS[0]!} onClick={() => change(-1)} />
          <Tip text={t("Fit to the work plane")}>
            <button type="button" className="zoom-value" aria-pressed={fitted} onClick={fit}>
              {Math.round(zoom * 100)} %
            </button>
          </Tip>
          <IconButton icon={Plus} label={t("Larger on the screen")} disabled={zoom >= ZOOMS.at(-1)!} onClick={() => change(1)} />
        </div>
        {more}
        <IconButton
          icon={whole ? Minimize : Maximize}
          label={whole ? t("Leave the whole window (Escape)") : t("Edit in the whole window")}
          onClick={() => setWhole(!whole)}
        />
      </div>
      <div className="editor-body">
        {palette && <div className="editor-palette">{palette}</div>}
        <div className="plane-frame">
          <div
            ref={plane}
            className="plane"
            onPointerDown={(e) => {
              // the sheet answers for itself
              if (!(e.target as Element).closest(".sketch")) onOutside();
            }}
          >
            <div className="stage" style={{ "--cell": `${stepOf(zoom) * PIXELS * zoom}px` } as CSSProperties}>
              <div className="sheet">{children(zoom)}</div>
            </div>
          </div>
          <Rulers plane={plane} zoom={zoom} width={width} height={height} place={place} />
          {(drawing || busy) && (
            <span className="drawing" role="status">
              <Spinner size={13} />
              {t("Drawing…")}
            </span>
          )}
          {over}
          {error && <p className="editor-error" role="alert">{error}</p>}
        </div>
        {side && <div className="editor-side">{side}</div>}
      </div>
      <footer className="editor-status">
        <span className="label" aria-live="polite" title={hint}>{hint}</span>
        <output ref={place} aria-hidden="true" />
      </footer>
    </section>
  );
}

interface ToolProps {
  label: string;
  on: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}

/** Choice shown by a symbol. Its name is in the tooltip and read aloud. */
export const ToolButton = ({ label, on, disabled, onClick, children }: ToolProps) => (
  <Tip text={label}>
    <button type="button" className="symbol-button" aria-label={label} aria-pressed={on} disabled={disabled} onClick={onClick}>
      {children}
    </button>
  </Tip>
);

export function TextArea({ text, label, onDone }: { text: string; label: string; onDone: (text: string) => void }) {
  const [value, setValue] = useState(text);
  useEffect(() => setValue(text), [text]);
  const finish = () => value !== text && onDone(value);
  return (
    <textarea
      rows={2}
      value={value}
      aria-label={label}
      placeholder={label}
      onChange={(e) => setValue(e.target.value)}
      onBlur={finish}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          setValue(text);
        }
        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
          e.preventDefault();
          finish();
        }
      }}
    />
  );
}

interface InlineProps {
  text: string;
  placeholder?: string;
  style: { left: string; top: string };
  /** Share of the width of the image that it takes. */
  width?: number;
  /** Null when the user gives up. */
  onDone: (text: string | null) => void;
}

/** Text typed in its place. Enter keeps it, Shift+Enter starts a line, Escape gives up. */
export function InlineText({ text: before, placeholder, style, width = 0, onDone }: InlineProps) {
  const [text, setText] = useState(before);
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
      placeholder={placeholder}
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

/** Size of the image on the screen. 1 is its size on paper; it fits the plane until the user chooses. */
function useZoom(plane: RefObject<HTMLDivElement | null>, width: number, height: number) {
  const [asked, setAsked] = useState<number | null>(null);
  const [room, setRoom] = useState<[number, number]>([0, 0]);
  const centre = useRef<{ x: number; y: number; share: [number, number] } | null>(null);
  useLayoutEffect(() => {
    const box = plane.current!;
    const measure = () => setRoom([box.offsetWidth, box.offsetHeight]);
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(box);
    return () => watch.disconnect();
  }, [plane]);
  const free = room.map((v) => Math.max(120, v - 2 * AROUND)) as [number, number];
  const best = Math.min(free[0] / (width * PIXELS), free[1] / (height * PIXELS), LARGEST_FIT);
  const zoom = asked ?? best;

  /** Zoom around a point of the screen, or around the middle of the plane. */
  const go = useCallback(
    (next: number, at?: { clientX: number; clientY: number }) => {
      const image = plane.current!.querySelector(".sketch")!.getBoundingClientRect();
      const frame = plane.current!.getBoundingClientRect();
      const x = at?.clientX ?? frame.left + frame.width / 2;
      const y = at?.clientY ?? frame.top + frame.height / 2;
      centre.current = { x, y, share: [(x - image.left) / image.width, (y - image.top) / image.height] };
      setAsked(Math.min(ZOOMS.at(-1)!, Math.max(ZOOMS[0]!, next)));
    },
    [plane],
  );
  useLayoutEffect(() => {
    const kept = centre.current;
    if (!kept) return;
    centre.current = null;
    const image = plane.current!.querySelector(".sketch")!.getBoundingClientRect();
    plane.current!.scrollLeft += image.left + kept.share[0] * image.width - kept.x;
    plane.current!.scrollTop += image.top + kept.share[1] * image.height - kept.y;
  }, [zoom, plane]);

  const latest = useRef(zoom);
  latest.current = zoom;
  useEffect(() => {
    const box = plane.current!;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault(); // the page would grow with it
      go(latest.current * Math.exp(-e.deltaY * 0.0022), e);
    };
    box.addEventListener("wheel", wheel, { passive: false });
    return () => box.removeEventListener("wheel", wheel);
  }, [go, plane]);

  return {
    zoom,
    fitted: asked === null,
    fit: () => setAsked(null),
    change: (way: 1 | -1) => {
      const next = way > 0 ? ZOOMS.find((z) => z > zoom + 0.01) : ZOOMS.findLast((z) => z < zoom - 0.01);
      if (next) go(next);
    },
  };
}

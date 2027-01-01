import { ChevronDown, Code, CornerDownRight, Maximize, Minimize, Minus, MousePointer2, Plus, Redo2, Shapes, Spline, Trash2, Undo2, X } from "lucide-react";
import { Popover } from "radix-ui";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { CONNECTORS, deletion, LINES, LOOKS, shownText, solid, typedText, type DiagramEdit, type DiagramElement, type SketchEditor } from "./diagram";
import { DiagramPalette, LookPicture, SHAPE_NAMES } from "./DiagramPalette";
import { count, t, type TextKey } from "./i18n";
import { isObject } from "./objects";
import { SketchCanvas, type Tool } from "./SketchCanvas";
import { ArrowSymbol, RouteSymbol, ShapeSymbol } from "./symbols";
import { IconButton, Spinner, Tip } from "./ui";

const ARROWS: Record<(typeof LINES)[number], TextKey> = {
  flow: "Arrow",
  "dashed flow": "Dashed arrow",
  "two-way flow": "Two-way arrow",
  "thick flow": "Thick arrow",
  link: "Line without an arrow",
};
const ROUTES: Record<(typeof CONNECTORS)[number], TextKey> = {
  "--": "Straight",
  "-|": "Across, then up or down",
  "|-": "Up or down, then across",
};
const EIGHT = [1, 2, 3, 4, 5, 6, 7, 8];
const INSIDE = ["white", ...EIGHT.map((n) => `tint${n}`), "container", ...EIGHT.map((n) => `series${n}`)];
const DARK = ["ink", "grey", ...EIGHT.map((n) => `deep${n}`)];
const TEXTS = new Set(["note", "strong note"]);
const HINTS: Record<Tool, TextKey> = {
  select: "Click on an element to change it, drag to move it, double-click to write.",
  add: "Click where it goes, then type its text.",
  connect: "Drag from an element to another one.",
};

const PIXELS = 96 / 25.4; // of the screen in a millimetre
const AROUND = 48; // pixels between the drawing and the edges of the work plane
const LARGEST_FIT = 2.4;
const ZOOMS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4, 6, 8];
const PRINTED = 300 / 96; // pixels of the PNG image in one of the screen, at its real size

interface Props {
  editor: SketchEditor;
  name: string;
  /** Width of the figure on paper, in millimetres. */
  printed: number;
  src: string;
  /** The same image, sharp at any size, if it was made. */
  vector: string | null;
  busy: boolean;
  onLine: (line: number) => void;
  /** The source was typed in and has not been drawn. */
  typed: boolean;
}

/** Work plane of a diagram: its tools, its image, what can be added and the settings of what is selected. */
export function DiagramEditor({ editor, name, printed, src, vector, busy, onLine, typed }: Props) {
  const { elements, ready, apply, drawing } = editor;
  const sketch = editor.sketch!;
  const [tool, setTool] = useState<Tool>("select");
  const [adding, setAdding] = useState("server");
  const [palette, setPalette] = useState(false);
  const [selected, setSelected] = useState<number[]>([]);
  const [whole, setWhole] = useState(false);
  const plane = useRef<HTMLDivElement>(null);
  const { zoom, fitted, change, fit } = useZoom(plane, printed, (printed * sketch.height) / sketch.width);

  useEffect(() => {
    if (!whole) return;
    const leave = (e: KeyboardEvent) => e.key === "Escape" && !e.defaultPrevented && setWhole(false);
    window.addEventListener("keydown", leave);
    return () => window.removeEventListener("keydown", leave);
  }, [whole]);

  const choose = (next: Tool) => {
    setTool(next);
    if (next === "add") setPalette(true);
  };
  const found = ready ? selected.flatMap((id) => elements[id] ?? []) : [];
  const low = isLow(plane.current, editor, selected);
  const hint = typed
    ? t("Run the code to change the image again.")
    : !ready
      ? t("The image will be ready in a moment.")
      : t(HINTS[tool]);

  return (
    <section className="diagram-editor" data-whole={whole || undefined} aria-label={t("Editor of the diagram")} aria-busy={busy}>
      <div className="editor-tools">
        <div className="tool-group" role="group" aria-label={t("Tools")}>
          <ToolButton label={t("Select and move")} on={tool === "select"} disabled={!ready} onClick={() => choose("select")}>
            <MousePointer2 size={17} aria-hidden="true" />
          </ToolButton>
          <ToolButton label={t("Connect two elements")} on={tool === "connect"} disabled={!ready} onClick={() => choose("connect")}>
            <Spline size={17} aria-hidden="true" />
          </ToolButton>
        </div>
        <button
          type="button"
          className="button small"
          aria-pressed={palette}
          aria-expanded={palette}
          onClick={() => {
            setPalette(!palette);
            if (palette && tool === "add") setTool("select");
          }}
        >
          <Shapes size={15} aria-hidden="true" />
          {t("Add")}
        </button>
        <span className="space" />
        <div className="tool-group">
          <IconButton icon={Undo2} label={t("Undo (Ctrl+Z)")} disabled={!editor.canUndo} onClick={editor.undo} />
          <IconButton icon={Redo2} label={t("Redo (Ctrl+Shift+Z)")} disabled={!editor.canRedo} onClick={editor.redo} />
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
        <IconButton
          icon={whole ? Minimize : Maximize}
          label={whole ? t("Leave the whole window (Escape)") : t("Edit in the whole window")}
          onClick={() => setWhole(!whole)}
        />
      </div>
      <div className="editor-body">
        {palette && (
          <div className="editor-palette">
            <DiagramPalette
              own={sketch.objects}
              value={tool === "add" ? adding : ""}
              draggable={ready}
              onPick={(look) => {
                setAdding(look);
                setTool("add");
              }}
            />
          </div>
        )}
        <div className="plane-frame">
          <div
            ref={plane}
            className="plane"
            onPointerDown={(e) => {
              // next to the sheet, which answers for itself
              if (!(e.target as Element).closest(".sketch")) setSelected([]);
            }}
          >
            <div className="stage">
              <div className="sheet">
                <SketchCanvas
                  src={vector && zoom * window.devicePixelRatio > PRINTED ? vector : src}
                  alt={t("Figure {name}", { name })}
                  width={printed * PIXELS * zoom}
                  adding={adding}
                  editor={editor}
                  tool={tool}
                  onTool={choose}
                  selected={selected}
                  onSelect={setSelected}
                  onLine={onLine}
                />
              </div>
            </div>
          </div>
          {(drawing || busy) && (
            <span className="drawing" role="status">
              <Spinner size={13} />
              {t("Drawing…")}
            </span>
          )}
          {found.length > 0 && tool === "select" ? (
            <Settings
              key={found.map((e) => e.id).join()}
              editor={editor}
              found={found}
              high={low}
              onLine={onLine}
              onDelete={() => {
                apply(deletion(sketch, selected));
                setSelected([]);
              }}
              onClose={() => setSelected([])}
            />
          ) : (
            <p className="editor-hint" aria-live="polite">{hint}</p>
          )}
          {editor.error && <p className="editor-error" role="alert">{editor.error}</p>}
        </div>
      </div>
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
const ToolButton = ({ label, on, disabled, onClick, children }: ToolProps) => (
  <Tip text={label}>
    <button type="button" className="symbol-button" aria-label={label} aria-pressed={on} disabled={disabled} onClick={onClick}>
      {children}
    </button>
  </Tip>
);

interface SettingsProps {
  editor: SketchEditor;
  found: DiagramElement[];
  /** At the top of the plane, when what is selected is at its bottom. */
  high: boolean;
  onLine: (line: number) => void;
  onDelete: () => void;
  onClose: () => void;
}

/** Settings of what is selected, over the work plane: the drawing does not move when they appear. */
function Settings({ editor, found, high, onLine, onDelete, onClose }: SettingsProps) {
  const { elements, apply } = editor;
  const sketch = editor.sketch!;
  const only = found.length === 1 ? found[0]! : null;
  const line = found[0]!.kind === "line";
  const same = found.every((e) => (e.kind === "line") === line);
  const set = (changes: Partial<DiagramEdit>) => apply(found.map(({ id }) => ({ do: "set", id, ...changes })));
  const text = only ? (only.kind === "line" ? (elements[only.label]?.text ?? "") : only.text) : "";
  const look = found.every((e) => e.look === found[0]!.look) ? found[0]!.look : "";
  const shaped = same && !line && found.every((e) => isShape(e.look, sketch.objects));
  const coloured = same && (line || found.every((e) => e.look || e.members.length));
  const colours = line || found.every((e) => TEXTS.has(e.look)) ? DARK : INSIDE;
  const current = found.every((e) => e.colour === found[0]!.colour) ? found[0]!.colour || (line ? "ink" : "") : "";
  return (
    <div className="editor-settings" data-high={high || undefined} role="group" aria-label={t("Settings of the selection")}>
      {only ? (
        <TextArea
          text={shownText(text)}
          label={line ? t("Text along the arrow") : t("Text")}
          onDone={(value) => set({ text: typedText(value) })}
        />
      ) : (
        <span className="selection-size">{count(found.length, "{n} element", "{n} elements")}</span>
      )}
      {shaped && (
        <div className="tool-group" role="group" aria-label={t("Shape")}>
          <FormChoice look={look} own={sketch.objects} onPick={(next) => set({ look: next })} />
          {!isObject(look) &&
            LOOKS.map((value) => (
              <ToolButton key={value} label={t(SHAPE_NAMES[value])} on={look === value} onClick={() => set({ look: value })}>
                <ShapeSymbol name={value} />
              </ToolButton>
            ))}
        </div>
      )}
      {same && line && (
        <div className="tool-group" role="group" aria-label={t("Kind of arrow")}>
          {LINES.map((value) => (
            <ToolButton key={value} label={t(ARROWS[value])} on={look === value} onClick={() => set({ look: value })}>
              <ArrowSymbol name={value} />
            </ToolButton>
          ))}
        </div>
      )}
      {only && line && only.connector && (
        <div className="tool-group" role="group" aria-label={t("Route")}>
          {CONNECTORS.map((value) => (
            <ToolButton key={value} label={t(ROUTES[value])} on={only.connector === value} onClick={() => set({ connector: value })}>
              <RouteSymbol name={value} />
            </ToolButton>
          ))}
        </div>
      )}
      {coloured && (
        <div className="colour-grid" data-rows={colours === INSIDE ? 2 : 1} role="group" aria-label={t("Colour")}>
          {colours.map((colour) => (
            <button
              key={colour}
              type="button"
              className="swatch"
              title={colourName(colour)}
              aria-label={colourName(colour)}
              aria-pressed={current === colour}
              style={{ background: sketch.colours[colour] }}
              onClick={() => set({ colour })}
            />
          ))}
        </div>
      )}
      <div className="tool-group">
        {only && <IconButton icon={Code} label={t("See line {line} of the code", { line: only.line })} onClick={() => onLine(only.line)} />}
        <IconButton icon={Trash2} className="danger" label={t("Delete")} onClick={onDelete} />
        <IconButton icon={X} label={t("Close")} onClick={onClose} />
      </div>
      {found.some((e) => e.repeated) && (
        <small>
          <CornerDownRight size={13} aria-hidden="true" />
          {t("Written once in a loop: every copy changes.")}
        </small>
      )}
    </div>
  );
}

const isShape = (look: string, own: string[]) => look in SHAPE_NAMES || isObject(look) || own.includes(look);

function colourName(colour: string) {
  const n = Number(colour.slice(-1));
  if (colour === "white") return t("White");
  if (colour === "ink") return t("Black");
  if (colour === "grey") return t("Grey");
  if (colour === "container") return t("Light grey");
  if (colour.startsWith("tint")) return t("Pale colour {n}", { n });
  return colour.startsWith("deep") ? t("Dark colour {n}", { n }) : t("Full colour {n}", { n });
}

/** Drawing of what is selected, which opens the others. */
function FormChoice({ look, own, onPick }: { look: string; own: string[]; onPick: (look: string) => void }) {
  const [open, setOpen] = useState(false);
  const label = t("Draw it as…");
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Tip text={label}>
        <Popover.Trigger asChild>
          <button type="button" className="form-choice" aria-label={label}>
            <LookPicture look={isObject(look) || own.includes(look) ? look : "server"} />
            <ChevronDown size={14} aria-hidden="true" />
          </button>
        </Popover.Trigger>
      </Tip>
      <Popover.Portal>
        <Popover.Content className="menu form-menu" side="top" sideOffset={10} collisionPadding={10} aria-label={label}>
          <DiagramPalette
            own={own}
            value={look}
            onPick={(next) => {
              setOpen(false);
              onPick(next);
            }}
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function TextArea({ text, label, onDone }: { text: string; label: string; onDone: (text: string) => void }) {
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

/** Whether what is selected is where the settings usually go. */
function isLow(plane: HTMLDivElement | null, { sketch }: SketchEditor, selected: number[]) {
  const surface = plane?.querySelector(".sketch")?.getBoundingClientRect();
  const shape = sketch?.shapes.find((s) => s.id === selected[0]);
  if (!surface || !shape || !plane) return false;
  const bottom = shape.box ? solid(shape)[1] + shape.box[3] : Math.max(...shape.routes.flat().map(([, y]) => y));
  const frame = plane.getBoundingClientRect();
  return surface.top + (bottom / sketch!.height) * surface.height > frame.bottom - 110;
}

/** Size of the image on the screen. 1 is its size on paper; it fits the plane until the user chooses. */
function useZoom(plane: React.RefObject<HTMLDivElement | null>, width: number, height: number) {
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

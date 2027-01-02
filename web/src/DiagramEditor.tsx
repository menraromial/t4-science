import { ChevronDown, Code, CornerDownRight, MousePointer2, Shapes, Spline, Trash2, X } from "lucide-react";
import { Popover } from "radix-ui";
import { useRef, useState } from "react";
import { CONNECTORS, deletion, LINES, LOOKS, shownText, solid, typedText, type DiagramEdit, type DiagramElement, type SketchEditor } from "./diagram";
import { DiagramPalette, LookPicture, SHAPE_NAMES } from "./DiagramPalette";
import { count, t, type TextKey } from "./i18n";
import { isObject } from "./objects";
import { SketchCanvas, type Tool } from "./SketchCanvas";
import { ArrowSymbol, RouteSymbol, ShapeSymbol } from "./symbols";
import { IconButton, Tip } from "./ui";
import { PIXELS } from "./Rulers";
import { TextArea, ToolButton, WorkPlane } from "./WorkPlane";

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
  select: "Click to change, drag to move, double-click to write.",
  add: "Click where it goes, then type its text.",
  connect: "Drag from an element to another one.",
};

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
  const plane = useRef<HTMLDivElement>(null);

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
    <WorkPlane
      label={t("Editor of the diagram")}
      width={printed}
      height={(printed * sketch.height) / sketch.width}
      busy={busy}
      drawing={drawing}
      error={editor.error}
      history={editor}
      plane={plane}
      selecting={selected.length > 0}
      onOutside={() => setSelected([])}
      tools={
        <>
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
        </>
      }
      palette={
        palette && (
          <DiagramPalette
            own={sketch.objects}
            value={tool === "add" ? adding : ""}
            draggable={ready}
            onPick={(look) => {
              setAdding(look);
              setTool("add");
            }}
          />
        )
      }
      hint={hint}
      over={
        found.length > 0 && tool === "select" && (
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
        )
      }
    >
      {(zoom) => (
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
      )}
    </WorkPlane>
  );
}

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

/** Whether what is selected is where the settings usually go. */
function isLow(plane: HTMLDivElement | null, { sketch }: SketchEditor, selected: number[]) {
  const surface = plane?.querySelector(".sketch")?.getBoundingClientRect();
  const shape = sketch?.shapes.find((s) => s.id === selected[0]);
  if (!surface || !shape || !plane) return false;
  const bottom = shape.box ? solid(shape)[1] + shape.box[3] : Math.max(...shape.routes.flat().map(([, y]) => y));
  const frame = plane.getBoundingClientRect();
  return surface.top + (bottom / sketch!.height) * surface.height > frame.bottom - 110;
}

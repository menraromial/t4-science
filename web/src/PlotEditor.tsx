import { MousePointer2, MoveUpRight, Shapes, SlidersHorizontal, Type } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { LookPicture, Palette } from "./DiagramPalette";
import { t, type TextKey } from "./i18n";
import { objectName } from "./objects";
import { FORMS, isFormName, type FormName } from "./plot";
import { PlotCanvas } from "./PlotCanvas";
import { PlotBar, PlotPanel } from "./PlotSettings";
import { remember, remembered } from "./remember";
import type { Preview, StyleEditor } from "./style";
import { FormSymbol } from "./symbols";
import { PIXELS } from "./Rulers";
import { ToolButton, WorkPlane } from "./WorkPlane";

const NAMES: Record<FormName, TextKey> = {
  text: "Text",
  arrow: "Arrow",
  "two-way arrow": "Two-way arrow",
  line: "Line",
  bracket: "Bracket",
  box: "Rectangle",
  ellipse: "Ellipse",
  triangle: "Triangle",
  diamond: "Diamond",
  hexagon: "Hexagon",
  star: "Star",
  band: "Band",
  "rule x": "Vertical line",
  "rule y": "Horizontal line",
  pen: "Drawn by hand",
};
const nameOf = (form: string) => (isFormName(form) ? t(NAMES[form]) : objectName(form));

const MM = 25.4;
const POINTS = 72;

interface Props {
  editor: StyleEditor;
  preview: Preview;
  name: string;
  busy: boolean;
  /** The code was typed in and has not been run. */
  typed: boolean;
  selected: string;
  onSelect: (id: string) => void;
  onLine: (line: number) => void;
}

/** Work plane of a plot: everything on its image can be picked and changed, and its code follows. */
export function PlotEditor({ editor, preview, name, busy, typed, selected, onSelect, onLine }: Props) {
  const [tool, setTool] = useState("select");
  const [palette, setPalette] = useState(false);
  const [panel, setPanel] = useState(() => remembered("plot-panel") === "open");
  const plane = useRef<HTMLDivElement>(null);
  const [, , wide, high] = /viewBox="(\S+) (\S+) (\S+) (\S+)"/.exec(preview.svg)?.slice(1).map(Number) ?? [0, 0, 1, 1];
  // side by side, they would leave no room for the image
  const narrow = () => (plane.current?.closest(".figure-editor")?.clientWidth ?? 0) < 860;
  const open = (on: boolean) => {
    if (on && narrow()) setPalette(false);
    setPanel(on);
    remember("plot-panel", on ? "open" : "closed");
  };

  useEffect(() => {
    // what was selected can be gone from the new image
    const there = /^mark\d+$/.test(selected)
      ? Number(selected.slice(4)) <= (editor.style.marks?.length ?? 0)
      : /^p\d+(\.[xy])?$/.test(selected) || preview.elements.some((e) => e.id === selected && e.visible);
    if (selected && !there) onSelect("");
  }, [preview, selected, editor.style.marks, onSelect]);

  const choose = (next: string) => {
    setTool(next === tool ? "select" : next);
    if (next !== "select") onSelect("");
  };
  const settings = { editor, preview, selected, onSelect, onLine };
  const hint = typed
    ? t("Run the code to change the image again.")
    : tool === "select"
      ? t("Click to change, drag to move, double-click on a text to write.")
      : tool === "text"
        ? t("Click where the text goes.")
        : tool === "pen"
          ? t("Draw on the figure.")
          : isFormName(tool) && !tool.startsWith("rule")
            ? t("Drag on the figure to draw it. Shift keeps it regular.")
            : t("Click where it goes.");

  return (
    <WorkPlane
      label={t("Editor of the figure")}
      width={(wide! / POINTS) * MM}
      height={(high! / POINTS) * MM}
      busy={busy}
      drawing={editor.busy}
      error={editor.error && t("This setting could not be drawn: {reason}", { reason: editor.error })}
      history={typed ? { ...editor, canUndo: false, canRedo: false } : editor}
      plane={plane}
      selecting={selected !== "" || tool !== "select"}
      onOutside={() => {
        setTool("select");
        onSelect("");
      }}
      tools={
        <>
          <div className="tool-group" role="group" aria-label={t("Tools")}>
            <ToolButton label={t("Select and move")} on={tool === "select"} onClick={() => setTool("select")}>
              <MousePointer2 size={17} aria-hidden="true" />
            </ToolButton>
            <ToolButton label={t("Write a text")} on={tool === "text"} disabled={typed} onClick={() => choose("text")}>
              <Type size={17} aria-hidden="true" />
            </ToolButton>
            <ToolButton label={t("Draw an arrow")} on={tool === "arrow"} disabled={typed} onClick={() => choose("arrow")}>
              <MoveUpRight size={17} aria-hidden="true" />
            </ToolButton>
          </div>
          <button type="button" className="button small" aria-pressed={palette} aria-expanded={palette} onClick={() => {
              if (!palette && narrow()) open(false);
              setPalette(!palette);
            }}
          >
            <Shapes size={15} aria-hidden="true" />
            <span>{t("Add")}</span>
          </button>
        </>
      }
      more={
        <button type="button" className="button small" aria-pressed={panel} aria-expanded={panel} onClick={() => open(!panel)}>
          <SlidersHorizontal size={15} aria-hidden="true" />
          <span>{t("Settings")}</span>
        </button>
      }
      palette={
        palette && (
          <Palette
            first={[{ title: t("Annotations"), looks: [...FORMS] }]}
            nameOf={nameOf}
            picture={(look) => (isFormName(look) ? <span className="look-picture"><FormSymbol name={look} /></span> : <LookPicture look={look} />)}
            value={tool}
            draggable={!typed}
            onPick={choose}
          />
        )
      }
      side={panel && !typed && <PlotPanel {...settings} onClose={() => open(false)} />}
      hint={hint}
      over={
        selected && !panel && !typed && tool === "select" && (
          <PlotBar {...settings} high={isLow(plane.current, preview, selected, high!)} onMore={() => open(true)} />
        )
      }
    >
      {(zoom) => (
        <PlotCanvas
          name={name}
          preview={preview}
          editor={editor}
          width={(wide! / POINTS) * MM * PIXELS * zoom}
          tool={tool}
          onTool={setTool}
          selected={selected}
          onSelect={onSelect}
          locked={typed}
        />
      )}
    </WorkPlane>
  );
}

/** Whether what is selected is where its settings usually go. */
function isLow(plane: HTMLDivElement | null, preview: Preview, id: string, height: number) {
  const image = plane?.querySelector(".sketch")?.getBoundingClientRect();
  const frame = plane?.getBoundingClientRect();
  if (!image || !frame) return false;
  const [name, axis] = id.split(".");
  const panel = preview.panels.find((p) => p.id === name);
  const box =
    preview.marks.find((m) => m.id === id)?.box ??
    preview.legends.find((l) => l.id === id)?.box ??
    preview.elements.find((e) => e.id === id)?.box ??
    (axis === "x" ? panel?.x.box : undefined);
  return box !== undefined && image.top + ((box[1] + box[3]) / height) * image.height > frame.bottom - 110;
}

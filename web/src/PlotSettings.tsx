import {
  AlignHorizontalSpaceAround, ArrowDownToLine, ArrowUpToLine, Bold, CaseSensitive, ChartColumn, Code, Copy, Eye, EyeOff, Frame,
  Italic, Minus, Plus, SlidersHorizontal, Trash2, X,
} from "lucide-react";
import { Popover } from "radix-ui";
import { useEffect, useState, type ReactNode } from "react";
import { Choice, Field, GridIcon, LineIcon, MarkerIcon, Slider, Toggle } from "./controls";
import { FONT_ROLES, fontName, inheritedFont, kitFont, withFont } from "./figureStyle";
import { FontPicker } from "./FontPicker";
import { formatNumber, t, type TextKey } from "./i18n";
import { objectName } from "./objects";
import { isForm, isLine, isSpan, movedMark, rankOfMark } from "./plot";
import { hidden } from "./PlotCanvas";
import { AXES_PRESETS, COLORMAPS, PALETTES, SWATCHES, withPalette, type AxesPreset } from "./presets";
import type {
  AxesPart, FigureElement, Fonts, Hatch, LegendPart, LineStyle, Mark, Marker, Panel, Preview, ScaleName, ScalePart,
  Series, Style, StyleEditor, TextPart, TextRole, Trace,
} from "./style";
import { ArrowSymbol } from "./symbols";
import { IconButton, Tip } from "./ui";
import { TextArea, ToolButton } from "./WorkPlane";

// --- choices --------------------------------------------------------------------

const LINES: { value: LineStyle; label: TextKey; icon: ReactNode }[] = [
  { value: "-", label: "Solid", icon: <LineIcon dash="" /> },
  { value: "--", label: "Dashes", icon: <LineIcon dash="6 3" /> },
  { value: ":", label: "Dots", icon: <LineIcon dash="2 2.5" /> },
  { value: "-.", label: "Dash and dot", icon: <LineIcon dash="7 2.5 2 2.5" /> },
];
const MARKER_NAMES: [Marker, TextKey][] = [
  ["none", "No marker"], ["o", "Circle"], ["s", "Square"], ["^", "Triangle"], ["v", "Inverted triangle"],
  ["D", "Diamond"], ["P", "Cross"], ["X", "Slanted cross"], ["*", "Star"],
];
const MARKERS = MARKER_NAMES.map(([value, label]) => ({ value, label, icon: <MarkerIcon shape={value} /> }));
const PATHS: { value: NonNullable<Trace["path"]>; label: TextKey; d: string }[] = [
  { value: "straight", label: "Straight between the points", d: "M2 13L9 5 16 10 24 2" },
  { value: "smooth", label: "Smooth, through every point", d: "M2 13C5 8 6 5 9 5S13 10 16 10 21 7 24 2" },
  { value: "steps", label: "In steps", d: "M2 13H8V6H16V10H20V3H25" },
];
const HATCHES: Hatch[] = ["none", "/", "\\", "x", "-", "|", ".", "o"];
const GRIDS = [
  { value: "none", label: "None" },
  { value: "y", label: "Horizontal" },
  { value: "x", label: "Vertical" },
  { value: "xy", label: "Both" },
] as const;
const FRAMES = [
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
  { value: "none", label: "No frame" },
] as const;
const HEADS = [
  { value: "end", label: "Arrow", look: "flow" },
  { value: "both", label: "Two-way arrow", look: "two-way flow" },
  { value: "none", label: "Line without an arrow", look: "link" },
] as const;

const ROLES: Record<TextRole, TextKey> = {
  title: "title",
  x_label: "x axis name",
  y_label: "y axis name",
  annotation: "annotation",
  figure_text: "text",
  legend: "legend",
  legend_title: "legend title",
};
const FONT_OF: Record<TextRole, keyof Fonts> = {
  title: "title",
  x_label: "labels",
  y_label: "labels",
  annotation: "annotations",
  figure_text: "annotations",
  legend: "legend",
  legend_title: "legend",
};
const KINDS: Partial<Record<FigureElement["kind"], TextKey>> = {
  curve: "this curve",
  points: "these points",
  band: "this band",
  bars: "these bars",
  shape: "this shape",
  handle: "this handle",
};
const MARK_NAMES: Record<Mark["kind"], TextKey> = {
  text: "Text", object: "Object", arrow: "Arrow", line: "Line", bracket: "Bracket", box: "Rectangle", ellipse: "Ellipse",
  triangle: "Triangle", diamond: "Diamond", hexagon: "Hexagon", star: "Star", band: "Band", rule: "Reference line", pen: "Drawn by hand",
};

const translated = <T extends { label: TextKey }>(options: readonly T[]) => options.map((o) => ({ ...o, label: t(o.label) }));
const clean = (text: string) => text.replaceAll("$", "").replaceAll("\n", " ");

/** Name of a series. Without one, it is told by its panel and its rank in it. */
function seriesName({ name, panel, rank }: Series) {
  if (!panel) return name;
  const place = name || t("Panel {panel}", { panel });
  return rank ? `${place}, ${t("series {rank}", { rank })}` : place;
}

// --- targets --------------------------------------------------------------------

type Target =
  | { kind: "figure" }
  | { kind: "trace"; element: FigureElement }
  | { kind: "text"; element: FigureElement }
  | { kind: "legend"; id: string }
  | { kind: "panel"; panel: Panel }
  | { kind: "axis"; panel: Panel; axis: "x" | "y" }
  | { kind: "mark"; mark: Mark; rank: number };

export function targetOf(id: string, preview: Preview, style: Style): Target {
  const rank = rankOfMark(id);
  const mark = style.marks?.[rank];
  if (mark) return { kind: "mark", mark, rank };
  const element = preview.elements.find((e) => e.id === id);
  if (element?.kind === "text") return { kind: "text", element };
  if (element?.kind === "legend") return { kind: "legend", id };
  if (element) return { kind: "trace", element };
  const [name, axis] = id.split(".");
  const panel = preview.panels.find((p) => p.id === name);
  if (panel) return axis === "x" || axis === "y" ? { kind: "axis", panel, axis } : { kind: "panel", panel };
  return { kind: "figure" };
}

interface Props {
  editor: StyleEditor;
  preview: Preview;
  selected: string;
  onSelect: (id: string) => void;
  onLine: (line: number) => void;
}

/** Name of what is selected. */
function titleOf(target: Target, preview: Preview) {
  const place = (panel: Panel) => (preview.panels.length > 1 ? t("Panel {panel}", { panel: panel.id.slice(1) }) : t("Axes"));
  if (target.kind === "figure") return t("Whole figure");
  if (target.kind === "legend") return t("Legend");
  if (target.kind === "text") return capital(t(ROLES[target.element.role ?? "annotation"]));
  if (target.kind === "panel") return place(target.panel);
  if (target.kind === "axis") return capital(target.axis === "x" ? t("x axis") : t("y axis"));
  if (target.kind === "mark") return target.mark.kind === "object" ? objectName(target.mark.name ?? "") : t(MARK_NAMES[target.mark.kind]);
  if (target.element.kind === "map") return t("Colour map");
  const series = preview.series.find((s) => s.key === target.element.series[0]);
  return series ? clean(seriesName(series)) : t("Curve");
}
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** Line of the code that holds the changes of a target, or 0. */
function lineOf(target: Target, selected: string, { lines }: StyleEditor) {
  if (target.kind === "trace") return lines[selected] ?? lines[target.element.series[0] ?? ""] ?? 0;
  return lines[target.kind === "figure" ? "figure" : selected] ?? 0;
}

/** Settings of the selection over the plane: the ones that are used the most. */
export function PlotBar({ editor, preview, selected, onSelect, onLine, high, onMore }: Props & { high: boolean; onMore: () => void }) {
  const target = targetOf(selected, preview, editor.style);
  const line = lineOf(target, selected, editor);
  if (target.kind === "figure") return null;
  return (
    <div className="editor-settings" data-high={high || undefined} role="group" aria-label={t("Settings of the selection")}>
      {target.kind === "trace" && <TraceBar key={selected} {...{ editor, preview }} element={target.element} />}
      {target.kind === "text" && <TextBar key={selected} {...{ editor, preview }} element={target.element} />}
      {target.kind === "legend" && <LegendBar {...{ editor, preview }} id={target.id} />}
      {target.kind === "panel" && <PanelBar {...{ editor }} panel={target.panel} />}
      {target.kind === "axis" && <AxisBar key={selected} {...{ editor }} panel={target.panel} axis={target.axis} />}
      {target.kind === "mark" && <MarkBar key={selected} {...{ editor, onSelect, preview }} mark={target.mark} rank={target.rank} />}
      <div className="tool-group">
        <IconButton icon={SlidersHorizontal} label={t("All the settings")} onClick={onMore} />
        {line > 0 && <IconButton icon={Code} label={t("See line {line} of the code", { line })} onClick={() => onLine(line)} />}
        <Removal {...{ editor, preview, selected, target, onSelect }} />
        <IconButton icon={X} label={t("Close")} onClick={() => onSelect("")} />
      </div>
    </div>
  );
}

function Removal({ editor, preview, selected, target, onSelect }: Omit<Props, "onLine"> & { target: Target }) {
  if (target.kind === "panel" || target.kind === "axis" || target.kind === "figure") return null;
  const mark = target.kind === "mark";
  return (
    <IconButton
      icon={mark ? Trash2 : EyeOff}
      className={mark ? "danger" : undefined}
      label={mark ? t("Delete") : t("Hide")}
      onClick={() => {
        editor.change(hidden(editor.style, selected, preview));
        onSelect("");
      }}
    />
  );
}

/** Every setting of the selection, or of the whole figure. */
export function PlotPanel({ editor, preview, selected, onSelect, onLine, onClose }: Props & { onClose: () => void }) {
  const target = targetOf(selected, preview, editor.style);
  const line = lineOf(target, selected, editor);
  const common = { editor, preview };
  return (
    <div className="plot-panel">
      <header>
        <h3>{titleOf(target, preview)}</h3>
        {line > 0 && <IconButton icon={Code} label={t("See line {line} of the code", { line })} onClick={() => onLine(line)} />}
        <Removal {...{ editor, preview, selected, target, onSelect }} />
        <IconButton icon={X} label={t("Close the settings")} onClick={onClose} />
      </header>
      <div className="style-body">
        {target.kind !== "figure" && (
          <button type="button" className="link" onClick={() => onSelect("")}>{t("Whole figure")}</button>
        )}
        {target.kind === "figure" && <WholeFigure {...common} onSelect={onSelect} />}
        {target.kind === "trace" && <TraceSettings key={selected} {...common} element={target.element} />}
        {target.kind === "text" && <TextSettings key={selected} {...common} element={target.element} />}
        {target.kind === "legend" && <LegendSettings {...common} id={target.id} onSelect={onSelect} />}
        {target.kind === "panel" && <PanelSettings key={selected} {...common} panel={target.panel} onSelect={onSelect} />}
        {target.kind === "axis" && <AxisSettings key={selected} {...common} panel={target.panel} axis={target.axis} />}
        {target.kind === "mark" && <MarkSettings key={selected} {...common} mark={target.mark} rank={target.rank} />}
      </div>
    </div>
  );
}

// --- small controls -------------------------------------------------------------

/** Colour shown by a button, which opens the others. `none` adds the choice of having no colour. */
function ColourButton({ label, value, none, onChange }: { label: string; value: string | null; none?: string; onChange: (colour: string) => void }) {
  const empty = !value || value === "none";
  return (
    <Popover.Root>
      <Tip text={label}>
        <Popover.Trigger asChild>
          <button type="button" className="colour-button" aria-label={label} data-empty={empty || undefined}>
            <i style={{ background: empty ? undefined : value }} />
          </button>
        </Popover.Trigger>
      </Tip>
      <Popover.Portal>
        <Popover.Content className="menu colour-menu" side="top" sideOffset={10} collisionPadding={10} aria-label={label}>
          <div className="swatches">
            {none && (
              <button type="button" className="swatch plain" aria-pressed={empty} title={none} aria-label={none} onClick={() => onChange("none")}>
                <X size={13} aria-hidden="true" />
              </button>
            )}
            {["#ffffff", ...SWATCHES].map((colour) => (
              <button
                key={colour}
                type="button"
                className="swatch"
                style={{ background: colour }}
                aria-label={`${label} ${colour}`}
                aria-pressed={value === colour}
                onClick={() => onChange(colour)}
              />
            ))}
          </div>
          <label className="any-colour">
            {t("Another colour")}
            <input type="color" value={empty ? "#ffffff" : value} onChange={(e) => onChange(e.target.value)} />
          </label>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

const ColourField = (props: { label: string; value: string | null; none?: string; onChange: (colour: string) => void }) => (
  <Field label={props.label}>
    <ColourButton {...props} />
  </Field>
);

/** Number with a button on each side. */
function Stepper({ label, icon, value, step, min, max, unit, onChange }: { label: string; icon?: ReactNode; value: number; step: number; min: number; max: number; unit?: string; onChange: (value: number) => void }) {
  const go = (way: number) => onChange(Number(Math.min(max, Math.max(min, value + way * step)).toFixed(2)));
  return (
    <div className="stepper" role="group" aria-label={label}>
      <IconButton icon={Minus} size={14} label={t("{name}: less", { name: label })} disabled={value <= min} onClick={() => go(-1)} />
      <Tip text={label}>
        <output>{icon}{formatNumber(Number(value.toFixed(2)))}{unit && ` ${unit}`}</output>
      </Tip>
      <IconButton icon={Plus} size={14} label={t("{name}: more", { name: label })} disabled={value >= max} onClick={() => go(1)} />
    </div>
  );
}

/** Number typed by the user. Empty, it is left to the figure. */
function NumberField({ label, value, placeholder, wide, onDone }: { label: string; value: number | undefined; placeholder?: string; wide?: boolean; onDone: (value: number | undefined) => void }) {
  const shown = value === undefined ? "" : formatNumber(value, { useGrouping: false });
  const [typed, setTyped] = useState(shown);
  useEffect(() => setTyped(shown), [shown]);
  const finish = () => {
    if (typed.trim() === shown) return;
    const number = Number(typed.trim().replace(",", "."));
    if (!typed.trim()) onDone(undefined);
    else if (Number.isFinite(number)) onDone(number);
    else setTyped(shown);
  };
  return (
    <input
      type="text"
      inputMode="decimal"
      className="number"
      data-wide={wide || undefined}
      aria-label={label}
      title={label}
      placeholder={placeholder}
      value={typed}
      onChange={(e) => setTyped(e.target.value)}
      onBlur={finish}
      onKeyDown={(e) => {
        if (e.key === "Enter") finish();
        if (e.key === "Escape") {
          e.preventDefault();
          setTyped(shown);
        }
      }}
    />
  );
}

const Icons = <T extends string>({ label, value, options, onChange }: { label: string; value: T | null; options: readonly { value: T; label: string; icon: ReactNode }[]; onChange: (value: T) => void }) => (
  <div className="tool-group" role="group" aria-label={label}>
    {options.map((o) => (
      <ToolButton key={o.value} label={o.label} on={value === o.value} onClick={() => onChange(o.value)}>{o.icon}</ToolButton>
    ))}
  </div>
);

const Reset = ({ shown, onClick }: { shown: boolean; onClick: () => void }) =>
  shown ? <button type="button" className="button small" onClick={onClick}>{t("Back to the original")}</button> : null;

const PathIcon = ({ d }: { d: string }) => (
  <svg width="26" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7"><path d={d} /></svg>
);
const paths = () => PATHS.map(({ value, label, d }) => ({ value, label: t(label), icon: <PathIcon d={d} /> }));
const grids = () => GRIDS.map(({ value, label }) => ({ value, label: t(label), icon: <GridIcon lines={value === "none" ? "" : value} /> }));

// --- series ---------------------------------------------------------------------

/** Value shared by the elements, or null if they differ. */
function shared<K extends keyof FigureElement>(elements: FigureElement[], key: K) {
  const values = new Set(elements.map((e) => e[key]).filter((v) => v !== undefined && v !== null));
  return values.size === 1 ? ([...values][0] as NonNullable<FigureElement[K]>) : null;
}
const first = (elements: FigureElement[], key: "width" | "size" | "opacity") =>
  elements.map((e) => e[key]).find((v) => typeof v === "number") as number | undefined;

interface ElementProps {
  editor: StyleEditor;
  preview: Preview;
  element: FigureElement;
}

/** Settings of a series, or of one element when the user has chosen it. */
function useTrace({ editor: { style, change }, preview, element }: ElementProps, alone: boolean) {
  const key = element.series[0];
  const single = alone || element.kind === "map" || !key;
  const [scope, id] = single ? (["elements", element.id] as const) : (["series", key] as const);
  const members = single ? [element] : preview.elements.filter((e) => e.kind !== "text" && e.series.includes(key));
  const trace: Trace = style[scope]?.[id] ?? {};
  const set = (next: Trace, merge?: string) =>
    change({ ...style, [scope]: { ...style[scope], [id]: { ...trace, ...next } } }, merge && `${merge} ${id}`);
  const reset = () => {
    const { [id]: _removed, ...rest } = style[scope] ?? {};
    change({ ...style, [scope]: rest });
  };
  const lines = members.filter((e) => typeof e.width === "number");
  const markers = members.filter((e) => e.marker !== undefined);
  return {
    trace, set, reset, members, lines, markers,
    marked: markers.filter((e) => (trace.marker ?? e.marker) !== "none"),
    curves: members.filter((e) => e.kind === "curve"),
    bars: members.filter((e) => e.kind === "bars"),
    filled: members.filter((e) => e.kind === "bars" || e.kind === "shape" || e.kind === "band"),
    bands: members.filter((e) => e.kind === "band"),
    solid: members.filter((e) => e.kind !== "band" && e.opacity !== undefined),
    colour: trace.color ?? members.find((e) => e.kind !== "handle")?.color ?? members[0]?.color ?? null,
  };
}

function TraceBar(props: ElementProps) {
  const { trace, set, colour, lines, markers, marked, curves, bars } = useTrace(props, Boolean(props.editor.style.elements?.[props.element.id]));
  if (props.element.kind === "map") return <Maps element={props.element} trace={trace} set={set} />;
  return (
    <>
      <span className="selection-name">{titleOf({ kind: "trace", element: props.element }, props.preview)}</span>
      {colour && <ColourButton label={t("Colour")} value={colour} onChange={(color) => set({ color }, "color")} />}
      {lines.length > 0 && (
        <>
          <Icons label={t("Line")} value={trace.line ?? ((shared(lines, "line") || null) as LineStyle | null)} options={translated(LINES)} onChange={(line) => set({ line })} />
          <Stepper label={t("Thickness")} unit="pt" min={0.2} max={10} step={0.2} value={trace.width ?? first(lines, "width") ?? 1} onChange={(width) => set({ width }, "width")} />
        </>
      )}
      {curves.length > 0 && lines.length > 0 && (
        <Icons label={t("Form of the curve")} value={trace.path ?? null} options={paths()} onChange={(path) => set({ path })} />
      )}
      {markers.length > 0 && (
        <MarkerMenu
          value={trace.marker ?? ((shared(markers, "marker") || null) as Marker | null)}
          none={lines.length > 0}
          onChange={(marker) => set({ marker })}
        />
      )}
      {marked.length > 0 && lines.length === 0 && (
        <Stepper label={t("Marker size")} unit="pt" min={0.5} max={40} step={0.5} value={trace.size ?? first(marked, "size") ?? 4} onChange={(size) => set({ size }, "size")} />
      )}
      {bars.length > 0 && (
        <Stepper label={t("Width of the bars")} icon={<ChartColumn size={13} aria-hidden="true" />} unit="%" min={10} max={300} step={10} value={Math.round((trace.thick ?? 1) * 100)} onChange={(v) => set({ thick: v / 100 }, "thick")} />
      )}
    </>
  );
}

function MarkerMenu({ value, none, onChange }: { value: Marker | null; none: boolean; onChange: (marker: Marker) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Tip text={t("Marker")}>
        <Popover.Trigger asChild>
          <button type="button" className="symbol-button" aria-label={t("Marker")}><MarkerIcon shape={value ?? "o"} /></button>
        </Popover.Trigger>
      </Tip>
      <Popover.Portal>
        <Popover.Content className="menu icon-menu" side="top" sideOffset={10} collisionPadding={10} aria-label={t("Marker")}>
          <Icons
            label={t("Marker")}
            value={value}
            options={translated(none ? MARKERS : MARKERS.slice(1))}
            onChange={(marker) => {
              onChange(marker);
              setOpen(false);
            }}
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

const Maps = ({ element, trace, set }: { element: FigureElement; trace: Trace; set: (next: Trace) => void }) => (
  <Field label={t("Gradient")}>
    <select value={trace.colormap ?? element.colormap} aria-label={t("Gradient")} onChange={(e) => set({ colormap: e.target.value })}>
      {[...new Set([...(element.colormap ? [element.colormap] : []), ...COLORMAPS])].map((name) => <option key={name}>{name}</option>)}
    </select>
  </Field>
);

function TraceSettings(props: ElementProps) {
  const { editor, element } = props;
  const [alone, setAlone] = useState(Boolean(editor.style.elements?.[element.id]));
  const { trace, set, reset, colour, lines, markers, marked, curves, bars, filled, bands, solid } = useTrace(props, alone);
  const percent = (label: string, key: "opacity" | "fill" | "area" | "thick", value: number, min: number, max: number) => (
    <Slider label={label} unit="%" min={min} max={max} step={5} value={Math.round((trace[key] ?? value) * 100)} onChange={(v) => set({ [key]: v / 100 }, key)} />
  );
  if (element.kind === "map") {
    return (
      <>
        <Maps element={element} trace={trace} set={set} />
        <Reset shown={Object.keys(trace).length > 0} onClick={reset} />
      </>
    );
  }
  return (
    <>
      {element.series.length > 0 && (
        <Choice
          label={t("Apply to")}
          value={alone ? "alone" : "series"}
          options={[
            { value: "series", label: t("the whole series") },
            { value: "alone", label: t(KINDS[element.kind] ?? "this element") },
          ]}
          onChange={(v) => setAlone(v === "alone")}
        />
      )}
      {colour && <ColourField label={t("Colour")} value={colour} onChange={(color) => set({ color }, "color")} />}
      {lines.length > 0 && (
        <>
          <Choice label={t("Line")} value={trace.line ?? ((shared(lines, "line") || null) as LineStyle | null)} options={translated(LINES)} onChange={(line) => set({ line })} />
          <Slider label={t("Thickness")} unit="pt" min={0.2} max={6} step={0.1} value={trace.width ?? first(lines, "width") ?? 1} onChange={(width) => set({ width }, "width")} />
        </>
      )}
      {curves.length > 0 && (
        <>
          <Choice label={t("Form of the curve")} value={trace.path ?? null} options={paths()} onChange={(path) => set({ path })} />
          {trace.path === "smooth" && <p className="hint">{t("The curve still goes through every point: the data do not change.")}</p>}
          {percent(t("Surface below"), "area", 0, 0, 100)}
          {(trace.area ?? 0) > 0 && <button type="button" className="link" onClick={() => set({ area: undefined })}>{t("Without the surface")}</button>}
        </>
      )}
      {markers.length > 0 && (
        <Choice
          label={t("Marker")}
          value={trace.marker ?? ((shared(markers, "marker") || null) as Marker | null)}
          options={translated(lines.length > 0 ? MARKERS : MARKERS.slice(1))}
          onChange={(marker) => set({ marker })}
        />
      )}
      {marked.length > 0 && (
        <>
          <Slider label={t("Marker size")} unit="pt" min={1} max={16} step={0.5} value={trace.size ?? first(marked, "size") ?? 4} onChange={(size) => set({ size }, "size")} />
          {curves.length > 0 && (
            <Slider label={t("One marker out of")} min={1} max={20} step={1} value={trace.every ?? 1} onChange={(every) => set({ every: every > 1 ? every : undefined }, "every")} />
          )}
          <Toggle label={t("Hollow markers")} checked={trace.hollow ?? false} onChange={(hollow) => set({ hollow: hollow || undefined })} />
        </>
      )}
      {bars.length > 0 && percent(t("Width of the bars"), "thick", 1, 10, 200)}
      {filled.length > 0 && (
        <Field label={t("Pattern")}>
          <select value={trace.hatch ?? "none"} aria-label={t("Pattern")} onChange={(e) => set({ hatch: e.target.value as Hatch })}>
            {HATCHES.map((hatch) => <option key={hatch} value={hatch}>{hatch === "none" ? t("None") : hatch.repeat(6)}</option>)}
          </select>
        </Field>
      )}
      {(filled.length > 0 || marked.length > 0) && (
        <>
          <ColourField label={t("Edge")} value={trace.edge ?? null} onChange={(edge) => set({ edge, edge_width: trace.edge_width ?? 0.8 }, "edge")} />
          {trace.edge && <Slider label={t("Edge thickness")} unit="pt" min={0} max={4} step={0.1} value={trace.edge_width ?? 0.8} onChange={(edge_width) => set({ edge_width }, "edge_width")} />}
        </>
      )}
      {solid.length > 0 && percent(t("Opacity"), "opacity", first(solid, "opacity") ?? 1, 5, 100)}
      {bands.length > 0 && percent(t("Band opacity"), "fill", first(bands, "opacity") ?? 0.2, 5, 100)}
      <Depth order={trace.order} onChange={(order) => set({ order })} elements={props.preview.elements} />
      <Reset shown={Object.keys(trace).length > 0} onClick={reset} />
    </>
  );
}

/** In front of or behind the other elements. */
function Depth({ order, elements, onChange }: { order: number | undefined; elements: FigureElement[]; onChange: (order: number | undefined) => void }) {
  const orders = elements.filter((e) => e.kind !== "text" && e.kind !== "legend").map((e) => e.order);
  const [low, high] = [Math.min(...orders), Math.max(...orders)];
  return (
    <Field label={t("Depth")}>
      <button type="button" className="button small" onClick={() => onChange(high + 1)}><ArrowUpToLine size={14} aria-hidden="true" />{t("In front")}</button>
      <button type="button" className="button small" onClick={() => onChange(low - 1)}><ArrowDownToLine size={14} aria-hidden="true" />{t("Behind")}</button>
      {order !== undefined && <IconButton icon={X} size={14} label={t("Back to the original")} onClick={() => onChange(undefined)} />}
    </Field>
  );
}

// --- texts ----------------------------------------------------------------------

function useText({ editor: { style, change }, element }: ElementProps) {
  const part: TextPart = style.texts?.[element.id] ?? {};
  return {
    part,
    set: (next: TextPart, merge?: string) =>
      change({ ...style, texts: { ...style.texts, [element.id]: { ...part, ...next } } }, merge && `${merge} ${element.id}`),
    reset: () => {
      const { [element.id]: _removed, ...rest } = style.texts ?? {};
      change({ ...style, texts: rest });
    },
  };
}

function TextBar(props: ElementProps) {
  const { element } = props;
  const { part, set } = useText(props);
  const bold = part.bold ?? element.bold ?? false;
  const italic = part.italic ?? element.italic ?? false;
  return (
    <>
      <TextArea text={part.text ?? element.text ?? ""} label={t("Text")} onDone={(text) => text.trim() && set({ text })} />
      <ColourButton label={t("Colour")} value={part.color ?? element.color} onChange={(color) => set({ color }, "color")} />
      <Stepper label={t("Size")} unit="pt" min={3} max={40} step={0.5} value={part.size ?? element.size ?? 8} onChange={(size) => set({ size }, "size")} />
      <div className="tool-group">
        <ToolButton label={t("Bold")} on={bold} onClick={() => set({ bold: !bold })}><Bold size={15} aria-hidden="true" /></ToolButton>
        <ToolButton label={t("Italic")} on={italic} onClick={() => set({ italic: !italic })}><Italic size={15} aria-hidden="true" /></ToolButton>
      </div>
    </>
  );
}

function TextSettings(props: ElementProps) {
  const { editor, preview, element } = props;
  const { part, set, reset } = useText(props);
  const kind = FONT_OF[element.role ?? "annotation"];
  const figure = editor.style.figure ?? {};
  return (
    <>
      <div className="text-edit">
        <TextArea text={part.text ?? element.text ?? ""} label={t("Text")} onDone={(text) => text.trim() && set({ text })} />
        <p className="hint">{t("Press Enter to apply. Formulas are written between dollars, e.g. $x^2$.")}</p>
      </div>
      <Slider label={t("Size")} unit="pt" min={4} max={24} step={0.5} value={part.size ?? element.size ?? 8} onChange={(size) => set({ size }, "size")} />
      <Field label={t("Font")}>
        <FontPicker label={t("Font")} value={part.font} otherwise={figure.fonts?.[kind] ?? inheritedFont(kind, figure, preview)} follow={t("that of the figure")} onChange={(font) => set({ font })} />
      </Field>
      <div className="toggles">
        <Toggle label={t("Bold")} checked={part.bold ?? element.bold ?? false} onChange={(bold) => set({ bold })} />
        <Toggle label={t("Italic")} checked={part.italic ?? element.italic ?? false} onChange={(italic) => set({ italic })} />
      </div>
      <ColourField label={t("Colour")} value={part.color ?? element.color} onChange={(color) => set({ color }, "color")} />
      {!element.id.startsWith("legend") && (
        <Turn value={part.rotation ?? element.rotation ?? 0} onChange={(rotation) => set({ rotation }, "rotation")} />
      )}
      {part.offset && <button type="button" className="button small" onClick={() => set({ offset: undefined })}>{t("Put it back in place")}</button>}
      <Reset shown={Object.keys(part).length > 0} onClick={reset} />
    </>
  );
}

const Turn = ({ value, onChange }: { value: number; onChange: (degrees: number) => void }) => (
  <Slider label={t("Rotation")} unit="°" min={-180} max={180} step={5} value={value > 180 ? value - 360 : value} onChange={onChange} />
);

// --- legend ---------------------------------------------------------------------

function useLegend({ style, change }: StyleEditor, preview: Preview, id: string) {
  const described = preview.legends.find((l) => l.id === id)!;
  const part = style.legends?.[id] ?? {};
  return {
    described, part,
    now: { ...described, ...part },
    set: (next: LegendPart, merge?: string) =>
      change({ ...style, legends: { ...style.legends, [id]: { ...part, ...next } } }, merge && `${merge} ${id}`),
    reset: () => {
      const { [id]: _removed, ...rest } = style.legends ?? {};
      change({ ...style, legends: rest });
    },
  };
}

function LegendBar({ editor, preview, id }: { editor: StyleEditor; preview: Preview; id: string }) {
  const { now, described, set } = useLegend(editor, preview, id);
  return (
    <>
      <span className="selection-name">{t("Legend")}</span>
      <Stepper label={t("Size")} unit="pt" min={3} max={40} step={0.5} value={now.size} onChange={(size) => set({ size }, "size")} />
      {described.entries > 1 && (
        <Stepper label={t("Columns")} min={1} max={Math.min(described.entries, 12)} step={1} value={now.columns} onChange={(columns) => set({ columns }, "columns")} />
      )}
      <ToolButton label={t("Draw a frame around it")} on={now.frame} onClick={() => set({ frame: !now.frame })}><Frame size={16} aria-hidden="true" /></ToolButton>
    </>
  );
}

function LegendSettings({ editor, preview, id, onSelect }: { editor: StyleEditor; preview: Preview; id: string; onSelect: (id: string) => void }) {
  const { now, described, part, set, reset } = useLegend(editor, preview, id);
  const texts = preview.elements.filter((e) => e.id.startsWith(`${id}.`) && e.kind === "text");
  return (
    <>
      <Slider label={t("Size")} unit="pt" min={4} max={20} step={0.5} value={now.size} onChange={(size) => set({ size }, "size")} />
      {described.entries > 1 && (
        <Slider label={t("Columns")} min={1} max={Math.min(described.entries, 12)} step={1} value={now.columns} onChange={(columns) => set({ columns }, "columns")} />
      )}
      <Toggle label={t("Draw a frame around it")} checked={now.frame} onChange={(frame) => set({ frame })} />
      <p className="hint">{t("Drag it on the figure to move it.")}</p>
      {part.position && <button type="button" className="button small" onClick={() => set({ position: undefined })}>{t("Put it back in place")}</button>}
      <h3>{t("Texts")}</h3>
      <ul className="text-list">
        {texts.map((e) => <li key={e.id}><button type="button" onClick={() => onSelect(e.id)}><span>{e.text}</span></button></li>)}
      </ul>
      <Reset shown={Object.keys(part).length > 0} onClick={reset} />
    </>
  );
}

// --- axes -----------------------------------------------------------------------

function PanelBar({ editor: { style, change }, panel }: { editor: StyleEditor; panel: Panel }) {
  const now = { ...panel, ...style.axes, ...style.panels?.[panel.id] };
  const set = (next: AxesPart) => change({ ...style, panels: { ...style.panels, [panel.id]: { ...style.panels?.[panel.id], ...next } } });
  return (
    <>
      <Icons label={t("Grid")} value={now.grid} options={grids()} onChange={(grid) => set({ grid })} />
      <Icons label={t("Frame")} value={now.frame} options={FRAMES.map(({ value, label }) => ({ value, label: t(label), icon: <FrameIcon frame={value} /> }))} onChange={(frame) => set({ frame })} />
      <ColourButton label={t("Background")} value={now.background} onChange={(background) => set({ background })} />
    </>
  );
}

const FrameIcon = ({ frame }: { frame: string }) => (
  <svg width="24" height="18" aria-hidden="true" fill="none" stroke="currentColor">
    <path d="M3 2H21V16" strokeWidth={frame === "closed" ? 1.5 : 0.8} opacity={frame === "closed" ? 1 : 0.25} />
    <path d="M3 2V16H21" strokeWidth={frame === "none" ? 0.8 : 1.5} opacity={frame === "none" ? 0.25 : 1} />
  </svg>
);

function PanelSettings({ editor: { style, change }, preview, panel, onSelect }: { editor: StyleEditor; preview: Preview; panel: Panel; onSelect: (id: string) => void }) {
  const several = preview.panels.length > 1;
  const own = style.panels?.[panel.id] ?? {};
  const [alone, setAlone] = useState(several && Object.keys(own).length > 0);
  const part: AxesPart = alone ? own : (style.axes ?? {});
  const now = { ...panel, ...style.axes, ...own };
  const set = (next: AxesPart, merge?: string) =>
    change(alone ? { ...style, panels: { ...style.panels, [panel.id]: { ...own, ...next } } } : { ...style, axes: { ...style.axes, ...next } }, merge);
  const share = (key: "wide" | "high", label: string) => (
    <Slider
      label={label}
      unit="%"
      min={20}
      max={300}
      step={10}
      value={Math.round((own[key] ?? 1) * 100)}
      onChange={(v) => change({ ...style, panels: { ...style.panels, [panel.id]: { ...own, [key]: v === 100 ? undefined : v / 100 } } }, key)}
    />
  );
  return (
    <>
      {several && (
        <Choice
          label={t("Apply to")}
          value={alone ? "alone" : "all"}
          options={[{ value: "all", label: t("every panel") }, { value: "alone", label: t("this panel") }]}
          onChange={(v) => setAlone(v === "alone")}
        />
      )}
      <Choice label={t("Grid")} value={now.grid} options={grids()} onChange={(grid) => set({ grid })} />
      {now.grid !== "none" && (
        <>
          <Choice label={t("Grid line")} value={now.grid_line} options={translated(LINES)} onChange={(grid_line) => set({ grid_line })} />
          <ColourField label={t("Grid colour")} value={now.grid_color} onChange={(grid_color) => set({ grid_color }, "grid_color")} />
          <Slider label={t("Grid thickness")} unit="pt" min={0.1} max={2} step={0.1} value={now.grid_width} onChange={(grid_width) => set({ grid_width }, "grid_width")} />
        </>
      )}
      <Choice label={t("Frame")} value={now.frame} options={translated(FRAMES)} onChange={(frame) => set({ frame })} />
      <Choice
        label={t("Ticks")}
        value={now.ticks}
        options={[{ value: "out", label: t("Outside") }, { value: "in", label: t("Inside") }, { value: "none", label: t("None") }]}
        onChange={(ticks) => set({ ticks })}
      />
      <ColourField label={t("Axis colour")} value={now.color} onChange={(color) => set({ color }, "axis_color")} />
      <Slider label={t("Axis thickness")} unit="pt" min={0.2} max={3} step={0.1} value={now.width} onChange={(width) => set({ width }, "axis_width")} />
      <ColourField label={t("Background")} value={now.background} onChange={(background) => set({ background }, "background")} />
      {several && panel.in_grid && (
        <>
          {share("wide", t("Width of the panel"))}
          {share("high", t("Height of the panel"))}
        </>
      )}
      <Field label={t("Scales")}>
        <button type="button" className="button small" onClick={() => onSelect(`${panel.id}.x`)}>{t("x axis")}</button>
        <button type="button" className="button small" onClick={() => onSelect(`${panel.id}.y`)}>{t("y axis")}</button>
      </Field>
      <Reset
        shown={Object.keys(part).length > 0}
        onClick={() => {
          if (!alone) return change({ ...style, axes: {} });
          const { [panel.id]: _removed, ...rest } = style.panels ?? {};
          change({ ...style, panels: rest });
        }}
      />
    </>
  );
}

interface AxisProps {
  editor: StyleEditor;
  panel: Panel;
  axis: "x" | "y";
}
function useScale({ editor: { style, change }, panel, axis }: AxisProps) {
  const id = `${panel.id}.${axis}`;
  const part = style.scales?.[id] ?? {};
  return {
    part,
    now: panel[axis],
    set: (next: ScalePart, merge?: string) =>
      change({ ...style, scales: { ...style.scales, [id]: { ...part, ...next } } }, merge && `${merge} ${id}`),
    reset: () => {
      const { [id]: _removed, ...rest } = style.scales ?? {};
      change({ ...style, scales: rest });
    },
  };
}
const scaleNames = () => [
  { value: "linear" as ScaleName, label: t("Linear") },
  { value: "log" as ScaleName, label: t("Logarithmic") },
];

function AxisBar(props: AxisProps) {
  const { part, now, set } = useScale(props);
  const name = props.axis === "x" ? t("x axis") : t("y axis");
  return (
    <>
      <span className="selection-name">{capital(name)}</span>
      {props.panel.measured && now.plain && (
        <>
          <div className="limits">
            <NumberField label={t("From")} value={part.min ?? now.min} onDone={(min) => set({ min })} />
            <AlignHorizontalSpaceAround size={14} aria-hidden="true" />
            <NumberField label={t("To")} value={part.max ?? now.max} onDone={(max) => set({ max })} />
          </div>
          <Icons
            label={t("Scale")}
            value={now.scale as ScaleName}
            options={scaleNames().map(({ value, label }) => ({ value, label, icon: <ScaleIcon log={value === "log"} /> }))}
            onChange={(scale) => set({ scale })}
          />
        </>
      )}
      <Stepper label={t("Size of the numbers")} unit="pt" min={3} max={40} step={0.5} value={part.size ?? now.size} onChange={(size) => set({ size }, "size")} />
    </>
  );
}

const ScaleIcon = ({ log }: { log: boolean }) => (
  <svg width="26" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.5">
    <path d={`M2 12H24${(log ? [2, 12, 17.5, 21.5, 24] : [2, 7.5, 13, 18.5, 24]).map((x) => `M${x} 12V6`).join("")}`} />
  </svg>
);

function AxisSettings(props: AxisProps & { preview: Preview }) {
  const { part, now, set, reset } = useScale(props);
  const original = Object.keys(part.names ?? {});
  const labels = [...new Set([...original, ...now.names.filter((n) => !Object.values(part.names ?? {}).includes(n))])];
  return (
    <>
      {props.panel.measured && now.plain && (
        <>
          <Field label={t("From")}><NumberField wide label={t("From")} value={part.min ?? now.min} onDone={(min) => set({ min })} /></Field>
          <Field label={t("To")}><NumberField wide label={t("To")} value={part.max ?? now.max} onDone={(max) => set({ max })} /></Field>
          <Choice label={t("Scale")} value={now.scale as ScaleName} options={scaleNames()} onChange={(scale) => set({ scale, step: undefined })} />
          {now.scale === "linear" && (
            <Field label={t("A number every")}>
              <NumberField wide label={t("A number every")} value={part.step} placeholder={t("automatic")} onDone={(step) => set({ step: step && step > 0 ? step : undefined })} />
            </Field>
          )}
        </>
      )}
      <Toggle label={t("Reversed direction")} checked={now.reversed} onChange={(reversed) => set({ reversed })} />
      <Toggle label={t("Show the numbers")} checked={now.numbers} onChange={(numbers) => set({ numbers })} />
      <Slider label={t("Size of the numbers")} unit="pt" min={4} max={20} step={0.5} value={part.size ?? now.size} onChange={(size) => set({ size }, "size")} />
      <Slider label={t("Rotation")} unit="°" min={-90} max={90} step={5} value={part.rotation ?? now.rotation} onChange={(rotation) => set({ rotation }, "rotation")} />
      {labels.length > 0 && (
        <>
          <h3>{t("Names along the axis")}</h3>
          <ul className="renamed">
            {labels.map((label) => (
              <li key={label}>
                <Renamed
                  label={label}
                  value={part.names?.[label] ?? label}
                  onDone={(text) => {
                    const { [label]: _before, ...rest } = part.names ?? {};
                    set({ names: text && text !== label ? { ...rest, [label]: text } : rest });
                  }}
                />
              </li>
            ))}
          </ul>
        </>
      )}
      <Reset shown={Object.keys(part).length > 0} onClick={reset} />
    </>
  );
}

function Renamed({ label, value, onDone }: { label: string; value: string; onDone: (text: string) => void }) {
  const [typed, setTyped] = useState(value);
  useEffect(() => setTyped(value), [value]);
  return (
    <input
      type="text"
      aria-label={label}
      title={label}
      value={typed}
      onChange={(e) => setTyped(e.target.value)}
      onBlur={() => typed !== value && onDone(typed.trim())}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
    />
  );
}

// --- annotations ----------------------------------------------------------------

interface MarkProps {
  editor: StyleEditor;
  preview: Preview;
  mark: Mark;
  rank: number;
}
function useMark({ editor: { style, change }, mark, rank }: MarkProps) {
  return (next: Partial<Mark>, merge?: string) =>
    change({ ...style, marks: style.marks!.map((m, i) => (i === rank ? { ...mark, ...next } : m)) }, merge && `${merge} mark${rank}`);
}
const INK = "#1a1a1a";
const strokes = (kind: Mark["kind"]) => isLine(kind) || isForm(kind) || kind === "rule" || kind === "pen";
const fillable = (kind: Mark["kind"]) => isForm(kind) || kind === "band" || kind === "text";

function MarkBar(props: MarkProps & { onSelect: (id: string) => void }) {
  const { editor, preview, mark, rank, onSelect } = props;
  const set = useMark(props);
  const { kind } = mark;
  return (
    <>
      {kind === "text" && <TextArea text={mark.text ?? ""} label={t("Text")} onDone={(text) => text.trim() && set({ text })} />}
      {kind !== "band" && (
        <ColourButton label={kind === "object" ? t("Colour") : t("Line and text colour")} value={mark.color ?? (kind === "object" ? null : INK)} onChange={(color) => set({ color: color === "none" ? undefined : color }, "color")} none={kind === "object" ? t("Its own colours") : undefined} />
      )}
      {fillable(kind) && (
        <ColourButton label={t("Inside")} value={mark.fill ?? (kind === "band" ? "#eceff4" : null)} none={t("Nothing inside")} onChange={(fill) => set({ fill }, "fill")} />
      )}
      {(kind === "arrow" || kind === "line") && (
        <div className="tool-group" role="group" aria-label={t("Kind of arrow")}>
          {HEADS.map(({ value, label, look }) => (
            <ToolButton key={value} label={t(label)} on={(mark.head ?? (kind === "arrow" ? "end" : "none")) === value} onClick={() => set({ head: value })}>
              <ArrowSymbol name={look} />
            </ToolButton>
          ))}
        </div>
      )}
      {strokes(kind) && (
        <>
          <Icons label={t("Line")} value={mark.line ?? "-"} options={translated(LINES.slice(0, 3))} onChange={(line) => set({ line })} />
          <Stepper label={t("Thickness")} unit="pt" min={0.2} max={10} step={0.2} value={mark.width ?? (kind === "bracket" || kind === "rule" ? 0.8 : 1)} onChange={(width) => set({ width }, "width")} />
        </>
      )}
      {(kind === "text" || kind === "object") && (
        <Stepper label={t("Size")} unit="pt" min={3} max={400} step={kind === "text" ? 0.5 : 2} value={mark.size ?? (kind === "text" ? 7 : 20)} onChange={(size) => set({ size }, "size")} />
      )}
      {kind === "text" && (
        <ToolButton label={t("Bold")} on={mark.bold ?? false} onClick={() => set({ bold: !mark.bold || undefined })}><Bold size={15} aria-hidden="true" /></ToolButton>
      )}
      {!isSpan(mark) && (
        <IconButton
          icon={Copy}
          label={t("Copy (Ctrl+D)")}
          onClick={() => {
            const marks = editor.style.marks!;
            editor.change({ ...editor.style, marks: [...marks, movedMark(marks[rank]!, [8, 8], preview)] });
            onSelect(`mark${marks.length + 1}`);
          }}
        />
      )}
    </>
  );
}

function MarkSettings(props: MarkProps) {
  const { editor, preview, mark } = props;
  const set = useMark(props);
  const { kind } = mark;
  const figure = editor.style.figure ?? {};
  return (
    <>
      {kind === "text" && (
        <div className="text-edit">
          <TextArea text={mark.text ?? ""} label={t("Text")} onDone={(text) => text.trim() && set({ text })} />
          <p className="hint">{t("Press Enter to apply. Formulas are written between dollars, e.g. $x^2$.")}</p>
        </div>
      )}
      {kind !== "band" && (
        <ColourField label={kind === "object" ? t("Colour") : t("Line and text colour")} value={mark.color ?? (kind === "object" ? null : INK)} none={kind === "object" ? t("Its own colours") : undefined} onChange={(color) => set({ color: color === "none" ? undefined : color }, "color")} />
      )}
      {fillable(kind) && <ColourField label={t("Inside")} value={mark.fill ?? (kind === "band" ? "#eceff4" : null)} none={t("Nothing inside")} onChange={(fill) => set({ fill }, "fill")} />}
      {(strokes(kind) || kind === "text") && (
        <>
          <Choice label={t("Line")} value={mark.line ?? "-"} options={translated(LINES)} onChange={(line) => set({ line })} />
          <Slider label={kind === "text" && !mark.to ? t("Edge thickness") : t("Thickness")} unit="pt" min={kind === "text" ? 0 : 0.2} max={6} step={0.1} value={mark.width ?? (kind === "text" ? 0 : 1)} onChange={(width) => set({ width: width || undefined }, "width")} />
        </>
      )}
      {(kind === "arrow" || kind === "line" || mark.to) && (
        <Slider label={t("Bend")} unit="%" min={-100} max={100} step={5} value={Math.round((mark.bend ?? 0) * 100)} onChange={(v) => set({ bend: v ? v / 100 : undefined }, "bend")} />
      )}
      {(kind === "text" || kind === "object") && (
        <Slider label={t("Size")} unit="pt" min={kind === "text" ? 4 : 8} max={kind === "text" ? 24 : 120} step={kind === "text" ? 0.5 : 1} value={mark.size ?? (kind === "text" ? 7 : 20)} onChange={(size) => set({ size }, "size")} />
      )}
      {kind === "text" && (
        <>
          <Field label={t("Font")}>
            <FontPicker label={t("Font")} value={mark.font} otherwise={figure.fonts?.annotations ?? inheritedFont("annotations", figure, preview)} follow={t("that of the figure")} onChange={(font) => set({ font })} />
          </Field>
          <div className="toggles">
            <Toggle label={t("Bold")} checked={mark.bold ?? false} onChange={(bold) => set({ bold: bold || undefined })} />
            <Toggle label={t("Italic")} checked={mark.italic ?? false} onChange={(italic) => set({ italic: italic || undefined })} />
          </div>
          <Toggle
            label={t("With an arrow to a point")}
            checked={mark.to !== undefined}
            onChange={(on) => set({ to: on ? pointedAt(mark, preview) : undefined })}
          />
        </>
      )}
      {(kind === "box" || (kind === "text" && (mark.fill ?? "none") !== "none")) && (
        <Slider label={t("Round corners")} unit="pt" min={0} max={30} step={1} value={mark.round ?? (kind === "text" ? 2 : 0)} onChange={(round) => set({ round }, "round")} />
      )}
      {(isForm(kind) || kind === "object" || kind === "text") && <Turn value={mark.rotation ?? 0} onChange={(rotation) => set({ rotation: rotation || undefined }, "rotation")} />}
      <Slider label={t("Opacity")} unit="%" min={5} max={100} step={5} value={Math.round((mark.opacity ?? 1) * 100)} onChange={(v) => set({ opacity: v < 100 ? v / 100 : undefined }, "opacity")} />
      <Choice
        label={t("Depth")}
        value={mark.order ?? "front"}
        options={[{ value: "front", label: t("In front") }, { value: "back", label: t("Behind") }]}
        onChange={(order) => set({ order: order === "back" ? "back" : undefined })}
      />
    </>
  );
}

/** A first point below a text, which the user then drags. */
const pointedAt = (mark: Mark, preview: Preview) => movedMark(mark, [-26, 26], preview).at;

// --- whole figure ---------------------------------------------------------------

function WholeFigure({ editor: { style, change }, preview, onSelect }: { editor: StyleEditor; preview: Preview; onSelect: (id: string) => void }) {
  const part = style.figure ?? {};
  const set = (next: Partial<typeof part>, merge?: string) => change({ ...style, figure: { ...part, ...next } }, merge);
  const active = AXES_PRESETS.find((p) => JSON.stringify(p.axes) === JSON.stringify(style.axes ?? {}));
  const mm = (inches: number) => Math.round(inches * 25.4);
  const inches = (value: number | undefined) => (value && value >= 15 && value <= 1000 ? Number((value / 25.4).toFixed(3)) : undefined);
  const concealed = preview.elements.filter((e) => !e.visible && e.kind !== "handle" && !e.id.startsWith("legend1.") && !(e.kind === "text" && !e.text?.trim()));
  const show = (e: FigureElement) => {
    if (e.kind === "text") return change({ ...style, texts: { ...style.texts, [e.id]: { ...style.texts?.[e.id], visible: true } } });
    if (e.kind === "legend") return change({ ...style, legends: { ...style.legends, [e.id]: { ...style.legends?.[e.id], visible: true } } });
    const key = e.series[0];
    const scope = key && !style.elements?.[e.id]?.visible ? "series" : "elements";
    const id = scope === "series" ? key! : e.id;
    change({ ...style, [scope]: { ...style[scope], [id]: { ...style[scope]?.[id], visible: true } } });
  };
  const shownSeries = (key: string) => !style.series?.[key] || style.series[key].visible !== false;
  return (
    <>
      <Field label={t("Size in mm")}>
        <NumberField label={t("Width")} value={mm(part.width ?? preview.width)} onDone={(v) => set({ width: inches(v) })} />
        ×
        <NumberField label={t("Height")} value={mm(part.height ?? preview.height)} onDone={(v) => set({ height: inches(v) })} />
      </Field>
      {(part.width || part.height) && (
        <button type="button" className="link" onClick={() => set({ width: undefined, height: undefined })}>{t("Back to the size of the style")}</button>
      )}
      {preview.series.length > 0 && (
        <>
          <h3>{t("Series")}</h3>
          <ul className="series-rows">
            {preview.series.map((series) => {
              const member = preview.elements.find((e) => e.series[0] === series.key && e.kind !== "text" && e.kind !== "handle");
              const on = shownSeries(series.key);
              return (
                <li key={series.key} data-off={!on || undefined}>
                  <button type="button" onClick={() => member && onSelect(member.id)}>
                    <i style={{ background: style.series?.[series.key]?.color ?? series.key }} />
                    <span>{clean(seriesName(series))}</span>
                  </button>
                  <IconButton
                    icon={on ? Eye : EyeOff}
                    size={15}
                    label={on ? t("Hide") : t("Show")}
                    onClick={() => change({ ...style, series: { ...style.series, [series.key]: { ...style.series?.[series.key], visible: on ? false : undefined } } })}
                  />
                </li>
              );
            })}
          </ul>
        </>
      )}
      <h3>{t("Colours")}</h3>
      <div className="palettes">
        <button type="button" onClick={() => change(withPalette(style, preview, null))}>{t("Original")}</button>
        {PALETTES.map((palette) => (
          <button key={palette.id} type="button" onClick={() => change(withPalette(style, preview, palette))}>
            <span className="palette" aria-hidden="true">{palette.colors.slice(0, 6).map((c) => <i key={c} style={{ background: c }} />)}</span>
            {t(palette.name)}
          </button>
        ))}
      </div>
      <h3>{t("Axes")}</h3>
      <div className="presets">
        {AXES_PRESETS.map((preset) => (
          <button key={preset.id} type="button" aria-pressed={active?.id === preset.id} onClick={() => change({ ...style, axes: preset.axes })}>
            <PresetIcon preset={preset} />
            {t(preset.name)}
          </button>
        ))}
      </div>
      <h3>{t("Proportions")}</h3>
      <Slider label={t("Lines")} unit="%" min={40} max={250} step={5} value={Math.round((part.lines ?? 1) * 100)} onChange={(v) => set({ lines: v / 100 }, "lines")} />
      <Slider label={t("Text size")} unit="%" min={60} max={180} step={5} value={Math.round((part.text ?? 1) * 100)} onChange={(v) => set({ text: v / 100 }, "text")} />
      <ColourField label={t("Background")} value={part.background ?? "#ffffff"} onChange={(background) => set({ background: background === "#ffffff" ? undefined : background }, "background")} />
      <h3><CaseSensitive size={16} aria-hidden="true" /> {t("Fonts")}</h3>
      <Field label={t("All the texts")}>
        <FontPicker label={t("All the texts")} value={part.font && fontName(part.font)} otherwise={preview.font ?? kitFont} follow={t("that of the style")} onChange={(font) => set({ font })} />
      </Field>
      {FONT_ROLES.map(({ key, label }) => (
        <Field key={key} label={t(label)}>
          <FontPicker label={t(label)} value={part.fonts?.[key]} otherwise={inheritedFont(key, part, preview)} follow={part.font ? t("like the rest") : t("that of the style")} onChange={(font) => set({ fonts: withFont(part.fonts, key, font) })} />
        </Field>
      ))}
      {concealed.some((e) => e.kind === "text" || e.kind === "legend") && (
        <>
          <h3>{t("Hidden")}</h3>
          <ul className="text-list">
            {concealed.filter((e) => e.kind === "text" || e.kind === "legend").map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => show(e)}>
                  <span>{e.kind === "legend" ? t("Legend") : clean(e.text ?? "")}</span>
                  <small>{t("Show")}</small>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {Object.keys(style).length > 0 && (
        <button type="button" className="button small" onClick={() => change({})}>{t("Remove every change")}</button>
      )}
    </>
  );
}

function PresetIcon({ preset }: { preset: AxesPreset }) {
  const { grid, grid_line, frame } = preset.axes;
  const dash = grid_line === ":" ? "1.5 1.5" : undefined;
  const ruling = { stroke: "currentColor", strokeWidth: 0.7, opacity: 0.3, strokeDasharray: dash };
  return (
    <svg viewBox="0 0 60 38" aria-hidden="true">
      {(grid === "y" || grid === "xy") && [10, 18, 26].map((y) => <line key={y} x1="6" x2="56" y1={y} y2={y} {...ruling} />)}
      {grid === "xy" && [18, 31, 44].map((x) => <line key={x} x1={x} x2={x} y1="4" y2="33" {...ruling} />)}
      {frame !== "none" && <path d="M6 4V33H56" fill="none" stroke="currentColor" />}
      {frame === "closed" && <path d="M6 4H56V33" fill="none" stroke="currentColor" />}
      <path d="M9 29C22 27 30 12 53 9" fill="none" stroke="#2f6db5" strokeWidth="1.8" />
      <path d="M9 31C26 30 36 24 53 20" fill="none" stroke="#f08a3e" strokeWidth="1.8" />
    </svg>
  );
}

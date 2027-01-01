import { Redo2, Undo2, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Choice, ColorField, Field, GridIcon, LineIcon, MarkerIcon, Slider, Toggle } from "./controls";
import { FONT_ROLES, fontName, inheritedFont, KIT_FONT, withFont } from "./figureStyle";
import { FontPicker } from "./FontPicker";
import { AXES_PRESETS, COLORMAPS, PALETTES, withPalette, type AxesPreset } from "./presets";
import type {
  FigureElement,
  Fonts,
  LegendPart,
  LineStyle,
  Marker,
  Preview,
  Series,
  Style,
  StyleEditor,
  TextPart,
  TextRole,
  Trace,
} from "./style";
import { t, type TextKey } from "./i18n";
import { IconButton } from "./ui";

type Section = "figure" | "series" | "axes" | "legend" | "texts";

const SECTIONS: { id: Section; name: TextKey }[] = [
  { id: "figure", name: "Whole figure" },
  { id: "series", name: "Curves" },
  { id: "axes", name: "Axes and grid" },
  { id: "legend", name: "Legend" },
  { id: "texts", name: "Texts" },
];

const LINE_OPTIONS: { value: LineStyle; label: TextKey; icon: ReactNode }[] = [
  { value: "-", label: "Solid", icon: <LineIcon dash="" /> },
  { value: "--", label: "Dashes", icon: <LineIcon dash="6 3" /> },
  { value: ":", label: "Dots", icon: <LineIcon dash="2 2.5" /> },
  { value: "-.", label: "Dash and dot", icon: <LineIcon dash="7 2.5 2 2.5" /> },
];
const MARKER_OPTIONS = (
  [
    ["none", "No marker"],
    ["o", "Circle"],
    ["s", "Square"],
    ["^", "Triangle"],
    ["v", "Inverted triangle"],
    ["D", "Diamond"],
    ["P", "Cross"],
  ] as [Marker, TextKey][]
).map(([value, label]) => ({ value, label, icon: <MarkerIcon shape={value} /> }));

const translated = <T extends { label: TextKey }>(options: T[]) =>
  options.map((o) => ({ ...o, label: t(o.label) }));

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
const roleName = (element: FigureElement) => t(ROLES[element.role ?? "annotation"]);

/** Name of a series. Without one, it is told by its panel and its rank in it. */
function seriesName({ name, panel, rank }: Series) {
  if (!panel) return name;
  const place = name || t("Panel {panel}", { panel });
  return rank ? `${place}, ${t("series {rank}", { rank })}` : place;
}

interface Props {
  editor: StyleEditor;
  selected: string;
  onSelect: (id: string) => void;
  onClose: () => void;
}

/** Section that adjusts an element chosen on the figure. */
function sectionOf(id: string, preview: Preview | null): Section | null {
  if (id === "axes") return "axes";
  const element = preview?.elements.find((e) => e.id === id);
  if (!element) return null;
  if (element.kind === "text") return "texts";
  return element.kind === "legend" ? "legend" : "series";
}

export function StylePanel({ editor, selected, onSelect, onClose }: Props) {
  const { preview, style, change } = editor;
  const [section, setSection] = useState<Section>("figure");
  const target = sectionOf(selected, preview);
  useEffect(() => {
    if (target) setSection(target);
    // a new selection opens its section, even for the same kind of element
  }, [selected, target]);

  if (!preview) {
    return (
      <div className="style-panel">
        <p className="hint style-empty">
          {editor.error ? t("This script must produce a figure first.") : t("Preparing the figure…")}
        </p>
      </div>
    );
  }
  const common = { preview, style, change, selected, onSelect };
  return (
    <div className="style-panel">
      <header className="bar">
        <h2>{t("Adjust the figure")}</h2>
        <IconButton icon={Undo2} label={t("Undo (Ctrl+Z)")} disabled={!editor.canUndo} onClick={editor.undo} />
        <IconButton icon={Redo2} label={t("Redo (Ctrl+Shift+Z)")} disabled={!editor.canRedo} onClick={editor.redo} />
        <button
          type="button"
          className="button quiet small"
          disabled={Object.keys(style).length === 0}
          onClick={() => change({})}
        >
          {t("Reset everything")}
        </button>
        <IconButton icon={X} label={t("Close the style")} onClick={onClose} />
      </header>
      <div className="section-tabs" role="tablist" aria-label={t("Part of the figure")}>
        {SECTIONS.map(({ id, name }) => (
          <button
            key={id}
            role="tab"
            aria-selected={section === id}
            onClick={() => {
              setSection(id);
              onSelect("");
            }}
          >
            {t(name)}
          </button>
        ))}
      </div>
      <div className="style-body" role="tabpanel">
        {section === "figure" && <WholeFigure {...common} />}
        {section === "series" && <Traces {...common} />}
        {section === "axes" && <Axes {...common} />}
        {section === "legend" && <Legend {...common} />}
        {section === "texts" && <Texts {...common} />}
      </div>
      {editor.error && (
        <p className="error-text" role="alert">
          {t("This setting could not be drawn: {reason}", { reason: editor.error })}
        </p>
      )}
    </div>
  );
}

interface SectionProps {
  preview: Preview;
  style: Style;
  change: StyleEditor["change"];
  selected: string;
  onSelect: (id: string) => void;
}

function WholeFigure({ preview, style, change }: SectionProps) {
  const part = style.figure ?? {};
  const set = (next: Partial<typeof part>, merge?: string) =>
    change({ ...style, figure: { ...part, ...next } }, merge);
  const active = AXES_PRESETS.find((p) => JSON.stringify(p.axes) === JSON.stringify(style.axes ?? {}));
  return (
    <>
      <p className="hint">
        {t("Click a curve, an axis, a text or the legend to change its style. Texts and legend can be moved with the mouse.")}
      </p>
      <h3>{t("Look")}</h3>
      <div className="presets">
        {AXES_PRESETS.map((preset) => (
          <button
            key={preset.id}
            aria-pressed={active?.id === preset.id}
            onClick={() => change({ ...style, axes: preset.axes })}
          >
            <PresetIcon preset={preset} />
            {t(preset.name)}
          </button>
        ))}
      </div>
      <h3>{t("Colours")}</h3>
      <div className="palettes">
        <button onClick={() => change(withPalette(style, preview, null))}>{t("Original")}</button>
        {PALETTES.map((palette) => (
          <button key={palette.id} onClick={() => change(withPalette(style, preview, palette))}>
            <span className="palette" aria-hidden="true">
              {palette.colors.slice(0, 6).map((c) => (
                <i key={c} style={{ background: c }} />
              ))}
            </span>
            {t(palette.name)}
          </button>
        ))}
      </div>
      <h3>{t("Proportions")}</h3>
      <Slider
        label={t("Lines")}
        unit="%"
        min={40}
        max={250}
        step={5}
        value={Math.round((part.lines ?? 1) * 100)}
        onChange={(v) => set({ lines: v / 100 }, "lines")}
      />
      <Slider
        label={t("Text size")}
        unit="%"
        min={70}
        max={150}
        step={5}
        value={Math.round((part.text ?? 1) * 100)}
        onChange={(v) => set({ text: v / 100 }, "text")}
      />
      <Slider
        label={t("Height")}
        unit="mm"
        min={25}
        max={170}
        step={1}
        value={Math.round((part.height ?? preview.height) * 25.4)}
        onChange={(v) => set({ height: v / 25.4 }, "height")}
      />
      <h3>{t("Fonts")}</h3>
      <Field label={t("All the texts")}>
        <FontPicker
          label={t("All the texts")}
          value={part.font && fontName(part.font)}
          otherwise={preview.font ?? KIT_FONT}
          follow={t("that of the style")}
          onChange={(font) => set({ font })}
        />
      </Field>
      {FONT_ROLES.map(({ key, label }) => (
        <Field key={key} label={t(label)}>
          <FontPicker
            label={t(label)}
            value={part.fonts?.[key]}
            otherwise={inheritedFont(key, part, preview)}
            follow={part.font ? t("like the rest") : t("that of the style")}
            onChange={(font) => set({ fonts: withFont(part.fonts, key, font) })}
          />
        </Field>
      ))}
    </>
  );
}

function PresetIcon({ preset }: { preset: AxesPreset }) {
  const { grid, grid_line, frame } = preset.axes;
  const dash = grid_line === ":" ? "1.5 1.5" : undefined;
  const ruling = { stroke: "currentColor", strokeWidth: 0.7, opacity: 0.3, strokeDasharray: dash };
  return (
    <svg viewBox="0 0 60 38" aria-hidden="true">
      {(grid === "y" || grid === "xy") &&
        [10, 18, 26].map((y) => <line key={y} x1="6" x2="56" y1={y} y2={y} {...ruling} />)}
      {grid === "xy" &&
        [18, 31, 44].map((x) => <line key={x} x1={x} x2={x} y1="4" y2="33" {...ruling} />)}
      {frame !== "none" && <path d="M6 4V33H56" fill="none" stroke="currentColor" />}
      {frame === "closed" && <path d="M6 4H56V33" fill="none" stroke="currentColor" />}
      <path d="M9 29C22 27 30 12 53 9" fill="none" stroke="#2f6db5" strokeWidth="1.8" />
      <path d="M9 31C26 30 36 24 53 20" fill="none" stroke="#f08a3e" strokeWidth="1.8" />
    </svg>
  );
}

/** Value shared by the elements, or null if they differ. */
function shared<K extends keyof FigureElement>(elements: FigureElement[], key: K) {
  const values = new Set(elements.map((e) => e[key]).filter((v) => v !== undefined && v !== null));
  return values.size === 1 ? ([...values][0] as NonNullable<FigureElement[K]>) : null;
}

function first(elements: FigureElement[], key: "width" | "size" | "opacity") {
  return elements.map((e) => e[key]).find((v) => typeof v === "number") as number | undefined;
}

const KINDS: Partial<Record<FigureElement["kind"], TextKey>> = {
  curve: "this curve",
  points: "these points",
  band: "this band",
  bars: "these bars",
  shape: "this shape",
  handle: "this handle",
};

function Traces({ preview, style, change, selected, onSelect }: SectionProps) {
  const element = preview.elements.find((e) => e.id === selected);
  const clicked = element && element.kind !== "text" && element.kind !== "legend" ? element : null;
  const [chosen, setChosen] = useState("");
  const [alone, setAlone] = useState(false);
  useEffect(() => {
    setAlone(Boolean(selected && style.elements?.[selected]));
    if (clicked?.series[0]) setChosen(clicked.series[0]);
    // only when the selection changes, not at each edit
  }, [selected]); // eslint-disable-line react-hooks/exhaustive-deps

  const maps = preview.elements.filter((e) => e.kind === "map");
  const key = preview.series.some((s) => s.key === chosen) ? chosen : preview.series[0]?.key;
  const single = clicked && (alone || clicked.kind === "map") ? clicked : null;
  const members = single
    ? [single]
    : preview.elements.filter((e) => e.kind !== "text" && key && e.series.includes(key));
  const trace = (single ? style.elements?.[single.id] : key && style.series?.[key]) || {};

  const set = (next: Trace, merge?: string) => {
    const scope = single ? "elements" : "series";
    const id = single ? single.id : key;
    if (!id) return;
    const part = { ...style[scope], [id]: { ...trace, ...next } };
    change({ ...style, [scope]: part }, merge && `${merge} ${id}`);
  };
  const reset = () => {
    const scope = single ? "elements" : "series";
    const { [single ? single.id : (key ?? "")]: _removed, ...rest } = style[scope] ?? {};
    change({ ...style, [scope]: rest });
  };

  const lines = members.filter((e) => typeof e.width === "number");
  const markers = members.filter((e) => e.marker !== undefined);
  const marked = markers.filter((e) => e.marker !== "none");
  const bands = members.filter((e) => e.kind === "band");
  const solid = members.filter((e) => e.kind !== "band" && e.opacity !== undefined);
  const color = trace.color ?? members.find((e) => e.kind !== "handle")?.color ?? members[0]?.color;

  return (
    <>
      <ul className="series-list">
        {preview.series.map((series) => (
          <li key={series.key}>
            <button
              aria-pressed={!single && series.key === key}
              onClick={() => {
                onSelect("");
                setAlone(false);
                setChosen(series.key);
              }}
            >
              <i style={{ background: style.series?.[series.key]?.color ?? series.key }} />
              {seriesName(series)}
            </button>
          </li>
        ))}
        {maps.map((e, i) => (
          <li key={e.id}>
            <button aria-pressed={single?.id === e.id} onClick={() => onSelect(e.id)}>
              {t("Colour map")}{maps.length > 1 && ` ${i + 1}`}
            </button>
          </li>
        ))}
      </ul>
      {clicked && clicked.kind !== "map" && (
        <Choice
          label={t("Apply to")}
          value={alone ? "alone" : "series"}
          options={[
            { value: "series", label: t("the whole series") },
            { value: "alone", label: t(KINDS[clicked.kind] ?? "this element") },
          ]}
          onChange={(v) => setAlone(v === "alone")}
        />
      )}
      {single?.kind === "map" ? (
        <Field label={t("Gradient")}>
          <select
            value={trace.colormap ?? single.colormap}
            aria-label={t("Gradient")}
            onChange={(e) => set({ colormap: e.target.value })}
          >
            {[...new Set([...(single.colormap ? [single.colormap] : []), ...COLORMAPS])].map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </Field>
      ) : (
        members.length > 0 && (
          <>
            {color && (
              <ColorField label={t("Colour")} value={color} onChange={(color) => set({ color }, "color")} />
            )}
            {lines.length > 0 && (
              <>
                <Choice
                  label={t("Line")}
                  value={trace.line ?? ((shared(lines, "line") || null) as LineStyle | null)}
                  options={translated(LINE_OPTIONS)}
                  onChange={(line) => set({ line })}
                />
                <Slider
                  label={t("Thickness")}
                  unit="pt"
                  min={0.2}
                  max={5}
                  step={0.1}
                  value={trace.width ?? first(lines, "width") ?? 1}
                  onChange={(width) => set({ width }, "width")}
                />
              </>
            )}
            {markers.length > 0 && (
              <Choice
                label={t("Marker")}
                value={trace.marker ?? ((shared(markers, "marker") || null) as Marker | null)}
                options={translated(lines.length > 0 ? MARKER_OPTIONS : MARKER_OPTIONS.slice(1))}
                onChange={(marker) => set({ marker })}
              />
            )}
            {marked.length > 0 && (
              <Slider
                label={t("Marker size")}
                unit="pt"
                min={1}
                max={12}
                step={0.5}
                value={trace.size ?? first(marked, "size") ?? 4}
                onChange={(size) => set({ size }, "size")}
              />
            )}
            {solid.length > 0 && (
              <Slider
                label={t("Opacity")}
                unit="%"
                min={10}
                max={100}
                step={5}
                value={Math.round((trace.opacity ?? first(solid, "opacity") ?? 1) * 100)}
                onChange={(v) => set({ opacity: v / 100 }, "opacity")}
              />
            )}
            {bands.length > 0 && (
              <Slider
                label={t("Band opacity")}
                unit="%"
                min={5}
                max={100}
                step={5}
                value={Math.round((trace.fill ?? first(bands, "opacity") ?? 0.2) * 100)}
                onChange={(v) => set({ fill: v / 100 }, "fill")}
              />
            )}
          </>
        )
      )}
      <Reset shown={Object.keys(trace).length > 0} onClick={reset} />
    </>
  );
}

function Axes({ preview, style, change }: SectionProps) {
  if (!preview.axes) return <p className="hint">{t("This figure has no axes.")}</p>;
  const now = { ...preview.axes, ...style.axes };
  const set = (next: typeof style.axes, merge?: string) =>
    change({ ...style, axes: { ...style.axes, ...next } }, merge);
  return (
    <>
      <Choice
        label={t("Grid")}
        value={now.grid}
        options={[
          { value: "none", label: t("None"), icon: <GridIcon lines="" /> },
          { value: "y", label: t("Horizontal"), icon: <GridIcon lines="y" /> },
          { value: "x", label: t("Vertical"), icon: <GridIcon lines="x" /> },
          { value: "xy", label: t("Both"), icon: <GridIcon lines="xy" /> },
        ]}
        onChange={(grid) => set({ grid })}
      />
      {now.grid !== "none" && (
        <>
          <Choice
            label={t("Grid line")}
            value={now.grid_line}
            options={translated(LINE_OPTIONS)}
            onChange={(grid_line) => set({ grid_line })}
          />
          <GreySlider
            label={t("Grid grey")}
            value={now.grid_color}
            onChange={(grid_color) => set({ grid_color }, "gris-grid")}
          />
          <Slider
            label={t("Grid thickness")}
            unit="pt"
            min={0.1}
            max={2}
            step={0.1}
            value={now.grid_width}
            onChange={(grid_width) => set({ grid_width }, "ep-grid")}
          />
        </>
      )}
      <Choice
        label={t("Frame")}
        value={now.frame}
        options={[
          { value: "open", label: t("Open") },
          { value: "closed", label: t("Closed") },
          { value: "none", label: t("No frame") },
        ]}
        onChange={(frame) => set({ frame })}
      />
      <Choice
        label={t("Ticks")}
        value={now.ticks}
        options={[
          { value: "out", label: t("Outside") },
          { value: "in", label: t("Inside") },
          { value: "none", label: t("None") },
        ]}
        onChange={(ticks) => set({ ticks })}
      />
      <GreySlider
        label={t("Axis grey")}
        value={now.color}
        onChange={(color) => set({ color }, "gris-axes")}
      />
      <Slider
        label={t("Axis thickness")}
        unit="pt"
        min={0.2}
        max={3}
        step={0.1}
        value={now.width}
        onChange={(width) => set({ width }, "ep-axes")}
      />
      <Reset
        shown={Object.keys(style.axes ?? {}).length > 0}
        onClick={() => change({ ...style, axes: {} })}
      />
    </>
  );
}

/** From black (100%) to almost white (5%). */
function GreySlider(props: { label: string; value: string; onChange: (hex: string) => void }) {
  const channels = [1, 3, 5].map((i) => parseInt(props.value.slice(i, i + 2), 16));
  const level = channels.reduce((a, b) => a + b, 0) / 3;
  return (
    <Slider
      label={props.label}
      unit="%"
      min={5}
      max={100}
      step={5}
      value={Math.round(((255 - level) / 255) * 100)}
      onChange={(v) => {
        const grey = Math.round(255 - (v / 100) * 255).toString(16).padStart(2, "0");
        props.onChange(`#${grey}${grey}${grey}`);
      }}
    />
  );
}

function Legend({ preview, style, change, selected, onSelect }: SectionProps) {
  const described = preview.legends.find((l) => l.id === selected) ?? preview.legends[0];
  if (!described) return <p className="hint">{t("This figure has no legend.")}</p>;
  const { id } = described;
  const part = style.legends?.[id] ?? {};
  const now = { ...described, ...part };
  const set = (next: LegendPart, merge?: string) =>
    change(
      { ...style, legends: { ...style.legends, [id]: { ...part, ...next } } },
      merge && `${merge} ${id}`,
    );
  const names = (legend: string) =>
    preview.elements
      .filter((e) => e.id.startsWith(`${legend}.text`))
      .slice(0, 2)
      .map((e) => e.text)
      .join(", ");
  return (
    <>
      {preview.legends.length > 1 && (
        <ul className="series-list">
          {preview.legends.map((l) => (
            <li key={l.id}>
              <button aria-pressed={l.id === id} onClick={() => onSelect(l.id)}>
                {names(l.id)}…
              </button>
            </li>
          ))}
        </ul>
      )}
      <Toggle label={t("Show the legend")} checked={now.visible} onChange={(visible) => set({ visible })} />
      {now.visible && (
        <>
          <Toggle label={t("Draw a frame around it")} checked={now.frame} onChange={(frame) => set({ frame })} />
          {described.entries > 1 && (
            <Slider
              label={t("Columns")}
              min={1}
              max={Math.min(described.entries, 12)}
              step={1}
              value={now.columns}
              onChange={(columns) => set({ columns }, "columns")}
            />
          )}
          <p className="hint">{t("Drag it on the figure to move it.")}</p>
          {part.position && (
            <button type="button" className="button small" onClick={() => set({ position: undefined })}>{t("Put it back in place")}</button>
          )}
        </>
      )}
      <Reset
        shown={Object.keys(part).length > 0}
        onClick={() => {
          const { [id]: _removed, ...rest } = style.legends ?? {};
          change({ ...style, legends: rest });
        }}
      />
    </>
  );
}

function Texts({ preview, style, change, selected, onSelect }: SectionProps) {
  const texts = preview.elements.filter((e) => e.kind === "text");
  const element = texts.find((e) => e.id === selected);
  if (!element) {
    return (
      <>
        <p className="hint">{t("Click a text of the figure, or choose it here.")}</p>
        <ul className="text-list">
          {texts.map((e) => (
            <li key={e.id}>
              <button onClick={() => onSelect(e.id)}>
                <span>{e.text}</span>
                <small>{roleName(e)}</small>
              </button>
            </li>
          ))}
        </ul>
      </>
    );
  }
  return <TextEditor key={element.id} {...{ element, preview, style, change, onSelect }} />;
}

interface TextEditorProps {
  element: FigureElement;
  preview: Preview;
  style: Style;
  change: StyleEditor["change"];
  onSelect: (id: string) => void;
}

function TextEditor({ element, preview, style, change, onSelect }: TextEditorProps) {
  const part = style.texts?.[element.id] ?? {};
  const [typed, setTyped] = useState(element.text ?? "");
  const stored = part.text ?? element.text ?? "";
  useEffect(() => setTyped(stored), [stored]);
  const set = (next: TextPart, merge?: string) =>
    change(
      { ...style, texts: { ...style.texts, [element.id]: { ...part, ...next } } },
      merge && `${merge} ${element.id}`,
    );
  const commit = () => {
    if (typed.trim() && typed !== stored) set({ text: typed });
    else setTyped(stored);
  };
  const inLegend = element.id.startsWith("legend");
  const kind = FONT_OF[element.role ?? "annotation"];
  const figure = style.figure ?? {};
  return (
    <>
      <button className="link" onClick={() => onSelect("")}>
        {t("All texts")}
      </button>
      <label className="text-edit">
        {roleName(element)}
        <textarea
          rows={2}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              commit();
            }
          }}
        />
      </label>
      <p className="hint">{t("Press Enter to apply. Formulas are written between dollars, e.g. $x^2$.")}</p>
      <Slider
        label={t("Size")}
        unit="pt"
        min={4}
        max={16}
        step={0.5}
        value={part.size ?? element.size ?? 8}
        onChange={(size) => set({ size }, "size")}
      />
      <Field label={t("Font")}>
        <FontPicker
          label={t("Font")}
          value={part.font}
          otherwise={figure.fonts?.[kind] ?? inheritedFont(kind, figure, preview)}
          follow={t("that of the figure")}
          onChange={(font) => set({ font })}
        />
      </Field>
      <div className="toggles">
        <Toggle
          label={t("Bold")}
          checked={part.bold ?? element.bold ?? false}
          onChange={(bold) => set({ bold })}
        />
        <Toggle
          label={t("Italic")}
          checked={part.italic ?? element.italic ?? false}
          onChange={(italic) => set({ italic })}
        />
      </div>
      <ColorField
        label={t("Colour")}
        value={part.color ?? element.color ?? "#1a1a1a"}
        onChange={(color) => set({ color }, "color")}
      />
      {!inLegend && <p className="hint">{t("Drag it on the figure to move it. ")}</p>}
      {part.offset && (
        <button type="button" className="button small" onClick={() => set({ offset: undefined })}>{t("Put it back in place")}</button>
      )}
      <Reset
        shown={Object.keys(part).length > 0}
        onClick={() => {
          const { [element.id]: _removed, ...rest } = style.texts ?? {};
          change({ ...style, texts: rest });
        }}
      />
    </>
  );
}

function Reset({ shown, onClick }: { shown: boolean; onClick: () => void }) {
  if (!shown) return null;
  return (
    <button className="button quiet small reset" onClick={onClick}>
      {t("Reset")}
    </button>
  );
}

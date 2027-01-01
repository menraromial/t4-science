import { Plus, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api, message } from "./api";
import { Choice, ColorField, Field, GridIcon, LineIcon, Slider, Toggle } from "./controls";
import {
  copyOf,
  FONT_ROLES,
  fullLook,
  grouped,
  KIT_FONT,
  styleName,
  toInches,
  toMm,
  withFont,
  type FigureStyleDraft,
  type Look,
} from "./figureStyle";
import { FontPicker } from "./FontPicker";
import { StyleSample } from "./StyleSample";
import { formatDay, t, withUnit, type TextKey } from "./i18n";
import { PALETTES } from "./presets";
import { useShared } from "./shared";
import type { LineStyle } from "./style";
import { Modal } from "./ui";

const MAX_COLORS = 24;
const GRID_LINES: { value: LineStyle; label: TextKey; icon: ReactNode }[] = [
  { value: "-", label: "Solid", icon: <LineIcon dash="" /> },
  { value: "--", label: "Dashes", icon: <LineIcon dash="6 3" /> },
  { value: ":", label: "Dots", icon: <LineIcon dash="2 2.5" /> },
];

interface Props {
  /** Identifier of the style to change. Missing for a new one. */
  id?: string;
  /** What a new style starts from, when it is already known. */
  initial?: FigureStyleDraft;
  onDone: (id: string) => void;
  onCancel: () => void;
  onDelete?: () => void;
}

export function FigureStyleForm({ id, initial, onDone, onCancel, onDelete }: Props) {
  const { state, reload } = useShared();
  const styles = state.templates;
  const [draft, setDraft] = useState<FigureStyleDraft>(() => {
    if (initial) return initial;
    const saved = id ? styles[id] : styles.article;
    return copyOf(saved ?? Object.values(styles)[0]!, id ? saved?.name : "");
  });
  const [color, setColor] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const look = fullLook(draft);
  const set = (changes: Partial<FigureStyleDraft>) => setDraft((before) => ({ ...before, ...changes }));
  const setLook = (changes: Look) => setDraft((before) => ({ ...before, look: { ...before.look, ...changes } }));
  const setColors = (colors: string[], selected: number) => {
    setLook({ colors });
    setColor(Math.max(0, Math.min(selected, colors.length - 1)));
  };
  const chosen = look.colors[color] ?? look.colors[0]!;

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const saved = await (id ? api.changeStyle(id, draft) : api.addStyle(draft));
      await reload();
      onDone(saved.id);
    } catch (e) {
      setError(message(e));
      setSaving(false);
    }
  };

  return (
    <form
      className="form style-form"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <StyleSample draft={draft} />
      <div className="two">
        <label className="form-row">
          <h3>{t("Name")}</h3>
          <input
            data-first={id ? undefined : true}
            maxLength={80}
            value={draft.name}
            placeholder={t("e.g. My thesis, Our lab")}
            onChange={(e) => set({ name: e.target.value })}
          />
        </label>
        {!id && !initial && (
          <label className="form-row">
            <h3>{t("Start from")}</h3>
            <select
              defaultValue="article"
              onChange={(e) => {
                const from = styles[e.target.value];
                if (from) setDraft((before) => ({ ...copyOf(from, before.name), notes: before.notes || from.notes }));
              }}
            >
              {grouped(styles).map(({ title, styles: members }) => (
                <optgroup key={title} label={t(title)}>
                  {members.map(([key, style]) => (
                    <option key={key} value={key}>
                      {styleName(key, style.name)}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
        )}
      </div>
      <label className="form-row">
        <h3>{t("In your own words")}</h3>
        <p className="hint">{t("What you want and no setting below can say. The agent follows it for each figure of this style.")}</p>
        <textarea
          rows={5}
          maxLength={4000}
          value={draft.notes}
          placeholder={t("e.g. one message per figure; names written next to the curves, without a legend; our method in blue, the others in grey")}
          onChange={(e) => set({ notes: e.target.value })}
        />
      </label>

      {draft.sources && draft.sources.length > 0 && (
        <div className="form-row">
          <h3>{t("What it comes from")}</h3>
          {draft.read_on && <p className="hint">{t("Read on {date}.", { date: formatDay(draft.read_on) })}</p>}
          <ul className="sources">
            {draft.sources.map((source) => (
              <li key={source}>
                {/^https?:/.test(source) ? (
                  <a href={source} target="_blank" rel="noreferrer">
                    {source}
                  </a>
                ) : (
                  source
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      <fieldset>
        <legend>{t("Colours of the series")}</legend>
        <div className="chips">
          {PALETTES.map((palette) => (
            <button key={palette.id} type="button" className="chip" onClick={() => setColors(palette.colors, 0)}>
              <span className="palette" aria-hidden="true">
                {palette.colors.slice(0, 5).map((c) => (
                  <i key={c} style={{ background: c }} />
                ))}
              </span>
              {t(palette.name)}
            </button>
          ))}
        </div>
        <div className="swatches series-colors">
          {look.colors.map((c, i) => (
            <button
              key={i}
              type="button"
              className="swatch"
              style={{ background: c }}
              aria-label={t("Colour {n}", { n: i + 1 })}
              aria-pressed={i === color}
              onClick={() => setColor(i)}
            />
          ))}
          {look.colors.length < MAX_COLORS && (
            <button
              type="button"
              className="swatch plain"
              aria-label={t("Add a colour")}
              title={t("Add a colour")}
              onClick={() => setColors([...look.colors, "#2f6db5"], look.colors.length)}
            >
              <Plus size={14} aria-hidden="true" />
            </button>
          )}
          {look.colors.length > 1 && (
            <button
              type="button"
              className="swatch plain"
              aria-label={t("Remove this colour")}
              title={t("Remove this colour")}
              onClick={() => setColors(look.colors.filter((_, i) => i !== color), color - 1)}
            >
              <X size={14} aria-hidden="true" />
            </button>
          )}
        </div>
        <ColorField
          label={t("Colour {n}", { n: color + 1 })}
          value={chosen}
          onChange={(value) => setLook({ colors: look.colors.map((c, i) => (i === color ? value : c)) })}
        />
      </fieldset>

      <fieldset>
        <legend>{t("Text and lines")}</legend>
        <Field label={t("Font")}>
          <FontPicker
            label={t("Font")}
            value={draft.look.font}
            otherwise={KIT_FONT}
            follow={t("recommended")}
            onChange={(font) => setLook({ font })}
          />
        </Field>
        <details className="more-fonts" open={Object.keys(look.fonts).length > 0 || undefined}>
          <summary>{t("Another font for some texts")}</summary>
          {FONT_ROLES.map(({ key, label }) => (
            <Field key={key} label={t(label)}>
              <FontPicker
                label={t(label)}
                value={look.fonts[key]}
                otherwise={look.font}
                follow={t("like the rest")}
                onChange={(font) => setLook({ fonts: withFont(draft.look.fonts, key, font) })}
              />
            </Field>
          ))}
        </details>
        <Slider label={t("Text size")} unit="pt" min={5} max={20} step={0.5} value={draft.size} onChange={(size) => set({ size })} />
        <Slider label={t("Lines")} unit="pt" min={0.4} max={4} step={0.1} value={look.line_width} onChange={(v) => setLook({ line_width: v })} />
        <Slider label={t("Markers")} unit="pt" min={1} max={12} step={0.5} value={look.marker_size} onChange={(v) => setLook({ marker_size: v })} />
      </fieldset>

      <fieldset>
        <legend>{t("Axes and grid")}</legend>
        <Choice
          label={t("Frame")}
          value={look.frame}
          options={[
            { value: "open", label: t("Open") },
            { value: "closed", label: t("Closed") },
            { value: "none", label: t("No frame") },
          ]}
          onChange={(frame) => setLook({ frame })}
        />
        <Choice
          label={t("Ticks")}
          value={look.ticks}
          options={[
            { value: "out", label: t("Outside") },
            { value: "in", label: t("Inside") },
            { value: "none", label: t("None") },
          ]}
          onChange={(ticks) => setLook({ ticks })}
        />
        <Slider label={t("Axes")} unit="pt" min={0.2} max={2.5} step={0.1} value={look.axis_width} onChange={(v) => setLook({ axis_width: v })} />
        <Choice
          label={t("Grid")}
          value={look.grid}
          options={[
            { value: "none", label: t("No grid"), icon: <GridIcon lines="" /> },
            { value: "y", label: t("Horizontal lines"), icon: <GridIcon lines="y" /> },
            { value: "x", label: t("Vertical lines"), icon: <GridIcon lines="x" /> },
            { value: "xy", label: t("Full grid"), icon: <GridIcon lines="xy" /> },
          ]}
          onChange={(grid) => setLook({ grid })}
        />
        {look.grid !== "none" && (
          <>
            <Choice
              label={t("Grid line")}
              value={look.grid_line}
              options={GRID_LINES.map((o) => ({ ...o, label: t(o.label) }))}
              onChange={(grid_line) => setLook({ grid_line })}
            />
            <PlainColor label={t("Grid colour")} value={look.grid_color} onChange={(grid_color) => setLook({ grid_color })} />
          </>
        )}
        <PlainColor label={t("Texts and axes")} value={look.ink} onChange={(ink) => setLook({ ink })} />
        <PlainColor label={t("Background")} value={look.background} onChange={(background) => setLook({ background })} />
        <Toggle label={t("Box around the legend")} checked={look.legend_frame} onChange={(legend_frame) => setLook({ legend_frame })} />
      </fieldset>

      <fieldset>
        <legend>{t("Size")}</legend>
        <p className="hint">{t("Leave a field empty when there is no such limit.")}</p>
        <Measure
          label={t("Full width")}
          required
          value={toMm(draft.widths_in.full)}
          onChange={(v) => v && set({ widths_in: { ...draft.widths_in, full: toInches(v) } })}
        />
        <Measure
          label={t("One column")}
          value={draft.widths_in.column && toMm(draft.widths_in.column)}
          onChange={(v) => set({ widths_in: { full: draft.widths_in.full, ...(v && { column: toInches(v) }) } })}
        />
        <Measure
          label={t("Greatest height")}
          value={draft.max_height_in && toMm(draft.max_height_in)}
          onChange={(v) => set({ max_height_in: v && toInches(v) })}
        />
        <Measure
          label={t("Smallest text")}
          unit="pt"
          min={3}
          value={draft.text_pt?.[0]}
          onChange={(v) => set({ text_pt: limits(v, draft.text_pt?.[1]) })}
        />
        <Measure
          label={t("Largest text")}
          unit="pt"
          min={3}
          value={draft.text_pt?.[1]}
          onChange={(v) => set({ text_pt: limits(draft.text_pt?.[0], v) })}
        />
      </fieldset>

      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <div className="dialog-foot">
        {onDelete && (
          <button type="button" className="button danger" onClick={onDelete}>
            {t("Delete")}
          </button>
        )}
        <span className="space" />
        <button type="button" className="button" onClick={onCancel}>
          {t("Cancel")}
        </button>
        <button className="button primary" disabled={!draft.name.trim() || saving}>
          {id ? t("Save") : t("Create the style")}
        </button>
      </div>
    </form>
  );
}

const SMALLEST = 3;
const LARGEST = 60;
/** Both limits, or none. One alone leaves the other side free. */
function limits(low?: number, high?: number): [number, number] | undefined {
  const given = [low === SMALLEST ? undefined : low, high === LARGEST ? undefined : high];
  return given[0] || given[1] ? [low ?? SMALLEST, high ?? LARGEST] : undefined;
}

interface MeasureProps {
  label: string;
  value?: number;
  unit?: string;
  min?: number;
  required?: boolean;
  onChange: (value: number | undefined) => void;
}

/** Number that can be missing. It is given once the field is left or confirmed. */
function Measure({ label, value, unit = "mm", min = 21, required, onChange }: MeasureProps) {
  const free = unit === "pt" && (value === SMALLEST || value === LARGEST);
  const shown = value === undefined || free ? "" : String(value);
  const [typed, setTyped] = useState(shown);
  useEffect(() => setTyped(shown), [shown]);
  const give = () => {
    const number = Number(typed.replace(",", "."));
    if (!typed.trim() || !number) {
      if (required) setTyped(shown);
      else if (shown) onChange(undefined);
    } else if (typed !== shown) onChange(Math.min(unit === "pt" ? LARGEST : 1000, Math.max(min, number)));
  };
  return (
    <Field label={label}>
      <input
        className="measure"
        aria-label={label}
        inputMode="decimal"
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        onBlur={give}
        onKeyDown={(e) => e.key === "Enter" && give()}
      />
      <span className="muted">{withUnit(unit).trim()}</span>
    </Field>
  );
}

function PlainColor({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <Field label={label}>
      <input type="color" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} />
    </Field>
  );
}

/** The form in a window of its own, over a figure. */
export function FigureStyleDialog({ title, ...form }: Props & { title: string }) {
  return (
    <Modal title={title} className="figure-style" onClose={form.onCancel}>
      <div className="dialog-body">
        <FigureStyleForm {...form} />
      </div>
    </Modal>
  );
}

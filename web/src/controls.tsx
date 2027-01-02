import type { ReactNode } from "react";
import { formatNumber, withUnit } from "./i18n";
import { SWATCHES } from "./presets";

interface FieldProps {
  label: string;
  children: ReactNode;
}

/** Setting: name on the left, control on the right. */
export function Field({ label, children }: FieldProps) {
  return (
    <div className="field" role="group" aria-label={label}>
      <span>{label}</span>
      <div>{children}</div>
    </div>
  );
}

interface SliderProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit?: string;
  onChange: (value: number) => void;
}

export function Slider({ label, value, min, max, step, unit = "", onChange }: SliderProps) {
  const shown = formatNumber(Number(value.toFixed(step < 1 ? 1 : 0)));
  return (
    <Field label={label}>
      <input
        type="range"
        aria-label={label}
        min={min}
        max={Math.max(max, value)}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <output>
        {shown}
        {unit && withUnit(unit)}
      </output>
    </Field>
  );
}

interface ChoiceProps<T extends string> {
  label: string;
  value: T | null;
  options: { value: T; label: string; icon?: ReactNode }[];
  onChange: (value: T) => void;
}

export function Choice<T extends string>({ label, value, options, onChange }: ChoiceProps<T>) {
  return (
    <Field label={label}>
      <div className="segmented">
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            aria-pressed={value === o.value}
            aria-label={o.icon ? o.label : undefined}
            title={o.icon ? o.label : undefined}
            onClick={() => onChange(o.value)}
          >
            {o.icon ?? o.label}
          </button>
        ))}
      </div>
    </Field>
  );
}

interface ColorProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
}

export function ColorField({ label, value, onChange }: ColorProps) {
  return (
    <div className="color-field" role="group" aria-label={label}>
      <label>
        {label}
        <input type="color" value={value} onChange={(e) => onChange(e.target.value)} />
      </label>
      <div className="swatches">
        {SWATCHES.map((color) => (
          <button
            key={color}
            type="button"
            className="swatch"
            style={{ background: color }}
            aria-label={`${label} ${color}`}
            aria-pressed={value === color}
            onClick={() => onChange(color)}
          />
        ))}
      </div>
    </div>
  );
}

export function Toggle(props: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="check">
      <input
        type="checkbox"
        checked={props.checked}
        onChange={(e) => props.onChange(e.target.checked)}
      />
      {props.label}
    </label>
  );
}

/** Line drawn in a button. */
export function LineIcon({ dash }: { dash: string }) {
  return (
    <svg width="26" height="12" aria-hidden="true">
      <line x1="1" x2="25" y1="6" y2="6" stroke="currentColor" strokeWidth="2" strokeDasharray={dash} />
    </svg>
  );
}

const SHAPES: Record<string, string> = {
  o: "M6 2a4 4 0 1 0 0.01 0z",
  s: "M2.5 2.5h7v7h-7z",
  "^": "M6 2l4.5 8h-9z",
  v: "M6 10l4.5-8h-9z",
  D: "M6 1l5 5-5 5-5-5z",
  P: "M4 1h4v3h3v4h-3v3h-4v-3h-3v-4h3z",
  X: "M3.2 1L6 3.8 8.8 1 11 3.2 8.2 6 11 8.8 8.8 11 6 8.2 3.2 11 1 8.8 3.8 6 1 3.200z",
  "*": "M6 .8l1.5 3.4 3.7.4-2.8 2.5.8 3.600L6 8.800l-3.2 1.9.8-3.600L.8 4.600l3.7-.4z",
  none: "",
};

export function MarkerIcon({ shape }: { shape: string }) {
  return (
    <svg width="12" height="12" aria-hidden="true">
      {SHAPES[shape] ? (
        <path d={SHAPES[shape]} fill="currentColor" />
      ) : (
        <line x1="1" x2="11" y1="6" y2="6" stroke="currentColor" strokeWidth="1.5" />
      )}
    </svg>
  );
}

export function GridIcon({ lines }: { lines: string }) {
  return (
    <svg width="26" height="18" aria-hidden="true" stroke="currentColor">
      <path d="M3 1V16H25" fill="none" strokeWidth="1.5" />
      {lines.includes("y") && <path d="M3 4H25M3 10H25" opacity="0.6" />}
      {lines.includes("x") && <path d="M10 1V16M18 1V16" opacity="0.6" />}
    </svg>
  );
}

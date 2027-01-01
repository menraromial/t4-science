import { fullLook, type FigureStyleDraft } from "./figureStyle";
import { t } from "./i18n";
import type { Fonts } from "./style";

const X = Array.from({ length: 9 }, (_, i) => i / 8);
const CURVES = [
  (x: number) => 0.14 + 0.78 * Math.sqrt(x),
  (x: number) => 0.1 + 0.62 * x ** 0.8,
  (x: number) => 0.3 + 0.22 * Math.sin(2.6 * x),
  (x: number) => 0.06 + 0.3 * x ** 2,
  (x: number) => 0.9 - 0.3 * x,
];
const NAMES = ["A", "B", "C", "D", "E"];
const DASHES: Record<string, string> = { "-": "", "--": "3.7 1.6", ":": "1 1.65", "-.": "6.4 1.6 1 1.6" };
const TICKS = [0, 0.25, 0.5, 0.75, 1];

/** Made-up curves with a style, in points: what is thin or small here is so on paper. */
export function StyleSample({ draft }: { draft: FigureStyleDraft }) {
  const look = fullLook(draft);
  const size = draft.size;
  const width = draft.widths_in.full * 72;
  const height = Math.max(width * 0.42, size * 13);
  const small = size - 0.5;
  const left = size * 3.4;
  const top = size * 2.2;
  const right = width - size;
  const bottom = height - size * 3.1;
  const px = (x: number) => left + x * (right - left);
  const py = (y: number) => bottom - y * (bottom - top);
  const colors = look.colors.slice(0, CURVES.length);
  const tick = look.ticks === "none" ? 0 : look.ticks === "in" ? -2.5 : 2.5;
  const labelGap = Math.max(tick, 0) + 1.5;
  const step = size * 3.6;
  const legend = right - colors.length * step + size * 0.9;
  const frame =
    look.frame === "closed"
      ? `M${left} ${top}H${right}V${bottom}H${left}Z`
      : look.frame === "open"
        ? `M${left} ${top}V${bottom}H${right}`
        : "";
  const text = (role: keyof Fonts) => ({
    fontFamily: `"${look.fonts[role] ?? look.font}", sans-serif`,
    fill: look.ink,
  });
  const line = { stroke: look.ink, strokeWidth: look.axis_width, fill: "none" };
  return (
    <figure className="style-sample">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={t("Sample of the style")}>
        <rect x={left} y={top} width={right - left} height={bottom - top} fill={look.background} />
        <g stroke={look.grid_color} strokeWidth={0.5} strokeDasharray={DASHES[look.grid_line]}>
          {look.grid.includes("y") && TICKS.map((v) => <path key={v} d={`M${left} ${py(v)}H${right}`} />)}
          {look.grid.includes("x") && TICKS.map((v) => <path key={v} d={`M${px(v)} ${top}V${bottom}`} />)}
        </g>
        {colors.map((color, i) => {
          const points = X.map((x) => [px(0.02 + 0.96 * x), py(CURVES[i]!(x))] as const);
          return (
            <g key={i} fill={color}>
              <polyline points={points.join(" ")} fill="none" stroke={color} strokeWidth={look.line_width} strokeLinejoin="round" />
              {points.map(([x, y]) => (
                <circle key={x} cx={x} cy={y} r={look.marker_size / 2} />
              ))}
            </g>
          );
        })}
        <path d={frame} {...line} />
        {TICKS.map((v) => (
          <g key={v} {...text("ticks")} fontSize={small}>
            {tick !== 0 && <path d={`M${px(v)} ${bottom}v${tick}M${left} ${py(v)}h${-tick}`} {...line} />}
            <text x={px(v)} y={bottom + labelGap + small * 0.85} textAnchor="middle">
              {v * 400}
            </text>
            <text x={left - labelGap} y={py(v) + small * 0.35} textAnchor="end">
              {v * 100}
            </text>
          </g>
        ))}
        <text x={left} y={size * 1.25} {...text("title")} fontSize={size}>
          {t("Title")}
        </text>
        <text x={px(0.4)} y={py(0.9)} {...text("annotations")} fontSize={small}>
          {t("annotation")}
        </text>
        <g {...text("labels")} fontSize={size}>
          <text x={(left + right) / 2} y={height - size * 0.45} textAnchor="middle">
            {t("Power (W)")}
          </text>
          <text transform={`translate(${size} ${(top + bottom) / 2}) rotate(-90)`} textAnchor="middle">
            {t("Speed (%)")}
          </text>
        </g>
        {look.legend_frame && (
          <rect x={legend - size * 0.5} y={size * 0.2} width={colors.length * step} height={size * 1.4} rx={2} fill="#fff" stroke="#cccccc" strokeWidth={0.8} />
        )}
        {colors.map((color, i) => (
          <g key={i} {...text("legend")} fontSize={small}>
            <path d={`M${legend + i * step} ${size * 0.9}h${size * 1.5}`} stroke={color} strokeWidth={look.line_width} />
            <circle cx={legend + i * step + size * 0.75} cy={size * 0.9} r={look.marker_size / 2} fill={color} />
            <text x={legend + i * step + size * 1.9} y={size * 0.9 + small * 0.35}>
              {NAMES[i]}
            </text>
          </g>
        ))}
      </svg>
    </figure>
  );
}

import type { ReactNode } from "react";
import type { CONNECTORS, LINES, LOOKS } from "./diagram";
import type { FormName } from "./plot";

/** What a form, an arrow or a route looks like: the buttons of the editor show it instead of its name. */
const Symbol = ({ width = 28, height = 20, children }: { width?: number; height?: number; children: ReactNode }) => (
  <svg
    className="symbol"
    width={width}
    height={height}
    viewBox={`0 0 ${width} ${height}`}
    fill="none"
    stroke="currentColor"
    strokeWidth="1.5"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {children}
  </svg>
);

const SHAPES: Record<(typeof LOOKS)[number], ReactNode> = {
  block: <rect x="3" y="3.5" width="22" height="13" rx="4" />,
  box: <rect x="3" y="3.5" width="22" height="13" />,
  flat: <rect x="3" y="3.5" width="22" height="13" rx="4" fill="currentColor" fillOpacity="0.22" stroke="none" />,
  "strong block": <rect x="3" y="3.5" width="22" height="13" rx="4" fill="currentColor" />,
  decision: <path d="M14 2l11.5 8L14 18 2.5 10z" />,
  database: <path d="M6 5v10c0 1.7 3.6 3 8 3s8-1.3 8-3V5M6 5c0 1.7 3.6 3 8 3s8-1.3 8-3-3.6-3-8-3-8 1.3-8 3z" />,
  chip: <rect x="7.5" y="6" width="13" height="8" rx="2.5" />,
  state: <circle cx="14" cy="10" r="7.5" />,
};
const HEAD = "M26.5 5.5L32 10l-5.5 4.5";
const ARROWS: Record<(typeof LINES)[number], ReactNode> = {
  flow: <path d={`M3 10h28${HEAD}`} />,
  "dashed flow": (
    <>
      <path d="M3 10h27" strokeDasharray="4.5 4" />
      <path d={HEAD} />
    </>
  ),
  "two-way flow": <path d={`M4 10h28M9.5 5.5L4 10l5.5 4.5${HEAD}`} />,
  "thick flow": (
    <>
      <path d="M3.5 10h20" strokeWidth="3.5" />
      <path d="M23 3.8L33 10l-10 6.2z" fill="currentColor" strokeWidth="1" />
    </>
  ),
  link: <path d="M3 10h30" />,
};
const WAYS: Record<(typeof CONNECTORS)[number], ReactNode> = {
  "--": <path d="M4 17L30 4M24 3.5L30.5 3.7 27.5 9.5" />,
  "-|": <path d="M4 4h21.5a3 3 0 013 3v10M24.5 13l4 4.5 4-4.5" />,
  "|-": <path d="M6 3v10.5a3 3 0 003 3h23M27.5 12.5l4.5 4-4.5 3.5" />,
};

const FORMS: Record<FormName, ReactNode> = {
  text: <path d="M8 4h12M14 4v12.5M11.5 16.5h5" />,
  arrow: <path d="M4 16L23 4.5M16.5 4L23.4 4.3 20.4 10.4" />,
  "two-way arrow": <path d="M3 10h22M7.5 5.5L3 10l4.5 4.5M20.5 5.5L25 10l-4.5 4.5" />,
  line: <path d="M4 16L24 4" />,
  bracket: <path d="M4 14V8h20v6" />,
  box: <rect x="4" y="4" width="20" height="12" rx="1.5" />,
  ellipse: <ellipse cx="14" cy="10" rx="10.5" ry="6.5" />,
  triangle: <path d="M14 3l9 13.5H5z" />,
  diamond: <path d="M14 2l10 8-10 8L4 10z" />,
  hexagon: <path d="M9 3h10l5 7-5 7H9l-5-7z" />,
  star: <path d="M14 2l2.5 5.5 6 .6-4.5 4 1.3 5.9L14 15l-5.3 3L10 12.100l-4.5-4 6-.6z" />,
  band: (
    <>
      <path d="M4 17.5h20" />
      <path d="M9 2.5h9v15H9z" fill="currentColor" fillOpacity="0.25" stroke="none" />
    </>
  ),
  "rule x": (
    <>
      <path d="M4 17.5h20" />
      <path d="M14 2v13" strokeDasharray="3 2.5" />
    </>
  ),
  "rule y": (
    <>
      <path d="M4 2v15.5h20" opacity="0.5" />
      <path d="M7 9h17" strokeDasharray="3 2.5" />
    </>
  ),
  pen: <path d="M4 14c4-9 7-9 7-3s3 6 5 0 5-7 8-4" />,
};

/** What an annotation of a figure looks like. */
export const FormSymbol = ({ name }: { name: FormName }) => <Symbol>{FORMS[name]}</Symbol>;
export const ShapeSymbol = ({ name }: { name: string }) => <Symbol>{SHAPES[name as keyof typeof SHAPES]}</Symbol>;
export const ArrowSymbol = ({ name }: { name: string }) => <Symbol width={36}>{ARROWS[name as keyof typeof ARROWS]}</Symbol>;
export const RouteSymbol = ({ name }: { name: string }) => <Symbol width={36} height={22}>{WAYS[name as keyof typeof WAYS]}</Symbol>;

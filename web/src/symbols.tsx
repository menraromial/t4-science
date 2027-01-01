import type { ReactNode } from "react";
import type { CONNECTORS, LINES, LOOKS } from "./diagram";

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

export const ShapeSymbol = ({ name }: { name: string }) => <Symbol>{SHAPES[name as keyof typeof SHAPES]}</Symbol>;
export const ArrowSymbol = ({ name }: { name: string }) => <Symbol width={36}>{ARROWS[name as keyof typeof ARROWS]}</Symbol>;
export const RouteSymbol = ({ name }: { name: string }) => <Symbol width={36} height={22}>{WAYS[name as keyof typeof WAYS]}</Symbol>;

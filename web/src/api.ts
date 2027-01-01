import type { Preview as FigurePreview, Style } from "./style";

export type Mode = "protege" | "ouvert";

export interface Project {
  root: string;
  name: string;
  mode: Mode;
}

export interface Template {
  nom: string;
  largeurs_po: Record<string, number>;
  hauteur_max_po: number | null;
  source: string;
  lu_le: string;
}

export interface AppState {
  project: Project | null;
  recent: string[];
  home: string;
  templates: Record<string, Template>;
}

export interface Figure {
  name: string;
  script: string;
  template: string;
  width: string;
  decimal_comma: boolean;
  versions: number;
  rendered_at: number | null;
  stale: boolean;
  report: { width_mm: number; height_mm: number; defects: string[] } | null;
  data: string[];
  results: { key: string; group: string; value: string }[];
  explanation: {
    stale: boolean;
    restyled: boolean;
    sections: { id: string; title: string; text: string }[];
  } | null;
}

export interface Column {
  name: string;
  type: string;
  missing: number;
  distinct: number | null;
  min: number | string | null;
  max: number | string | null;
  mean: number | null;
}

export type Kind = "table" | "document" | "text" | "archive";

export interface Profile {
  kind: Kind;
  rows: number | null;
  partial: boolean;
  columns: Column[];
  shapes: string[];
  members: string[];
}

export interface Preview {
  kind: Kind;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  text: string;
}

export interface DataFile {
  path: string;
  size: number;
}

export interface RunResult {
  ok: boolean;
  output: string;
}

export interface StyleState {
  style: Style;
  preview: FigurePreview | null;
}

export interface ChatItem {
  index: number;
  role: "user" | "assistant" | "tool" | "error";
  text: string;
  tool: string;
  figure: string;
  status: "en_cours" | "ok" | "echec";
}

export interface ChatUpdate {
  items: ChatItem[];
  count: number;
  running: boolean;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: { "X-T4": "1", ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("L'application ne répond plus. Relance la commande t4.");
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(
      typeof detail?.detail === "string" ? detail.detail : `Erreur ${response.status}`,
    );
  }
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

const query = (params: Record<string, string | number>) =>
  new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();

export const api = {
  state: () => request<AppState>("GET", "/api/state"),
  folders: (path: string) =>
    request<{ path: string; parent: string; folders: string[] }>(
      "GET",
      `/api/folders?${query({ path })}`,
    ),
  open: (path: string) => request<Project>("POST", "/api/project", { path }),
  setMode: (mode: Mode) => request<Project>("PUT", "/api/project/mode", { mode }),
  files: () => request<DataFile[]>("GET", "/api/files"),
  profile: (path: string, member: string) =>
    request<Profile>("GET", `/api/data/profile?${query({ path, member })}`),
  preview: (path: string, member: string, offset: number, limit: number) =>
    request<Preview>("GET", `/api/data/preview?${query({ path, member, offset, limit })}`),
  figures: () => request<string[]>("GET", "/api/figures"),
  figure: (name: string) => request<Figure>("GET", `/api/figures/${name}`),
  saveScript: (name: string, script: string) =>
    request<RunResult>("PUT", `/api/figures/${name}/script`, { script }),
  setFormat: (name: string, template: string, width: string, decimal_comma: boolean) =>
    request<RunResult>("PUT", `/api/figures/${name}/format`, { template, width, decimal_comma }),
  restore: (name: string) => request<RunResult>("POST", `/api/figures/${name}/restore`),
  style: (name: string) => request<StyleState>("GET", `/api/figures/${name}/style`),
  setStyle: (name: string, style: Style) =>
    request<RunResult & StyleState>("PUT", `/api/figures/${name}/style`, style),
  exportStyle: (name: string) => request<RunResult>("POST", `/api/figures/${name}/style/export`),
  send: (text: string, figure: string, attach_image: boolean) =>
    request<void>("POST", "/api/chat", { text, figure, attach_image }),
  stop: () => request<void>("POST", "/api/chat/stop"),
  reset: () => request<void>("POST", "/api/chat/reset"),
};

export const exportUrl = (name: string, ext: string, version: number | null) =>
  `/api/figures/${name}/export/figure.${ext}?v=${version ?? 0}`;

export const message = (error: unknown) =>
  error instanceof Error ? error.message : "Erreur inattendue";

import type { DiagramEdit, DiagramElement, Sketch } from "./diagram";
import type { DocumentChanges, DocumentDraft, DocumentList, DocumentStyle, DocumentStyleDraft, Place, Problem, TextDocument } from "./documents";
import type { FigureStyle, FigureStyleDraft } from "./figureStyle";
import { t, type Language } from "./i18n";
import type { Preview as FigurePreview, Style } from "./style";

export type Mode = "protected" | "open";

/** Who answers a message. An empty model or effort leaves the choice to the provider. */
/** Fonts of the machine, and the usual ones of publications among them. */
export interface FontList {
  usual: string[];
  all: string[];
}

export interface Choice {
  provider: string;
  model: string;
  effort: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  updated: number;
  running: boolean;
  /** The agent needs an answer to a request. */
  waiting: boolean;
  choice: Choice | null;
}

/** `mode` and the fields after it are only known when the folder is there. */
export interface Project {
  id: string;
  name: string;
  root: string;
  folders: { alias: string; path: string }[];
  opened: number;
  /** Its folder was made by the application: the user gave none. */
  own: boolean;
  available: boolean;
  conversations: ConversationSummary[];
  figures: string[];
  /** Changes when a figure style is added, changed or removed. */
  styles: number;
  mode: Mode;
  template: string;
  width: string;
  instructions: string;
}

export interface ProjectChanges {
  name?: string;
  folders?: string[];
  mode?: Mode;
  template?: string;
  width?: string;
  instructions?: string;
}

export interface AppState {
  home: string;
  places: string[];
  /** Figure styles, by identifier. */
  templates: Record<string, FigureStyle>;
}

export interface Folder {
  path: string;
  parent: string;
  folders: string[];
  files: number;
}

export interface Figure {
  name: string;
  /** A plot is a Python script that reads data, a diagram is a drawing in TikZ. */
  kind: "plot" | "diagram";
  script: string;
  template: string;
  template_name: string;
  /** The style is no longer the one of the drawing. */
  template_changed: boolean;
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
    sections: { id: SectionId; text: string }[];
  } | null;
  /** Names of the files that can be downloaded. */
  exports: string[];
  /** Where the blocks and the lines of a diagram are on its image. */
  sketch?: Sketch | null;
  /** The same blocks and lines, as the source has them. */
  elements?: DiagramElement[];
}

/** Model of a diagram, to start from. Those of the user have a name. */
export interface DiagramModel {
  id: string;
  name: string;
  description: string;
  own: boolean;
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
  /** What is wrong in the source of a diagram. */
  problems: Problem[];
}

export interface StyleState {
  /** False for a diagram, whose look is in its source. */
  editable: boolean;
  style: Style;
  /** Code with the changes in it, and the line of each target. */
  script: string;
  lines: Record<string, number>;
  preview: FigurePreview | null;
}

export interface ChatItem {
  index: number;
  /** A "request" waits for the user: `tool` is its kind and `text` its target. */
  role: "user" | "assistant" | "tool" | "error" | "request";
  text: string;
  tool: string;
  figure: string;
  document: string;
  /** Names of the files given with a message of the user. */
  files?: string[];
  status: "running" | "ok" | "failed";
  at: number;
}

export type SectionId =
  | "summary"
  | "reading"
  | "data"
  | "transformations"
  | "findings"
  | "limits";

export type ProviderKind = "claude" | "codex" | "acp" | "openai";

/** Provider as saved: secrets never come back from the server, only their presence. */
export interface Provider {
  id: string;
  name: string;
  kind: ProviderKind;
  model: string;
  effort: string;
  enabled: boolean;
  command: string;
  base_url: string;
  images: boolean;
  writable: string[];
  has_key: boolean;
  env_names: string[];
  available: boolean;
}

export interface Preset {
  name: string;
  kind: ProviderKind;
  command?: string;
  base_url?: string;
  writable?: string[];
  /** Line that installs the agent, in a terminal. */
  install?: string;
  model?: string;
  needs_key?: boolean;
  /** Page where the user creates a key. */
  key_page?: string;
  env_names?: string[];
}

/** What is known of the access to a provider. `signed_in` is null when it cannot be told. */
export interface Access {
  installed: boolean;
  ways: { id: string; name: string }[];
  signed_in: boolean | null;
  account: string;
  /** The sign-in was made here, and is not the one of the machine. */
  own: boolean;
}

/** A sign-in that continues in the browser. */
export interface SignInView {
  provider: string;
  state: "waiting" | "done" | "failed";
  url: string;
  other_url: string;
  asks_code: boolean;
  device_code: string;
  error: string;
}

/** A saved provider, or the name of a preset. */
export type SignInTarget = { provider: string } | { preset: string };

export interface Model {
  id: string;
  name: string;
  description: string;
  efforts: string[];
  older: boolean;
}

/** What a provider tells about itself. */
/** Version of an agent on this machine, and the latest one. Empty when it is not known. */
export interface Versions {
  installed: string;
  latest: string;
  newer: boolean;
}

export interface Catalog {
  models: Model[];
  version: string;
  account: string;
}

export type Theme = "system" | "light" | "dark";
export type SendKey = "enter" | "ctrl-enter";

/** `provider` is empty when the speech is turned into text on this machine. */
export interface Voice {
  provider: string;
  model: string;
  language: string;
}

export interface Latex {
  by: "application" | "agent";
  /** "" takes the one that suits each document. */
  engine: string;
  /** "" looks in the usual places. */
  folder: string;
}

/** State of a file that the application downloads. */
export type DownloadState = { received?: number; size?: number; error?: string } | null;

export interface LatexState {
  engines: { id: string; name: string; detail: string; path: string; own: boolean }[];
  /** False when the folder given by the user has no compiler. */
  folder_holds: boolean;
  /** Command that installs LaTeX on this system, or "". */
  install: string;
  /** Null when there is none for this processor. */
  tectonic: { version: string; size: number; installed: boolean; download: DownloadState } | null;
}

export interface Preferences {
  language: Language;
  answer_language: string;
  theme: Theme;
  send_key: SendKey;
  instructions: string;
  voice: Voice;
  latex: Latex;
  /** Where the projects without a folder are made. Empty for the usual place. */
  projects_folder: string;
}

export interface Settings extends Preferences {
  provider: string;
  providers: Provider[];
  presets: Preset[];
  answer_languages: string[];
  /** Font of the figures whose style names none. */
  kit_font: string;
  /** Full path of the folder of the new projects. */
  projects_place: string;
  version: string;
}

export interface VoiceState {
  models: { id: string; size: number; installed: boolean }[];
  download: { model: string; received?: number; size?: number; error?: string } | null;
  ready: boolean;
}

export interface Message extends Choice {
  text: string;
  figure: string;
  document: string;
  attach_image: boolean;
  files: GivenFile[];
}

/** File given with a message, its content in base 64. */
export interface GivenFile {
  name: string;
  data: string;
}

/** What is sent to the server. A secret left to null keeps its saved value. */
export interface ProviderDraft {
  name: string;
  kind: ProviderKind;
  model: string;
  effort: string;
  enabled: boolean;
  command: string;
  base_url: string;
  images: boolean;
  writable: string[];
  api_key: string | null;
  env: Record<string, string | null>;
}

export interface ChatUpdate {
  items: ChatItem[];
  count: number;
  running: boolean;
}

/** Answer of the server that is not the one expected. */
export class Refusal extends Error {
  constructor(
    text: string,
    readonly status: number,
  ) {
    super(text);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const sound = body instanceof Blob;
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: { "X-T4": "1", ...(body ? { "Content-Type": sound ? "audio/wav" : "application/json" } : {}) },
      body: body ? (sound ? body : JSON.stringify(body)) : undefined,
    });
  } catch {
    throw new Error(t("The application does not answer any more. Start it again."));
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Refusal(
      typeof detail?.detail === "string" ? detail.detail : t("Error {status}", { status: response.status }),
      response.status,
    );
  }
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

const pathOf = (file: string) => file.split("/").map(encodeURIComponent).join("/");

const query = (params: Record<string, string | number>) =>
  new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();

export const api = {
  state: () => request<AppState>("GET", "/api/state"),
  folders: (path: string) => request<Folder>("GET", `/api/folders?${query({ path })}`),

  createProject: (folders: string[], name: string) =>
    request<Project>("POST", "/api/projects", { folders, name }),
  /** Create a project from a first message, without choosing a folder. */
  begin: (body: Message) => request<{ project: string; conversation: string }>("POST", "/api/projects/start", body),
  openProject: (id: string) => request<Project>("POST", `/api/projects/${id}/open`),
  changeProject: (id: string, changes: ProjectChanges) =>
    request<Project>("PUT", `/api/projects/${id}`, changes),
  removeProject: (id: string) => request<void>("DELETE", `/api/projects/${id}`),

  addStyle: (draft: FigureStyleDraft) => request<{ id: string }>("POST", "/api/styles", draft),
  changeStyle: (id: string, draft: FigureStyleDraft) =>
    request<{ id: string }>("PUT", `/api/styles/${id}`, draft),
  removeStyle: (id: string) => request<void>("DELETE", `/api/styles/${id}`),
  fonts: () => request<FontList>("GET", "/api/styles/fonts"),

  diagrams: () => request<DiagramModel[]>("GET", "/api/diagrams"),
  diagramPicture: (id: string) => `/api/diagrams/${id}/picture`,
  removeDiagramModel: (id: string) => request<void>("DELETE", `/api/diagrams/${id}`),
  /** Source after changes made on the image. Nothing is saved. */
  editDiagram: (source: string, edits: DiagramEdit[]) =>
    request<{ source: string; elements: DiagramElement[] }>("POST", "/api/diagrams/edit", { source, edits }),

  documentStyles: () => request<DocumentStyle[]>("GET", "/api/document-styles"),
  addDocumentStyle: (draft: DocumentStyleDraft) =>
    request<DocumentStyle>("POST", "/api/document-styles", draft),
  changeDocumentStyle: (id: string, changes: Partial<DocumentStyleDraft>) =>
    request<DocumentStyle>("PUT", `/api/document-styles/${id}`, changes),
  removeDocumentStyle: (id: string) => request<void>("DELETE", `/api/document-styles/${id}`),

  settings: () => request<Settings>("GET", "/api/settings"),
  setPreferences: (changes: Partial<Preferences>) =>
    request<Settings>("PUT", "/api/settings", changes),
  choose: (choice: Choice) => request<Settings>("PUT", "/api/settings/choice", choice),
  addProvider: (draft: ProviderDraft) => request<Provider>("POST", "/api/providers", draft),
  changeProvider: (id: string, draft: ProviderDraft) =>
    request<Provider>("PUT", `/api/providers/${id}`, draft),
  removeProvider: (id: string) => request<void>("DELETE", `/api/providers/${id}`),
  catalog: (id: string, refresh: boolean) =>
    request<Catalog>("GET", `/api/providers/${id}/catalog?${query({ refresh: String(refresh) })}`),
  versions: (id: string) => request<Versions>("GET", `/api/providers/${id}/versions`),
  updateAgent: (id: string) => request<Versions>("POST", `/api/providers/${id}/update`),
  checkProvider: (id: string, draft: ProviderDraft) =>
    request<Catalog>("POST", "/api/providers/check", { ...draft, id }),

  access: (target: SignInTarget) => request<Access>("GET", `/api/sign-in/access?${query(target)}`),
  signIn: (target: SignInTarget, way: string) =>
    request<SignInView>("POST", "/api/sign-in", { ...target, way }),
  signInView: () => request<SignInView | null>("GET", "/api/sign-in"),
  sendCode: (code: string) => request<void>("POST", "/api/sign-in/code", { code }),
  cancelSignIn: () => request<void>("DELETE", "/api/sign-in"),

  latex: () => request<LatexState>("GET", "/api/latex"),
  downloadTectonic: () => request<void>("POST", "/api/latex/tectonic"),
  cancelTectonic: () => request<void>("DELETE", "/api/latex/tectonic/download"),
  deleteTectonic: () => request<void>("DELETE", "/api/latex/tectonic"),

  voice: () => request<VoiceState>("GET", "/api/voice"),
  downloadVoice: (model: string) => request<void>("POST", "/api/voice/download", { model }),
  cancelVoice: () => request<void>("DELETE", "/api/voice/download"),
  deleteVoice: (model: string) => request<void>("DELETE", `/api/voice/models/${model}`),
  transcribe: (sound: Blob) => request<{ text: string }>("POST", "/api/voice/transcribe", sound),
};

/** Requests about one project. */
export function projectApi(id: string) {
  const base = `/api/projects/${id}`;
  return {
    id,
    files: () => request<DataFile[]>("GET", `${base}/files`),
    profile: (path: string, member: string) =>
      request<Profile>("GET", `${base}/data/profile?${query({ path, member })}`),
    preview: (path: string, member: string, offset: number, limit: number) =>
      request<Preview>("GET", `${base}/data/preview?${query({ path, member, offset, limit })}`),

    figures: () => request<string[]>("GET", `${base}/figures`),
    figure: (name: string) => request<Figure>("GET", `${base}/figures/${name}`),
    /** `by_hand`: changed on the image. Such changes are kept as one version. */
    saveScript: (name: string, script: string, by_hand = false) =>
      request<RunResult>("PUT", `${base}/figures/${name}/script`, { script, by_hand }),
    /** Keep a diagram as a model for every project. */
    keepModel: (name: string, model: string, description: string) =>
      request<{ id: string }>("POST", `${base}/figures/${name}/model`, { name: model, description }),
    setFormat: (name: string, template: string, width: string, decimal_comma: boolean) =>
      request<RunResult>("PUT", `${base}/figures/${name}/format`, { template, width, decimal_comma }),
    restore: (name: string) => request<RunResult>("POST", `${base}/figures/${name}/restore`),
    createDiagram: (name: string, model: string) =>
      request<RunResult & { name: string }>("POST", `${base}/figures`, { name, model }),
    style: (name: string) => request<StyleState>("GET", `${base}/figures/${name}/style`),
    setStyle: (name: string, style: Style) =>
      request<RunResult & StyleState>("PUT", `${base}/figures/${name}/style`, style),
    exportStyle: (name: string) =>
      request<RunResult>("POST", `${base}/figures/${name}/style/export`),
    exportUrl: (name: string, ext: string, version: number | null) =>
      `${base}/figures/${name}/export/figure.${ext}?v=${version ?? 0}`,

    documents: () => request<DocumentList>("GET", `${base}/documents`),
    createDocument: (draft: DocumentDraft) => request<TextDocument>("POST", `${base}/documents`, draft),
    bringDocument: (files: GivenFile[]) =>
      request<TextDocument>("POST", `${base}/documents/files`, { files }),
    document: (name: string) => request<TextDocument>("GET", `${base}/documents/${name}`),
    changeDocument: (name: string, changes: DocumentChanges) =>
      request<TextDocument>("PUT", `${base}/documents/${name}`, changes),
    removeDocument: (name: string) => request<void>("DELETE", `${base}/documents/${name}`),
    compile: (name: string) => request<TextDocument>("POST", `${base}/documents/${name}/compile`),
    pageUrl: (name: string, page: number, width: number, version: number) =>
      `${base}/documents/${name}/pages/${page}?width=${width}&v=${version}`,
    pdfUrl: (name: string, download: boolean) => `${base}/documents/${name}/pdf?download=${download}`,
    zipUrl: (name: string) => `${base}/documents/${name}/zip`,
    sourceAt: (name: string, page: number, x: number, y: number) =>
      request<{ file: string; line: number } | null>(
        "GET",
        `${base}/documents/${name}/source-at?${query({ page, x, y })}`,
      ),
    place: (name: string, file: string, line: number) =>
      request<Place | null>("GET", `${base}/documents/${name}/place?${query({ file, line })}`),
    passage: (name: string, figure: string) =>
      request<{ text: string }>("GET", `${base}/documents/${name}/passage/${figure}`),
    documentVersions: (name: string) =>
      request<{ id: string; file: string; at: number }[]>("GET", `${base}/documents/${name}/versions`),
    restoreDocument: (name: string, version: string) =>
      request<{ file: string }>("POST", `${base}/documents/${name}/versions/${version}`),
    addSources: (name: string, files: GivenFile[]) =>
      request<string[]>("POST", `${base}/documents/${name}/files`, { files }),
    addPictures: (name: string, files: GivenFile[]) =>
      request<string[]>("POST", `${base}/documents/${name}/pictures`, { files }),
    pictureUrl: (name: string, file: string, version: number) =>
      `${base}/documents/${name}/pictures/${pathOf(file)}?v=${version}`,
    source: (name: string, file: string) =>
      request<{ text: string; mark: string }>("GET", `${base}/documents/${name}/files/${pathOf(file)}`),
    saveSource: (name: string, file: string, text: string, known: string | null) =>
      request<{ mark: string }>("PUT", `${base}/documents/${name}/files/${pathOf(file)}`, { text, known }),
    removeSource: (name: string, file: string) =>
      request<void>("DELETE", `${base}/documents/${name}/files/${pathOf(file)}`),

    start: (body: Message) => request<ConversationSummary>("POST", `${base}/conversations`, body),
    send: (cid: string, body: Message) =>
      request<void>("POST", `${base}/conversations/${cid}/messages`, body),
    rename: (cid: string, title: string) =>
      request<ConversationSummary>("PUT", `${base}/conversations/${cid}`, { title }),
    remove: (cid: string) => request<void>("DELETE", `${base}/conversations/${cid}`),
    decide: (cid: string, index: number, allow: boolean) =>
      request<void>("POST", `${base}/conversations/${cid}/requests/${index}`, { allow }),
    stop: (cid: string) => request<void>("POST", `${base}/conversations/${cid}/stop`),
    fileUrl: (cid: string, name: string) =>
      `${base}/conversations/${cid}/files/${encodeURIComponent(name)}`,
    eventsUrl: (cid: string) => `${base}/conversations/${cid}/events`,
  };
}
export type ProjectApi = ReturnType<typeof projectApi>;

/** Follow a stream of the server. It is released while the page is hidden: a browser only keeps six
 * connections to an application, whatever the number of tabs. Gives the function that stops it. */
export function follow<T>(url: string, onData: (data: T, first: boolean) => void, onState: (connected: boolean) => void) {
  let source: EventSource | null = null;
  const open = () => {
    let first = true;
    source = new EventSource(url);
    source.onopen = () => onState(true);
    source.onerror = () => onState(false);
    source.onmessage = (event) => {
      onData(JSON.parse(event.data) as T, first);
      first = false;
    };
  };
  const close = () => {
    source?.close();
    source = null;
  };
  const onVisibility = () => {
    if (document.hidden) close();
    else if (!source) open();
  };
  open();
  document.addEventListener("visibilitychange", onVisibility);
  return () => {
    document.removeEventListener("visibilitychange", onVisibility);
    close();
  };
}

export const message = (error: unknown) =>
  error instanceof Error ? error.message : t("Unexpected error");

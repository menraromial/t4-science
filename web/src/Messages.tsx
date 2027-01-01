import { BookText, Check, ChevronRight, CircleAlert, Copy, FileText, FolderOpen, FolderPlus, Globe, Palette, Shapes, X } from "lucide-react";
import { memo, useEffect, useState } from "react";
import { message, type ChatItem, type ProjectApi } from "./api";
import { SentFiles } from "./Attachments";
import { count, t, type TextKey } from "./i18n";
import { RichText } from "./RichText";
import { IconButton, Spinner } from "./ui";

const TOOLS: Record<string, TextKey> = {
  list_files: "Looks at the files",
  describe_data: "Describes",
  view_sample: "Reads a sample of",
  kit_help: "Opens the figure kit",
  read_model: "Studies the model",
  list_figures: "Lists the figures",
  read_figure: "Reads again",
  write_figure: "Produces",
  explain_figure: "Explains",
  diagram_help: "Opens the library of diagrams",
  name_project: "Names the project:",
  write_diagram: "Draws",
  view_figure: "Looks at",
  list_styles: "Looks at the figure styles",
  list_fonts: "Looks at the fonts",
  use_style: "Changes the style:",
  save_style: "Writes the style",
  save_model: "Keeps the model",
  read_document: "Reads",
  view_page: "Looks at",
  add_folder: "Adds the folder",
  search_web: "Searches the web for",
  read_web_page: "Reads the page",
  list_documents: "Looks at the documents and their styles",
  create_document: "Creates the document",
  read_source: "Reads the source of",
  write_source: "Writes",
  edit_source: "Changes",
  compile_document: "Compiles",
  view_document: "Looks at the pages of",
  add_picture: "Adds a picture to",
  save_document_style: "Keeps the look of",
};

const labelOf = (item: ChatItem) =>
  `${TOOLS[item.tool] ? t(TOOLS[item.tool]!) : item.tool} ${item.text}`.trim();

/** A message, or the actions done between two messages. */
type Block = { key: number; item: ChatItem; steps?: undefined } | { key: number; steps: ChatItem[] };

function blocksOf(items: ChatItem[]) {
  const blocks: Block[] = [];
  for (const item of items) {
    const last = blocks[blocks.length - 1];
    if (item.role !== "tool") blocks.push({ key: item.index, item });
    else if (last?.steps) last.steps.push(item);
    else blocks.push({ key: item.index, steps: [item] });
  }
  return blocks;
}

interface Props {
  items: ChatItem[];
  running: boolean;
  api: ProjectApi;
  onFigure: (name: string) => void;
  onDocument: (name: string) => void;
  /** Address of a file that the user gave in this conversation. */
  fileUrl: (name: string) => string;
  onDecide: (index: number, allow: boolean) => Promise<void>;
}

export function Messages({ items, running, api, onFigure, onDocument, fileUrl, onDecide }: Props) {
  const blocks = blocksOf(items);
  const asked = items.findLast((i) => i.role === "user")?.at ?? 0;
  const waiting = running && items.some((i) => i.role === "request" && i.status === "running");
  return (
    <div className="messages">
      {blocks.map((block, i) =>
        block.steps ? (
          <Steps
            key={block.key}
            steps={block.steps}
            current={running && i === blocks.length - 1}
            api={api}
            onFigure={onFigure}
            onDocument={onDocument}
          />
        ) : block.item.role === "request" ? (
          <Request key={block.key} item={block.item} onDecide={onDecide} />
        ) : block.item.role === "user" ? (
          <div key={block.key} className="asked">
            {!!block.item.files?.length && <SentFiles names={block.item.files} urlOf={fileUrl} />}
            <p className="from-user">{block.item.text}</p>
          </div>
        ) : (
          <Entry key={block.key} item={block.item} writing={running && i === blocks.length - 1} />
        ),
      )}
      {running && !waiting && <Working since={asked} />}
    </div>
  );
}

const Entry = memo(function Entry({ item, writing }: { item: ChatItem; writing: boolean }) {
  if (item.role === "error") {
    return (
      <p className="failed" role="alert">
        <CircleAlert size={16} aria-hidden="true" />
        {item.text}
      </p>
    );
  }
  if (!item.text) return null;
  return (
    <div className="answer">
      <RichText text={item.text} />
      {!writing && <CopyButton text={item.text} />}
    </div>
  );
});

const REQUESTS: Record<string, { icon: typeof Globe; title: TextKey; hint: TextKey; done: TextKey }> = {
  read: {
    icon: FolderOpen,
    title: "The agent asks to read outside the project",
    hint: "What it reads goes to the AI provider. Valid for this conversation, including the files inside a folder.",
    done: "Reading outside the project",
  },
  document: {
    icon: FileText,
    title: "The agent asks to read this document",
    hint: "The project is protected, but the content of this file would go to the AI provider. Valid for this conversation.",
    done: "Reading a document",
  },
  folder: {
    icon: FolderPlus,
    title: "The agent asks to add this folder to the project",
    hint: "The scripts of the project could then read its files. You can remove it in the settings of the project.",
    done: "Adding a folder to the project",
  },
  search: {
    icon: Globe,
    title: "The agent asks to search the web",
    hint: "The provider makes the search and only receives these words. Valid for this conversation.",
    done: "Searching the web",
  },
  page: {
    icon: Globe,
    title: "The agent asks to read this page",
    hint: "Valid for the whole site, in this conversation.",
    done: "Reading a web page",
  },
  style: {
    icon: Palette,
    title: "The agent asks to save this figure style",
    hint: "You will find it in the settings, where you can change or delete it. Valid for this style, in this conversation.",
    done: "Saving a figure style",
  },
  model: {
    icon: Shapes,
    title: "The agent asks to keep this diagram as a model",
    hint: "The next diagrams of all your projects can start from it. You can delete it in the window of a new diagram.",
    done: "Keeping a model of diagram",
  },
  "document-style": {
    icon: BookText,
    title: "The agent asks to save this document style",
    hint: "Its look is kept, without the text. You will find it in the settings. Valid for this style, in this conversation.",
    done: "Saving a document style",
  },
};

interface RequestProps {
  item: ChatItem;
  onDecide: (index: number, allow: boolean) => Promise<void>;
}

/** Something outside the project that the agent needs, for the user to allow. */
function Request({ item, onDecide }: RequestProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { icon: Icon, title, hint, done } = REQUESTS[item.tool] ?? REQUESTS.read!;
  if (item.status !== "running") {
    const allowed = item.status === "ok";
    const Mark = allowed ? Check : X;
    return (
      <p className="decided" data-allowed={allowed}>
        <Mark size={14} aria-hidden="true" />
        <span>
          {t(done)} ({allowed ? t("allowed") : t("not allowed")}) <code>{item.text}</code>
        </span>
      </p>
    );
  }
  const decide = (allow: boolean) => {
    setBusy(true);
    setError("");
    onDecide(item.index, allow).catch((e) => {
      setError(message(e));
      setBusy(false);
    });
  };
  return (
    <section className="request" role="alertdialog" aria-label={t(title)}>
      <h3>
        <Icon size={17} aria-hidden="true" />
        {t(title)}
      </h3>
      <code>{item.text}</code>
      <p className="hint">{t(hint)}</p>
      <div className="form-actions">
        <button type="button" className="button primary" disabled={busy} onClick={() => decide(true)}>
          {t("Allow")}
        </button>
        <button type="button" className="button" disabled={busy} onClick={() => decide(false)}>
          {t("Refuse")}
        </button>
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}
    </section>
  );
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return;
    const timer = window.setTimeout(() => setDone(false), 1500);
    return () => window.clearTimeout(timer);
  }, [done]);
  return (
    <IconButton
      className="copy"
      icon={done ? Check : Copy}
      size={14}
      label={done ? t("Copied") : t("Copy")}
      onClick={() => void navigator.clipboard.writeText(text).then(() => setDone(true))}
    />
  );
}

interface StepsProps {
  steps: ChatItem[];
  current: boolean;
  api: ProjectApi;
  onFigure: (name: string) => void;
  onDocument: (name: string) => void;
}

const DRAWN = new Set(["write_figure", "write_diagram"]);
const WRITTEN = new Set(["create_document", "write_source", "edit_source", "compile_document"]);

/** Actions of the agent: the last one while it works, the whole list on request. */
function Steps({ steps, current, api, onFigure, onDocument }: StepsProps) {
  const [open, setOpen] = useState(false);
  const last = steps[steps.length - 1]!;
  const made = new Map(
    steps.filter((s) => DRAWN.has(s.tool) && s.status === "ok").map((s) => [s.figure, s.at]),
  );
  const written = new Map(
    steps.filter((s) => WRITTEN.has(s.tool) && s.status === "ok").map((s) => [s.document, s.at]),
  );
  return (
    <div className="steps">
      <button type="button" className="steps-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        {last.status === "running" && current ? <Spinner size={13} /> : <ChevronRight size={14} aria-hidden="true" />}
        <span className="label">{current ? labelOf(last) : count(steps.length, "{n} step", "{n} steps")}</span>
      </button>
      {open && (
        <ol>
          {steps.map((step) => (
            <li key={step.index} data-status={step.status}>
              {labelOf(step)}
              {step.status === "failed" && ` (${t("failed")})`}
            </li>
          ))}
        </ol>
      )}
      {[...made].map(([name, at]) => (
        <button key={name} type="button" className="made" onClick={() => onFigure(name)}>
          <span className="thumb">
            <img src={api.exportUrl(name, "png", Math.round(at))} alt="" />
          </span>
          <span>
            <strong>{name}</strong>
            <small>{t("Show the figure")}</small>
          </span>
        </button>
      ))}
      {[...written].map(([name, at]) => (
        <button key={name} type="button" className="made" onClick={() => onDocument(name)}>
          <span className="thumb">
            <img
              src={api.pageUrl(name, 1, 200, Math.round(at))}
              alt=""
              onError={(e) => (e.currentTarget.style.visibility = "hidden")}
            />
          </span>
          <span>
            <strong>{name}</strong>
            <small>{t("Show the document")}</small>
          </span>
        </button>
      ))}
    </div>
  );
}

function Working({ since }: { since: number }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => tick((n) => n + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = since ? Math.max(0, Math.round(Date.now() / 1000 - since)) : 0;
  return (
    <p className="working" role="status">
      <span>{t("Working…")}</span>
      {seconds > 2 && (
        <time>{seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`}</time>
      )}
    </p>
  );
}

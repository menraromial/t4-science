import { BookText, ChartSpline, Database } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { projectApi, type DataFile, type Project } from "./api";
import type { SidebarState } from "./App";
import { Bench, type BenchTab } from "./Bench";
import type { DocumentList } from "./documents";
import { useCommands, type Command } from "./commands";
import { Conversation, type Ask } from "./Conversation";
import { t } from "./i18n";
import { remember, remembered } from "./remember";
import { wantedFigure } from "./router";
import { useShared } from "./shared";
import { useStyle } from "./style";
import { Resizer } from "./ui";

const BENCH = { min: 30, max: 75, usual: 55 }; // percent of the screen of the project
const FOUND_FILES = 2000; // that Ctrl+K looks into
const NARROW = 740; // pixels under which one column hides the other, as in shell.css

interface Props {
  project: Project;
  conversation: string;
  sidebar: SidebarState;
  onEdit: () => void;
}

/** A project in use: conversation on the left, figures and data on the right. */
export function ProjectScreen({ project, conversation, sidebar, onEdit }: Props) {
  const { settings } = useShared();
  const api = useMemo(() => projectApi(project.id), [project.id]);
  const screen = useRef<HTMLDivElement>(null);
  const [files, setFiles] = useState<DataFile[] | null>(null);
  const [figures, setFigures] = useState<string[] | null>(null);
  const [revision, setRevision] = useState(0);
  const [figure, setFigure] = useState("");
  const [file, setFile] = useState("");
  const [documents, setDocuments] = useState<DocumentList | null>(null);
  const [document, setDocument] = useState("");
  const [tab, setTab] = useState<BenchTab>("figures");
  const [open, setOpen] = useState(remembered("bench") !== "closed");
  const [wide, setWide] = useState(false);
  const [width, setWidth] = useState(Number(remembered("bench-width")) || BENCH.usual);
  const [element, setElement] = useState("");
  const [ask, setAsk] = useState<Ask>({ text: "", id: 0 });

  useEffect(() => remember("bench", open ? "open" : "closed"), [open]);
  useEffect(() => remember("bench-width", Math.round(width)), [width]);

  const refresh = useCallback(async () => {
    const [names, list] = await Promise.all([api.figures(), api.documents()]);
    setFigures(names);
    setDocuments(list);
    setDocument((now) => (list.documents.some((d) => d.name === now) ? now : ""));
    setRevision((r) => r + 1);
    return names;
  }, [api]);

  // the folders of the project decide which files are listed
  const folders = project.folders.map((f) => f.path).join("\n");
  useEffect(() => {
    api.files().then(setFiles, () => setFiles([]));
  }, [api, folders]);

  const hasData = !project.own || folders !== "";
  // also when an answer ends, in this conversation or in another one of the project
  const working = project.conversations.filter((c) => c.running).length;
  useEffect(() => {
    refresh().then(
      (names) => {
        const asked = wantedFigure(project.id);
        if (names.includes(asked)) {
          setFigure(asked);
          setTab("figures");
          setOpen(true);
          return;
        }
        setFigure((now) => (names.includes(now) ? now : (names[0] ?? "")));
        // without data either, the place of the figures says more
        if (names.length === 0 && hasData) setTab((now) => (now === "figures" ? "data" : now));
      },
      () => setFigures([]),
    );
  }, [refresh, working, settings.language, hasData, project.id]);

  const onFigure = useCallback(
    (name: string) => {
      refresh().then(
        (names) => {
          if (!names.includes(name)) return;
          setFigure(name);
          setTab("figures");
          setOpen(true);
        },
        () => undefined,
      );
    },
    [refresh],
  );
  /** `show` is false for a change to a document that may not be on the screen. */
  const onDocument = useCallback(
    (name: string, show = true) => {
      refresh().then(
        () => {
          if (!show) return;
          setDocument(name);
          setTab("documents");
          setOpen(true);
        },
        () => undefined,
      );
    },
    [refresh],
  );
  const onAsk = useCallback((text: string) => {
    setAsk(({ id }) => ({ text, id: id + 1 }));
    setWide(false);
    if (screen.current && screen.current.clientWidth <= NARROW) setOpen(false);
  }, []);
  const onExported = useCallback(() => void refresh().catch(() => undefined), [refresh]);

  const show = useCallback((next: BenchTab) => {
    setTab(next);
    setOpen(true);
  }, []);
  useCommands(
    useMemo<Command[]>(
      () => [
        ...(figures ?? []).map((name) => ({
          group: "Figures" as const,
          icon: ChartSpline,
          name,
          run: () => {
            setFigure(name);
            show("figures");
          },
        })),
        ...(documents?.documents ?? []).map(({ name, title }) => ({
          group: "Documents" as const,
          icon: BookText,
          name: title || name,
          run: () => {
            setDocument(name);
            show("documents");
          },
        })),
        ...(files ?? []).slice(0, FOUND_FILES).map(({ path }) => ({
          group: "Data" as const,
          icon: Database,
          name: path,
          run: () => {
            setFile(path);
            show("data");
          },
        })),
      ],
      [figures, documents, files, show],
    ),
  );

  const editor = useStyle(api, figure, revision, onExported);
  useEffect(() => setElement(""), [figure]);
  const editing = open && tab === "figures" && figure !== "" && editor.editable;

  const { undo, redo } = editor;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      const typing = target.closest("textarea, [contenteditable], .cm-editor, input:not([type=range])");
      if (e.defaultPrevented || !editing || typing || !(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z") return;
      e.preventDefault();
      if (e.shiftKey) redo();
      else undo();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [editing, undo, redo]);

  return (
    <div
      ref={screen}
      className="screen"
      data-bench={open ? (wide ? "wide" : "open") : "closed"}
      style={{ "--bench": `${width}%` } as CSSProperties}
    >
      <div className="talk">
        <Conversation
          key={conversation || "new"}
          project={project}
          id={conversation}
          api={api}
          files={files?.length ?? null}
          figure={open && tab === "figures" ? figure : ""}
          document={open && tab === "documents" ? document : ""}
          ask={ask}
          sidebar={sidebar}
          bench={open}
          onBench={() => setOpen(!open)}
          onFigure={onFigure}
          onDocument={onDocument}
          onEdit={onEdit}
        />
      </div>
      {open && !wide && (
        <Resizer
          label={t("Width of the figures")}
          value={width}
          min={BENCH.min}
          max={BENCH.max}
          at={(x) => {
            const box = screen.current!.getBoundingClientRect();
            return (100 * (box.right - x)) / box.width;
          }}
          step={-2}
          onChange={setWidth}
        />
      )}
      {open && (
        <Bench
          api={api}
          tab={tab}
          onTab={setTab}
          figures={figures}
          onDrawn={onFigure}
          figure={figure}
          onFigure={setFigure}
          documents={documents}
          document={document}
          onDocument={setDocument}
          files={files}
          file={file}
          onFile={setFile}
          project={project}
          revision={revision}
          onChanged={refresh}
          onAsk={onAsk}
          editor={editor}
          selected={element}
          onSelect={setElement}
          wide={wide}
          onWide={setWide}
          onClose={() => {
            setOpen(false);
            setWide(false);
          }}
        />
      )}
    </div>
  );
}

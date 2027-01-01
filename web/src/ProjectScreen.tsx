import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { projectApi, type DataFile, type Project } from "./api";
import type { SidebarState } from "./App";
import { Bench, type BenchTab } from "./Bench";
import type { DocumentList } from "./documents";
import { Conversation, type Ask } from "./Conversation";
import { t } from "./i18n";
import { remember, remembered } from "./remember";
import { useShared } from "./shared";
import { useStyle } from "./style";
import { StylePanel } from "./StylePanel";
import { Resizer } from "./ui";

const BENCH = { min: 30, max: 75, usual: 55 }; // percent of the screen of the project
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
  const [styling, setStyling] = useState(false);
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
        setFigure((now) => (names.includes(now) ? now : (names[0] ?? "")));
        // without data either, the place of the figures says more
        if (names.length === 0 && hasData) setTab((now) => (now === "figures" ? "data" : now));
      },
      () => setFigures([]),
    );
  }, [refresh, working, settings.language, hasData]);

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
    setStyling(false);
    if (screen.current && screen.current.clientWidth <= NARROW) setOpen(false);
  }, []);
  const onPick = useCallback((id: string) => {
    setElement(id);
    if (id) setStyling(true);
  }, []);
  const onExported = useCallback(() => void refresh().catch(() => undefined), [refresh]);

  const editor = useStyle(api, figure, revision, onExported);
  useEffect(() => setElement(""), [figure]);
  const styled = styling && open && tab === "figures" && figure !== "" && editor.editable;

  const { undo, redo } = editor;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      const typing = target.closest("textarea, [contenteditable], .cm-editor, input:not([type=range])");
      if (!styled || typing || !(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z") return;
      e.preventDefault();
      if (e.shiftKey) redo();
      else undo();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [styled, undo, redo]);

  return (
    <div
      ref={screen}
      className="screen"
      data-bench={open ? (wide ? "wide" : "open") : "closed"}
      data-styling={styled}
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
        {styled && (
          <StylePanel
            key={figure}
            editor={editor}
            selected={element}
            onSelect={setElement}
            onClose={() => {
              setStyling(false);
              setElement("");
            }}
          />
        )}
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
          styling={styled}
          onStyling={setStyling}
          selected={element}
          onSelect={onPick}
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

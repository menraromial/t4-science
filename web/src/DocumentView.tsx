import type { EditorView } from "@codemirror/view";
import {
  ArrowLeft,
  CircleAlert,
  CircleCheck,
  Download,
  Ellipsis,
  FilePlus2,
  History,
  ImagePlus,
  Images,
  Palette,
  Presentation,
  Settings2,
  Sparkles,
  Trash2,
  TriangleAlert,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { DropdownMenu } from "radix-ui";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type ClipboardEvent, type DragEvent } from "react";
import type { GivenFile, ProjectApi } from "./api";
import { FilePicker, givenFiles, readFiles, useFiles } from "./Attachments";
import { LookDialog, OptionsDialog, VersionsDialog } from "./DocumentDialogs";
import { DocumentPages } from "./DocumentPages";
import { isPicture, picturePassage, PICTURES, PictureTray, spotOf, type Spot } from "./DocumentPictures";
import { kindName, useDocument, type DocumentPicture, type Place, type Problem, type TextDocument } from "./documents";
import { count, t, type TextKey } from "./i18n";
import { remember, remembered } from "./remember";
import { useShared } from "./shared";
import { IconButton, Menu, MenuItem, MenuLine, MenuTitle, Segmented, Spinner } from "./ui";

const LatexEditor = lazy(() => import("./LatexEditor"));
const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3];
export const SOURCES = ".zip,.tex,.sty,.cls,.bib,.bst,.bbx,.cbx,.def,.cfg,.clo,.tikz,.png,.jpg,.jpeg,.pdf,.eps,.ttf,.otf,.csv,.dat";
export const MAX_SOURCES = 200;

type Layout = "pages" | "both" | "source";

const SNIPPETS: { name: TextKey; text: string }[] = [
  { name: "Section", text: "\\section{}\n" },
  { name: "List", text: "\\begin{itemize}\n  \\item \n  \\item \n\\end{itemize}\n" },
  { name: "Formula", text: "\\begin{equation}\n  E = \\int_0^T P(t)\\,\\mathrm{d}t\n\\end{equation}\n" },
  {
    name: "Table",
    text: "\\begin{table}[htbp]\n  \\centering\n  \\caption{}\n  \\begin{tabular}{lrr}\n    \\hline\n     &  &  \\\\\n    \\hline\n     &  &  \\\\\n    \\hline\n  \\end{tabular}\n\\end{table}\n",
  },
];
const SLIDE = { name: "Slide", text: "\\begin{frame}{}\n  \\begin{itemize}\n    \\item \n  \\end{itemize}\n\\end{frame}\n" } as const;

interface Props {
  api: ProjectApi;
  name: string;
  revision: number;
  /** Every figure of the project. */
  figures: string[];
  onAsk: (text: string) => void;
  onBack: () => void;
  onRemoved: () => void;
  /** Make another document from this one. */
  onOther: (document: TextDocument) => void;
}

export function DocumentView({ api, name, revision, figures, onAsk, onBack, onRemoved, onOther }: Props) {
  const { confirm, report, settings } = useShared();
  const byAgent = settings.latex.by === "agent";
  const state = useDocument(api, name, revision, byAgent);
  const { document, source, busy, conflict, failure } = state;
  const [layout, setLayout] = useState<Layout>((remembered("document-layout") as Layout) || "pages");
  const [zoom, setZoom] = useState(2);
  const [mark, setMark] = useState<{ place: Place; id: number } | null>(null);
  const [goal, setGoal] = useState({ line: 0, id: 0 });
  const [dialog, setDialog] = useState<"options" | "versions" | "look" | null>(null);
  const [entries, setEntries] = useState<string[]>([]);
  const [tray, setTray] = useState(() => remembered("document-pictures") !== "hidden");
  const editor = useRef<EditorView | null>(null);
  const { add, zone } = useFiles({
    files: [],
    max: MAX_SOURCES,
    onError: report,
    onFiles: (change) => void addSources(givenFiles(change([]))).catch(report),
  });
  useEffect(() => remember("document-layout", layout), [layout]);
  useEffect(() => remember("document-pictures", tray ? "shown" : "hidden"), [tray]);

  const bibliographies = document?.files.filter((f) => f.name.endsWith(".bib")).map((f) => f.name).join("\n") ?? "";
  useEffect(() => {
    const files = bibliographies.split("\n").filter(Boolean);
    Promise.all(files.map((file) => api.source(name, file))).then(
      (found) => setEntries(found.flatMap(({ text }) => [...text.matchAll(/^\s*@\w+\s*\{\s*([^,\s]+)/gm)].map((m) => m[1]!))),
      () => undefined,
    );
  }, [api, name, bibliographies, document?.updated]);

  const addSources = async (files: GivenFile[]) => {
    await api.addSources(name, files);
    state.setDocument(await api.document(name));
    void state.compile();
  };
  const insertPictures = (pictures: DocumentPicture[]) => {
    const view = editor.current;
    if (!view || !document || pictures.length === 0) return;
    const { text, spot } = picturePassage(view, document.kind, pictures);
    insert(text, spot);
  };
  /** Pictures go where the cursor is. The other files only join the document. */
  const give = async (given: File[]) => {
    const pictures = given.filter(isPicture);
    if (pictures.length < given.length) await add(given.filter((file) => !isPicture(file)));
    if (pictures.length === 0) return;
    try {
      const names = await api.addPictures(name, givenFiles(await readFiles(pictures)));
      const found = await api.document(name);
      state.setDocument(found);
      insertPictures([...new Set(names)].flatMap((n) => found.pictures.filter((p) => p.name === n)));
    } catch (e) {
      report(e);
    }
  };
  // before the editor, which would write the content of the file
  const onDropCapture = (e: DragEvent) => {
    const files = [...e.dataTransfer.files];
    if (files.length === 0) return;
    const view = editor.current;
    const position = view?.posAtCoords({ x: e.clientX, y: e.clientY });
    if (view && position != null) view.dispatch({ selection: { anchor: position } });
    view?.contentDOM.dispatchEvent(new DragEvent("dragend")); // takes away the cursor of the drag
    zone.onDrop(e, give);
    e.stopPropagation();
  };
  const onPasteCapture = (e: ClipboardEvent) => {
    zone.onPaste(e, give);
    if (e.defaultPrevented) e.stopPropagation();
  };

  const { open } = state;
  const goTo = useCallback(
    async (file: string, line: number) => {
      await open(file);
      setLayout((l) => (l === "pages" ? "both" : l));
      setGoal(({ id }) => ({ line, id: id + 1 }));
    },
    [open],
  );
  const problems = useMemo(
    () => document?.compiled?.problems.filter((p) => p.file === source?.file) ?? [],
    [document, source?.file],
  );

  if (!document) return failure ? <p className="error-text document-failure">{failure}</p> : <div className="skeleton tall" />;
  const { compiled } = document;
  const late = byAgent && compiled !== null && (document.updated > compiled.at || source?.saved === false);
  const showsSource = layout !== "pages";
  const showsPages = layout !== "source";

  const locate = async (line: number) => {
    if (!source) return;
    const place = await api.place(name, source.file, line).catch(() => null);
    if (!place) return;
    if (!showsPages) setLayout("both");
    setMark((m) => ({ place, id: (m?.id ?? 0) + 1 }));
  };
  const findSource = async (page: number, x: number, y: number) => {
    const found = await api.sourceAt(name, page, x, y).catch(() => null);
    if (found && document.files.some((f) => f.name === found.file)) await goTo(found.file, found.line);
  };
  const insert = (text: string, spot?: Spot) => {
    const view = editor.current;
    if (!view) return;
    const { from, to, empty } = spot ?? spotOf(view);
    const added = `${empty ? "" : "\n\n"}${text.trimEnd()}\n`;
    const brace = added.search(/\{\}|\\item \n/);
    const cursor = brace < 0 ? added.length : added.startsWith("{}", brace) ? brace + 1 : brace + 6;
    view.dispatch({
      changes: { from, to, insert: added },
      selection: { anchor: from + cursor },
      scrollIntoView: true,
    });
    view.focus();
  };
  const remove = async () => {
    const agreed = await confirm({
      title: t("Delete the document {name}?", { name: document.title }),
      text: t("Its sources and its former versions are deleted. The figures stay in the project."),
      action: t("Delete"),
      danger: true,
    });
    if (agreed) await api.removeDocument(name).then(onRemoved, report);
  };

  return (
    <section className="document-view" aria-label={document.title}>
      {dialog === "options" && (
        <OptionsDialog
          document={document}
          onSave={async (changes) => {
            state.setDocument(await api.changeDocument(name, changes));
            setDialog(null);
            void state.compile();
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "versions" && (
        <VersionsDialog
          api={api}
          name={name}
          onRestored={async (file) => {
            setDialog(null);
            await state.open(file);
            await state.reload(true).catch(report);
            void state.compile();
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "look" && <LookDialog project={api.id} document={document} onClose={() => setDialog(null)} />}

      <header className="toolbar">
        <button type="button" className="icon-button" aria-label={t("All the documents")} onClick={onBack}>
          <ArrowLeft size={16} aria-hidden="true" />
        </button>
        <h2 title={document.title}>{document.title}</h2>
        {!conflict && !late && <State document={document} busy={busy || (source !== null && !source.saved)} />}
        {byAgent && (
          <button
            type="button"
            className="button small"
            title={late ? t("The document has changed since its PDF.") : t("Compile with the agent")}
            data-late={late}
            onClick={() => void state.save().then((done) => done && onAsk(t("Compile the document {name} and fix its errors.", { name })))}
          >
            <Sparkles size={14} aria-hidden="true" />
            {t("Compile")}
          </button>
        )}
        <Segmented
          label={t("What is shown")}
          value={layout}
          options={[
            { value: "pages", label: t("Pages") },
            { value: "both", label: t("Both") },
            { value: "source", label: t("Source") },
          ]}
          onChange={setLayout}
        />
        <Menu
          trigger={
            <button type="button" className="button primary small" disabled={!compiled?.pdf_at}>
              <Download size={15} aria-hidden="true" />
              {t("Export")}
            </button>
          }
        >
          <FileItem href={api.pdfUrl(name, true)} name="PDF" hint={count(compiled?.pages.length ?? 0, "{n} page", "{n} pages")} />
          <FileItem href={api.zipUrl(name)} name={t("LaTeX sources")} hint="Overleaf" />
        </Menu>
        <Menu
          trigger={
            <button type="button" className="icon-button" aria-label={t("Other actions")}>
              <Ellipsis size={16} aria-hidden="true" />
            </button>
          }
        >
          <MenuItem icon={Presentation} onSelect={() => onOther(document)}>
            {document.kind === "slides" ? t("Make a report from it") : t("Make slides from it")}
          </MenuItem>
          <MenuItem icon={Palette} onSelect={() => setDialog("look")}>
            {t("Keep its look as a style")}
          </MenuItem>
          <MenuLine />
          <MenuItem icon={History} onSelect={() => setDialog("versions")}>
            {t("Former versions")}
          </MenuItem>
          <MenuItem icon={Settings2} onSelect={() => setDialog("options")}>
            {t("Settings of the document")}
          </MenuItem>
          <MenuLine />
          <MenuItem icon={Trash2} danger onSelect={() => void remove()}>
            {t("Delete")}
          </MenuItem>
        </Menu>
      </header>

      {failure && <p className="error-text document-failure" role="alert">{failure}</p>}
      {conflict && (
        <p className="notice">
          {t("This file was written elsewhere while you were changing it.")}
          <button type="button" className="button small" onClick={() => void state.reload(true).catch(report)}>
            {t("Take the new text")}
          </button>
          <button type="button" className="button small" onClick={() => void state.save(true).then(() => state.compile())}>
            {t("Keep mine")}
          </button>
        </p>
      )}

      <div className="document-body" data-layout={layout}>
        {showsSource && (
          <div
            className="source"
            data-over={zone["data-over"]}
            onDragEnter={zone.onDragEnter}
            onDragLeave={zone.onDragLeave}
            onDragOver={zone.onDragOver}
            onDropCapture={onDropCapture}
            onPasteCapture={onPasteCapture}
          >
            <SourceBar
              api={api}
              document={document}
              file={source?.file ?? ""}
              figures={figures}
              onFile={(file) => void state.open(file)}
              onInsert={insert}
              onPictures={(picked) => void give(picked)}
              onFiles={(picked) => void add(picked)}
              tray={tray}
              onTray={setTray}
              onChanged={async () => {
                state.setDocument(await api.document(name));
                void state.compile();
              }}
            />
            {tray && document.pictures.length > 0 && (
              <PictureTray
                api={api}
                document={document}
                source={source?.text ?? ""}
                onInsert={(picture) => insertPictures([picture])}
                onRemoved={async () => {
                  state.setDocument(await api.document(name));
                  void state.compile();
                }}
              />
            )}
            {source && (
              <Suspense fallback={<div className="skeleton tall" />}>
                <LatexEditor
                  key={source.file}
                  value={source.text}
                  onChange={state.type}
                  problems={problems}
                  goal={goal}
                  figures={figures}
                  pictures={document.pictures.map((p) => p.name)}
                  entries={entries}
                  onLocate={(line) => void locate(line)}
                  onReady={(view) => (editor.current = view)}
                />
              </Suspense>
            )}
          </div>
        )}
        {showsPages && (
          <div className="pages-pane">
            {compiled?.pdf_at ? (
              <>
                <DocumentPages
                  api={api}
                  document={document}
                  zoom={ZOOMS[zoom]!}
                  mark={mark}
                  onPick={(page, x, y) => void findSource(page, x, y)}
                />
                <p className="hint pages-hint">
                  {t("Double-click on a page to go to its source. In the source, Ctrl+Enter shows the line on the page.")}
                </p>
                <div className="zoom" role="group" aria-label={t("Size of the pages")}>
                  <button type="button" className="icon-button" aria-label={t("Smaller")} disabled={zoom === 0} onClick={() => setZoom(zoom - 1)}>
                    <ZoomOut size={15} aria-hidden="true" />
                  </button>
                  <button type="button" className="icon-button" aria-label={t("Larger")} disabled={zoom === ZOOMS.length - 1} onClick={() => setZoom(zoom + 1)}>
                    <ZoomIn size={15} aria-hidden="true" />
                  </button>
                </div>
              </>
            ) : (
              <p className="hint document-wait">
                {busy ? <Spinner /> : null}
                {busy
                  ? t("Making the PDF…")
                  : byAgent && !compiled
                    ? t("This document has no PDF yet. The agent compiles the documents, as chosen in the settings.")
                    : t("This document has no PDF yet: fix the errors below.")}
              </p>
            )}
          </div>
        )}
      </div>
      <Problems
        problems={compiled?.problems ?? []}
        onOpen={(file, line) => void goTo(file, line)}
        onAsk={() => onAsk(t("Fix the problems of the document {name}.", { name }))}
      />
    </section>
  );
}

/** Item of a menu that downloads a file. */
function FileItem({ href, name, hint }: { href: string; name: string; hint: string }) {
  return (
    <DropdownMenu.Item asChild className="menu-item">
      <a href={href}>
        <span className="menu-text">{name}</span>
        <small>{hint}</small>
      </a>
    </DropdownMenu.Item>
  );
}

function State({ document, busy }: { document: TextDocument; busy: boolean }) {
  const errors = document.compiled?.problems.filter((p) => p.level === "error").length ?? 0;
  return (
    <span className="document-state" role="status" data-tone={busy ? undefined : errors ? "bad" : "good"}>
      {busy ? (
        <>
          <Spinner size={13} />
          {t("Updating…")}
        </>
      ) : errors ? (
        <>
          <CircleAlert size={14} aria-hidden="true" />
          {count(errors, "{n} error", "{n} errors")}
        </>
      ) : (
        document.compiled && (
          <>
            <CircleCheck size={14} aria-hidden="true" />
            {t("Up to date")}
          </>
        )
      )}
    </span>
  );
}

interface SourceBarProps {
  api: ProjectApi;
  document: TextDocument;
  file: string;
  figures: string[];
  onFile: (file: string) => void;
  onInsert: (text: string) => void;
  onPictures: (files: File[]) => void;
  onFiles: (files: File[]) => void;
  /** Whether the pictures of the document are shown. */
  tray: boolean;
  onTray: (shown: boolean) => void;
  onChanged: () => Promise<void>;
}

/** File that is shown, and what can be added to the document. */
function SourceBar({ api, document, file, figures, onFile, onInsert, onPictures, onFiles, tray, onTray, onChanged }: SourceBarProps) {
  const { confirm, report } = useShared();
  const picker = useRef<HTMLInputElement>(null);
  const snippets = document.kind === "slides" ? [SLIDE, ...SNIPPETS.slice(1)] : SNIPPETS;
  const remove = async () => {
    const agreed = await confirm({
      title: t("Delete the file {name}?", { name: file }),
      text: t("A text can be taken back from the former versions of the document."),
      action: t("Delete"),
      danger: true,
    });
    if (!agreed) return;
    onFile(document.main);
    await api.removeSource(document.name, file).then(onChanged).catch(report);
  };
  return (
    <div className="source-bar">
      <select aria-label={t("File")} value={file} onChange={(e) => onFile(e.target.value)}>
        {document.files.filter((f) => f.text).map(({ name }) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      {file && file !== document.main && (
        <button type="button" className="icon-button" aria-label={t("Delete this file")} onClick={() => void remove()}>
          <Trash2 size={15} aria-hidden="true" />
        </button>
      )}
      <span className="space" />
      {document.pictures.length > 0 && (
        <IconButton
          icon={Images}
          label={tray ? t("Hide the pictures of the document") : t("Show the pictures of the document")}
          aria-pressed={tray}
          onClick={() => onTray(!tray)}
        />
      )}
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={PICTURES}
        onChange={(e) => {
          onPictures([...(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
      <Menu
        trigger={
          <button type="button" className="button quiet small">
            <ImagePlus size={15} aria-hidden="true" />
            {t("Insert")}
          </button>
        }
      >
        <MenuItem icon={ImagePlus} onSelect={() => picker.current?.click()}>
          {t("Picture or PDF…")}
        </MenuItem>
        <MenuLine />
        {figures.length > 0 && <MenuTitle>{t("Figures of the project")}</MenuTitle>}
        {figures.map((figure) => (
          <DropdownMenu.Item
            key={figure}
            className="menu-item"
            onSelect={() => void api.passage(document.name, figure).then(({ text }) => onInsert(text), report)}
          >
            <span className="thumb small">
              <img src={api.exportUrl(figure, "png", null)} alt="" loading="lazy" />
            </span>
            <span className="menu-text">{figure}</span>
          </DropdownMenu.Item>
        ))}
        {figures.length > 0 && <MenuLine />}
        {snippets.map(({ name, text }) => (
          <MenuItem key={name} onSelect={() => onInsert(text)}>
            {t(name)}
          </MenuItem>
        ))}
      </Menu>
      <FilePicker icon={FilePlus2} label={t("Add files to the document")} accept={SOURCES} onPick={onFiles} />
    </div>
  );
}

interface ProblemsProps {
  problems: Problem[];
  onOpen: (file: string, line: number) => void;
  onAsk: () => void;
}

/** What LaTeX found, each at its line. Warnings alone stay folded. */
function Problems({ problems, onOpen, onAsk }: ProblemsProps) {
  const errors = problems.filter((p) => p.level === "error").length;
  const warnings = problems.length - errors;
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(errors > 0), [errors > 0]);
  if (problems.length === 0) return null;
  const sizes = [
    errors > 0 && count(errors, "{n} error", "{n} errors"),
    warnings > 0 && count(warnings, "{n} warning", "{n} warnings"),
  ];
  return (
    <details className="problems" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>
        {errors ? <CircleAlert size={14} aria-hidden="true" /> : <TriangleAlert size={14} aria-hidden="true" />}
        {sizes.filter(Boolean).join(", ")}
        <span className="space" />
        <button
          type="button"
          className="button small"
          onClick={(e) => {
            e.preventDefault();
            onAsk();
          }}
        >
          <Sparkles size={14} aria-hidden="true" />
          {t("Ask for the fix")}
        </button>
      </summary>
      <ul>
        {problems.map((problem, i) => (
          <li key={i}>
            <button
              type="button"
              className="row"
              data-level={problem.level}
              disabled={!problem.file}
              onClick={() => onOpen(problem.file, problem.line)}
            >
              {problem.level === "error" ? <CircleAlert size={14} aria-hidden="true" /> : <TriangleAlert size={14} aria-hidden="true" />}
              <span>{problem.text}</span>
              {problem.file && <small>{problem.line ? `${problem.file}:${problem.line}` : problem.file}</small>}
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}

export const describe = ({ kind, compiled }: TextDocument) =>
  [t(kindName(kind)), compiled?.pages.length ? count(compiled.pages.length, "{n} page", "{n} pages") : ""].filter(Boolean).join(" · ");

import { useCallback, useEffect, useState } from "react";
import { api, message, type AppState, type DataFile, type Project } from "./api";
import { Chat } from "./Chat";
import { DataView } from "./DataView";
import { FigureView } from "./FigureView";
import { Sidebar } from "./Sidebar";
import { useStyle } from "./style";
import { StylePanel } from "./StylePanel";
import { Welcome } from "./Welcome";

export type Selection = { kind: "figure" | "file"; name: string } | null;

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api.state().then(setState, (e) => setError(message(e)));
  }, []);
  useEffect(load, [load]);

  if (error) return <p className="fatal">{error}</p>;
  if (!state) return null;
  if (!state.project) return <Welcome state={state} onOpened={load} />;
  return (
    <Workbench
      key={state.project.root}
      state={state}
      project={state.project}
      onProject={(project) =>
        project
          ? setState({ ...state, project })
          : void api.state().then((fresh) => setState({ ...fresh, project: null }))
      }
    />
  );
}

interface WorkbenchProps {
  state: AppState;
  project: Project;
  onProject: (project: Project | null) => void;
}

function Workbench({ state, project, onProject }: WorkbenchProps) {
  const [files, setFiles] = useState<DataFile[]>([]);
  const [figures, setFigures] = useState<string[]>([]);
  const [selection, setSelection] = useState<Selection>(null);
  const [revision, setRevision] = useState(0);
  const [draft, setDraft] = useState("");

  const refresh = useCallback(async () => {
    const names = await api.figures();
    setFigures(names);
    setRevision((r) => r + 1);
    return names;
  }, []);

  useEffect(() => {
    api.files().then(setFiles, () => setFiles([]));
    refresh().then(
      (names) => names[0] && setSelection((s) => s ?? { kind: "figure", name: names[0]! }),
      () => undefined,
    );
  }, [refresh]);

  const onFigure = useCallback(
    (name: string) => {
      refresh().then(
        (names) => names.includes(name) && setSelection({ kind: "figure", name }),
        () => undefined,
      );
    },
    [refresh],
  );

  const figure = selection?.kind === "figure" ? selection.name : "";
  const [panel, setPanel] = useState<"chat" | "style">("chat");
  const [running, setRunning] = useState(false);
  const [element, setElement] = useState("");
  const onExported = useCallback(() => void refresh().catch(() => undefined), [refresh]);
  const editor = useStyle(figure, revision, onExported);
  const shown = figure ? panel : "chat";
  useEffect(() => setElement(""), [figure]);

  const onAsk = useCallback((text: string) => {
    setDraft(text);
    setPanel("chat");
  }, []);
  const onPick = useCallback((id: string) => {
    setElement(id);
    if (id) setPanel("style");
  }, []);

  const { undo, redo } = editor;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      const typing = target.closest("textarea, [contenteditable], .cm-editor, input:not([type=range])");
      if (shown !== "style" || typing || !(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z") return;
      e.preventDefault();
      if (e.shiftKey) redo();
      else undo();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shown, undo, redo]);

  return (
    <div className="workbench">
      <Sidebar
        project={project}
        files={files}
        figures={figures}
        revision={revision}
        selection={selection}
        onSelect={setSelection}
        onProject={onProject}
      />
      <main className="stage">
        {figure && (
          <FigureView
            key={figure}
            name={figure}
            templates={state.templates}
            revision={revision}
            onChanged={refresh}
            onAsk={onAsk}
            editor={editor}
            selected={element}
            onSelect={onPick}
          />
        )}
        {selection?.kind === "file" && <DataView key={selection.name} path={selection.name} />}
        {!selection && <EmptyStage count={files.length} onAsk={onAsk} />}
      </main>
      <aside className="side" aria-label="Conversation et style">
        <div className="side-tabs" role="tablist">
          <button role="tab" aria-selected={shown === "chat"} onClick={() => setPanel("chat")}>
            Conversation
            {running && shown !== "chat" && <i className="dot" title="Claude travaille" />}
          </button>
          <button
            role="tab"
            aria-selected={shown === "style"}
            disabled={!figure}
            onClick={() => setPanel("style")}
          >
            Style
          </button>
        </div>
        {shown === "style" && (
          <StylePanel key={figure} editor={editor} selected={element} onSelect={setElement} />
        )}
        <Chat
          project={project}
          figure={figure}
          draft={draft}
          onDraft={setDraft}
          onFigure={onFigure}
          hidden={shown !== "chat"}
          onRunning={setRunning}
        />
      </aside>
    </div>
  );
}

const SUGGESTIONS = [
  "Décris-moi ces données et propose trois figures utiles.",
  "Compare les groupes entre eux et montre l'incertitude.",
  "Trace la relation entre deux mesures, une couleur par catégorie.",
];

function EmptyStage({ count, onAsk }: { count: number; onAsk: (text: string) => void }) {
  return (
    <div className="empty">
      <h1>Aucune figure pour l'instant</h1>
      <p>
        {count === 0
          ? "Ce dossier ne contient aucun fichier de données lisible."
          : `${count} fichier${count > 1 ? "s" : ""} dans ce dossier. Ouvre-les à gauche, ou demande une figure à droite.`}
      </p>
      {count > 0 && (
        <ul className="suggestions">
          {SUGGESTIONS.map((text) => (
            <li key={text}>
              <button onClick={() => onAsk(text)}>{text}</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

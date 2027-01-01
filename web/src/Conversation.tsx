import { ArrowDown, Eye, FolderPlus, PanelLeft, PanelRight, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { follow, type ChatItem, type ChatUpdate, type Choice, type Project, type ProjectApi, type Settings } from "./api";
import type { SidebarState } from "./App";
import { givenFiles, type Attachment } from "./Attachments";
import { Composer } from "./Composer";
import { count, t, type TextKey } from "./i18n";
import { Messages } from "./Messages";
import { go } from "./router";
import { useShared } from "./shared";
import { IconButton, Tip } from "./ui";

/** Tools after which the displayed figure must be read again. */
const CHANGES = new Set(["write_figure", "write_diagram", "explain_figure"]);
/** Those that write a document. Only the first one brings it to the screen. */
const WRITES = new Set(["create_document", "write_source", "edit_source", "add_picture", "compile_document"]);
const NEAR_END = 80; // pixels from the end under which new text is followed

/** Text proposed by another part of the screen. `id` grows each time. */
export interface Ask {
  text: string;
  id: number;
}

interface Draft {
  text: string;
  choice: Choice | null;
  files: Attachment[];
}
/** What was being written in each conversation, until the page is closed. */
const drafts = new Map<string, Draft>();

interface Props {
  project: Project;
  /** Empty before the first message. */
  id: string;
  api: ProjectApi;
  files: number | null;
  figure: string;
  document: string;
  ask: Ask;
  sidebar: SidebarState;
  bench: boolean;
  onBench: () => void;
  onFigure: (name: string) => void;
  onDocument: (name: string, show?: boolean) => void;
  onEdit: () => void;
}

export function Conversation(props: Props) {
  const { project, id, api, files: dataFiles, figure, document, ask, sidebar, bench, onBench, onFigure, onDocument, onEdit } = props;
  const { settings, setSettings, report } = useShared();
  const summary = project.conversations.find((c) => c.id === id);
  const { items, running, connected } = useMessages(api, id, onFigure, onDocument);

  const key = `${project.id}/${id}`;
  const [text, setText] = useState(drafts.get(key)?.text ?? "");
  const [picked, setPicked] = useState<Choice | null>(drafts.get(key)?.choice ?? null);
  const [files, setFiles] = useState<Attachment[]>(drafts.get(key)?.files ?? []);
  const choice = usable(picked ?? summary?.choice ?? null, settings.providers) ?? usual(settings);
  useEffect(() => void drafts.set(key, { text, choice: picked, files }), [key, text, picked, files]);

  const asked = useRef(ask.id);
  useEffect(() => {
    if (asked.current === ask.id) return;
    asked.current = ask.id;
    setText((now) => (now.trim() ? `${now.trimEnd()}\n${ask.text}` : ask.text));
  }, [ask]);

  const log = useRef<HTMLDivElement>(null);
  const [pinned, setPinned] = useState(true);
  const toEnd = () => {
    if (pinned) log.current?.scrollTo({ top: log.current.scrollHeight });
  };
  useEffect(toEnd, [items, running, pinned]);

  const send = async (attach: boolean) => {
    const body = { text, ...choice, figure, document, attach_image: attach, files: givenFiles(files) };
    setPinned(true);
    try {
      const created = id ? await api.send(id, body) : await api.start(body);
      // the server starts the next conversations with this choice
      setSettings((now) => now && withChoice(now, choice));
      if (created) {
        drafts.delete(key);
        return go(project.id, created.id, true);
      }
      setText("");
      setPicked(null);
      setFiles([]);
    } catch (e) {
      report(e);
    }
  };

  const isOpen = project.mode === "open";
  const Shield = isOpen ? Eye : ShieldCheck;
  return (
    <section className="conversation" aria-label={t("Conversation")}>
      <header className="bar">
        {!sidebar.open && (
          <IconButton icon={PanelLeft} label={t("Show the sidebar (Ctrl+B)")} onClick={sidebar.toggle} />
        )}
        <button type="button" className="of" title={t("Project settings")} onClick={onEdit}>
          {project.name}
        </button>
        <h1 title={summary?.title}>{summary?.title || t("New conversation")}</h1>
        <Tip
          text={
            isOpen
              ? t("The agent can read samples of the data and see the figures.")
              : t("The agent receives the names of files and fields, the types, statistics and the numbers computed by the scripts, never the text values.")
          }
        >
          <button type="button" className="button quiet small privacy" data-mode={project.mode} onClick={onEdit}>
            <Shield size={14} aria-hidden="true" />
            {isOpen ? t("Open") : t("Protected")}
          </button>
        </Tip>
        <IconButton
          icon={PanelRight}
          label={bench ? t("Hide the figures and the data") : t("Show the figures and the data")}
          aria-pressed={bench}
          onClick={onBench}
        />
      </header>
      <div
        className="log"
        ref={log}
        onLoadCapture={toEnd} // a picture takes its height once it is loaded
        onScroll={(e) => {
          const box = e.currentTarget;
          setPinned(box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_END);
        }}
      >
        {id ? (
          <Messages
            items={items}
            running={running}
            api={api}
            onFigure={onFigure}
            onDocument={onDocument}
            fileUrl={(name) => api.fileUrl(id, name)}
            onDecide={(index, allow) => api.decide(id, index, allow)}
          />
        ) : (
          <Start files={dataFiles} project={project} onPick={setText} />
        )}
      </div>
      <div className="write">
        {!pinned && id && (
          <button
            type="button"
            className="to-end"
            aria-label={t("Go to the end")}
            onClick={() => log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" })}
          >
            <ArrowDown size={16} aria-hidden="true" />
          </button>
        )}
        {!connected && <p className="error-text">{t("Connection lost, trying again.")}</p>}
        <Composer
          text={text}
          onText={setText}
          files={files}
          onFiles={setFiles}
          focus={ask.id}
          choice={choice}
          onChoice={setPicked}
          running={running}
          shown={document || figure}
          attachable={figure !== "" && !isOpen}
          onSend={send}
          onStop={() => void api.stop(id).catch(report)}
        />
      </div>
    </section>
  );
}

type Providers = ReturnType<typeof useShared>["settings"]["providers"];

/** The provider of a former message may have been removed or turned off since. */
export const usable = (choice: Choice | null, providers: Providers) =>
  choice && providers.some((p) => p.id === choice.provider && p.enabled) ? choice : null;

/** Choice of the last message. */
export function usual({ provider, providers }: { provider: string; providers: Providers }): Choice {
  const found = providers.find((p) => p.id === provider);
  return { provider, model: found?.model ?? "", effort: found?.effort ?? "" };
}

export const withChoice = (settings: Settings, { provider, model, effort }: Choice): Settings => ({
  ...settings,
  provider,
  providers: settings.providers.map((p) => (p.id === provider ? { ...p, model, effort } : p)),
});

/** Messages of a conversation, followed as they are written. */
function useMessages(
  api: ProjectApi,
  id: string,
  onFigure: (name: string) => void,
  onDocument: (name: string, show?: boolean) => void,
) {
  const [items, setItems] = useState<ChatItem[]>([]);
  const [running, setRunning] = useState(false);
  const [connected, setConnected] = useState(true);
  useEffect(() => {
    if (!id) return;
    const onUpdate = (update: ChatUpdate, first: boolean) => {
      setItems((previous) => {
        const next = previous.slice(0, update.count);
        for (const item of update.items) next[item.index] = item;
        return next;
      });
      setRunning(update.running);
      const last = update.items.findLast((i) => CHANGES.has(i.tool) && i.status !== "running");
      if (last && !first) onFigure(last.figure);
      const written = update.items.findLast((i) => WRITES.has(i.tool) && i.status === "ok");
      if (written && !first) onDocument(written.document, written.tool === "create_document");
    };
    return follow(api.eventsUrl(id), onUpdate, setConnected);
  }, [api, id, onFigure, onDocument]);
  return { items, running, connected };
}

const SUGGESTIONS: TextKey[] = [
  "Describe these data and suggest three useful figures.",
  "Compare the groups with each other and show the uncertainty.",
  "Plot the relation between two measurements, one colour per category.",
];

const DRAWINGS: TextKey[] = [
  "Draw the architecture of my system: a load balancer, three services and a database.",
  "Draw the steps of my method, from the collection of the measurements to the model.",
];

interface StartProps {
  files: number | null;
  project: Project;
  onPick: (text: string) => void;
}

function Start({ files, project, onPick }: StartProps) {
  const { addFolder } = useShared();
  const folders = project.folders.length + (project.own ? 0 : 1);
  return (
    <div className="start">
      <h2>{t("What do you want to show?")}</h2>
      <p>
        {t("Describe the figure or the analysis you want. The agent writes the script, runs it and fixes the layout defects.")}
      </p>
      <p className="muted">
        {files === 0
          ? t("This project has no data yet. Diagrams and documents need none; a plot needs a folder that holds your files.")
          : files !== null &&
            `${count(files, "{n} data file", "{n} data files")} · ${count(folders, "{n} folder", "{n} folders")}`}
      </p>
      {files === 0 && (
        <button type="button" className="button" onClick={() => addFolder(project)}>
          <FolderPlus size={15} aria-hidden="true" />
          {t("Add a folder")}
        </button>
      )}
      {files !== null && (
        <ul>
          {(files === 0 ? DRAWINGS : SUGGESTIONS).map((text) => (
            <li key={text}>
              <button type="button" onClick={() => onPick(t(text))}>
                {t(text)}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

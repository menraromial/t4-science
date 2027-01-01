import { ChevronDown, Folder, FolderX, PanelLeft, PenLine, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { api, projectApi, type Choice, type Project } from "./api";
import type { SidebarState } from "./App";
import { givenFiles, type Attachment } from "./Attachments";
import { Composer } from "./Composer";
import { usable, usual, withChoice } from "./Conversation";
import { ago, count, t } from "./i18n";
import { ProjectMenu } from "./ProjectMenu";
import { go } from "./router";
import { useShared } from "./shared";
import { IconButton, Menu, MenuChoice, MenuTitle } from "./ui";

interface Props {
  projects: Project[];
  sidebar: SidebarState;
  onCreate: () => void;
  onEdit: (project: Project) => void;
}

/** First screen: the projects, and a message box that starts a new one. */
export function Home({ projects, sidebar, onCreate, onEdit }: Props) {
  const recent = [...projects].sort((a, b) => lastUse(b) - lastUse(a));
  return (
    <div className="home">
      {!sidebar.open && (
        <IconButton className="home-toggle" icon={PanelLeft} label={t("Show the sidebar (Ctrl+B)")} onClick={sidebar.toggle} />
      )}
      <div className="home-scroll">
        <div className="home-inner">
          {projects.length === 0 ? (
            <div className="home-empty">
              <span className="badge-icon">
                <PenLine size={24} aria-hidden="true" />
              </span>
              <h1>{t("What do you want to make?")}</h1>
              <p>
                {t(
                  "Describe a diagram, a figure or a document below. The project is created by itself, the agent gives it a title, and you can add folders later.",
                )}
              </p>
              <button type="button" className="button" onClick={onCreate}>
                <Plus size={16} aria-hidden="true" />
                {t("Start from a folder of data")}
              </button>
            </div>
          ) : (
            <>
              <header className="home-head">
                <h1>{t("Your projects")}</h1>
                <button type="button" className="button primary" onClick={onCreate}>
                  <Plus size={16} aria-hidden="true" />
                  {t("New project")}
                </button>
              </header>
              <ul className="cards">
                {recent.map((project) => (
                  <Card key={project.id} project={project} onEdit={onEdit} />
                ))}
              </ul>
            </>
          )}
        </div>
      </div>
      <Beginning projects={recent.filter((p) => p.available)} />
    </div>
  );
}

interface Draft {
  text: string;
  files: Attachment[];
  choice: Choice | null;
}
const EMPTY: Draft = { text: "", files: [], choice: null };
/** What was being written here, until the page is closed. */
let kept = EMPTY;

/** First message of a project that does not exist yet, or of a conversation in another one. */
function Beginning({ projects }: { projects: Project[] }) {
  const { settings, setSettings, report } = useShared();
  const [draft, setDraft] = useState(kept);
  const [target, setTarget] = useState("");
  useEffect(() => void (kept = draft), [draft]);
  const change = (part: (now: Draft) => Partial<Draft>) => setDraft((now) => ({ ...now, ...part(now) }));
  const choice = usable(draft.choice, settings.providers) ?? usual(settings);
  const chosen = projects.find((p) => p.id === target);

  const send = async () => {
    const files = givenFiles(draft.files);
    const figure = chosen?.figures[0] ?? ""; // the latest, which its screen also opens on
    const body = { text: draft.text, ...choice, figure, document: "", attach_image: false, files };
    try {
      const begun = chosen
        ? { project: chosen.id, conversation: (await projectApi(chosen.id).start(body)).id }
        : await api.begin(body);
      // the server starts the next conversations with this choice
      setSettings((now) => now && withChoice(now, choice));
      kept = EMPTY;
      setDraft(EMPTY);
      go(begun.project, begun.conversation);
    } catch (e) {
      report(e);
    }
  };

  const destination = (
    <Menu
      align="start"
      side="top"
      trigger={
        <button type="button" className="button quiet small destination" title={t("Where this message goes")}>
          {chosen ? <Folder size={14} aria-hidden="true" /> : <Plus size={14} aria-hidden="true" />}
          <span className="label">{chosen?.name ?? t("New project")}</span>
          <ChevronDown size={13} aria-hidden="true" />
        </button>
      }
    >
      <MenuTitle>{t("Where this message goes")}</MenuTitle>
      <MenuChoice
        value={chosen?.id ?? ""}
        options={[
          { value: "", label: t("New project"), hint: t("The agent gives it a title") },
          ...projects.map((p) => ({ value: p.id, label: p.name })),
        ]}
        onChange={setTarget}
      />
    </Menu>
  );
  return (
    <div className="write">
      <Composer
        text={draft.text}
        onText={(next) => change((now) => ({ text: next(now.text) }))}
        files={draft.files}
        onFiles={(next) => change((now) => ({ files: next(now.files) }))}
        focus={0}
        choice={choice}
        onChoice={(picked) => change(() => ({ choice: picked }))}
        running={false}
        shown=""
        attachable={false}
        before={projects.length > 0 && destination}
        placeholder={t("Describe a diagram, a figure or a document")}
        onSend={send}
        onStop={() => undefined}
      />
    </div>
  );
}

const lastUse = (project: Project) => Math.max(project.opened, project.conversations[0]?.updated ?? 0);

function Card({ project, onEdit }: { project: Project; onEdit: (project: Project) => void }) {
  const { state } = useShared();
  const { exportUrl } = projectApi(project.id);
  const { available, conversations, folders, figures } = project;
  const latest = conversations[0];
  const place = project.root.replace(state.home, "~");
  return (
    <li className="card" data-missing={!available}>
      <div className="mosaic" data-count={figures.length} aria-hidden="true">
        {figures.map((name) => (
          <img
            key={name}
            src={exportUrl(name, "png", Math.round(latest?.updated ?? 0))}
            alt=""
            loading="lazy"
            onError={(e) => (e.currentTarget.hidden = true)}
          />
        ))}
        {figures.length === 0 && (available ? <MiniChart /> : <FolderX size={26} />)}
      </div>
      <div className="card-text">
        {available ? (
          <a href={`#/p/${project.id}${latest ? `/c/${latest.id}` : ""}`}>{project.name}</a>
        ) : (
          <strong>{project.name}</strong>
        )}
        <span className="place" title={project.root}>
          {available ? place : t("This folder is not there any more: {path}", { path: place })}
        </span>
        <small>
          {[
            conversations.length > 0 && count(conversations.length, "{n} conversation", "{n} conversations"),
            folders.length > 0 && count(folders.length + (project.own ? 0 : 1), "{n} folder", "{n} folders"),
            ago(lastUse(project), "long"),
          ]
            .filter(Boolean)
            .join(" · ")}
        </small>
      </div>
      <ProjectMenu project={project} onEdit={onEdit} />
    </li>
  );
}

/** Drawing of a project that has no figure yet. */
const MiniChart = () => (
  <svg viewBox="0 0 120 60" width="120" height="60">
    <path d="M12 6V52H112" />
    <path className="curve" d="M16 46C34 44 40 30 54 30S76 14 106 12" />
    <path className="curve second" d="M16 48C40 46 56 44 70 36S92 30 106 28" />
  </svg>
);

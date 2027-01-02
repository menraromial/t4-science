import { ChevronDown, Folder, PanelLeft, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { api, projectApi, type Choice, type Project } from "./api";
import type { SidebarState } from "./App";
import { givenFiles, type Attachment } from "./Attachments";
import { Composer } from "./Composer";
import { usable, usual, withChoice } from "./choice";
import { ago, count, t } from "./i18n";
import { ProjectMenu } from "./ProjectMenu";
import { go, goToFigure } from "./router";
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
              <MiniPlot className="home-plot" />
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
              <ul>
                {recent.map((project) => (
                  <Band key={project.id} project={project} onEdit={onEdit} />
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

/** A project: what it is on the left, its latest figures on the right. */
function Band({ project, onEdit }: { project: Project; onEdit: (project: Project) => void }) {
  const { state } = useShared();
  const { exportUrl } = projectApi(project.id);
  const { available, conversations, folders, figures } = project;
  const latest = conversations[0];
  const place = project.root.replace(state.home, "~");
  return (
    <li className="band" data-missing={!available}>
      <div className="band-text">
        {available ? (
          <a className="band-name" href={`#/p/${project.id}${latest ? `/c/${latest.id}` : ""}`}>
            {project.name}
          </a>
        ) : (
          <strong className="band-name">{project.name}</strong>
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
      <div className="band-figures">
        {figures.map((name) => (
          <button
            key={name}
            type="button"
            className="band-figure"
            title={t("Open the figure {name}", { name })}
            onClick={() => goToFigure(project.id, latest?.id ?? "", name)}
          >
            <span className="paper-tile">
              <img
                src={exportUrl(name, "png", Math.round(latest?.updated ?? 0))}
                alt=""
                loading="lazy"
                decoding="async"
                onError={(e) => (e.currentTarget.hidden = true)}
              />
            </span>
            <small>{name}</small>
          </button>
        ))}
        {available && figures.length === 0 && (
          <p className="band-none">
            <MiniPlot />
            {t("No figure yet")}
          </p>
        )}
      </div>
      <ProjectMenu project={project} onEdit={onEdit} />
    </li>
  );
}

/** Drawing of what has no figure yet. */
const MiniPlot = ({ className = "" }: { className?: string }) => (
  <svg className={`mini-plot ${className}`} viewBox="0 0 120 60" width="96" height="48" aria-hidden="true">
    <path d="M12 4V52H114M9 40H12M9 28H12M9 16H12M36 52V55M60 52V55M84 52V55M108 52V55" />
    <path className="curve" d="M12 50C38 49 44 40 56 27S82 10 112 8" />
    <path className="curve second" d="M12 51C46 49 64 43 80 33S100 25 112 23" />
  </svg>
);

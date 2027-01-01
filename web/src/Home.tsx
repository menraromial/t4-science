import { FolderPlus, FolderX, PanelLeft, Plus } from "lucide-react";
import { projectApi, type Project } from "./api";
import type { SidebarState } from "./App";
import { ago, count, t } from "./i18n";
import { ProjectMenu } from "./ProjectMenu";
import { useShared } from "./shared";
import { IconButton } from "./ui";

interface Props {
  projects: Project[];
  sidebar: SidebarState;
  onCreate: () => void;
  onEdit: (project: Project) => void;
}

/** First screen: nothing is opened until a project is chosen. */
export function Home({ projects, sidebar, onCreate, onEdit }: Props) {
  const recent = [...projects].sort((a, b) => lastUse(b) - lastUse(a));
  return (
    <div className="home">
      {!sidebar.open && (
        <IconButton className="home-toggle" icon={PanelLeft} label={t("Show the sidebar (Ctrl+B)")} onClick={sidebar.toggle} />
      )}
      <div className="home-inner">
        {projects.length === 0 ? (
          <div className="home-empty">
            <span className="badge-icon">
              <FolderPlus size={24} aria-hidden="true" />
            </span>
            <h1>{t("Create your first project")}</h1>
            <p>
              {t(
                "A project groups the folders that hold your data. The figures go into a subfolder named t4-figures, and your files are not modified.",
              )}
            </p>
            <button type="button" className="button primary big" onClick={onCreate}>
              <Plus size={16} aria-hidden="true" />
              {t("New project")}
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
            folders.length > 0 && count(folders.length + 1, "{n} folder", "{n} folders"),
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

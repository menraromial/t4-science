import {
  ChevronRight,
  Ellipsis,
  FolderPlus,
  House,
  PanelLeft,
  Search,
  Pencil,
  Settings as Gear,
  SquarePen,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { projectApi, type ConversationSummary, type Project } from "./api";
import { ago, count, t } from "./i18n";
import { ProjectMenu } from "./ProjectMenu";
import { go, type Route } from "./router";
import { useShared } from "./shared";
import { IconButton, Menu, MenuItem, Spinner } from "./ui";
import { UpdateButton } from "./Update";

const SHOWN = 6;

interface Props {
  projects: Project[];
  route: Route;
  unread: ReadonlySet<string>;
  onHide: () => void;
  onFind: () => void;
  onCreate: () => void;
  onEdit: (project: Project) => void;
}

export function Sidebar({ projects, route, unread, onHide, onFind, onCreate, onEdit }: Props) {
  const { configure } = useShared();
  return (
    <nav className="sidebar" aria-label={t("Projects")}>
      <div className="sidebar-inner">
        <header className="sidebar-head">
          <a className="brand" href="#/">
            <img src="/icon.svg" alt="" width={20} height={20} />
            T4 Science
          </a>
          <IconButton icon={PanelLeft} label={t("Hide the sidebar (Ctrl+B)")} onClick={onHide} />
        </header>
        <button type="button" className="row" onClick={onFind}>
          <Search size={16} aria-hidden="true" />
          {t("Search")}
          <small>Ctrl K</small>
        </button>
        <a className="row" href="#/" aria-current={route.project ? undefined : "page"}>
          <House size={16} aria-hidden="true" />
          {t("Home")}
        </a>
        <div className="sidebar-title">
          <h2>{t("Projects")}</h2>
          <IconButton icon={FolderPlus} label={t("New project")} onClick={onCreate} />
        </div>
        <div className="sidebar-list">
          {projects.length === 0 && (
            <button type="button" className="row muted" onClick={onCreate}>
              <FolderPlus size={16} aria-hidden="true" />
              {t("Create a first project")}
            </button>
          )}
          {projects.map((project) => (
            <ProjectRow key={project.id} project={project} route={route} unread={unread} onEdit={onEdit} />
          ))}
        </div>
        <div className="sidebar-foot">
          <UpdateButton working={projects.some((p) => p.conversations.some((c) => c.running))} />
          <button type="button" className="row" onClick={() => configure()}>
            <Gear size={16} aria-hidden="true" />
            {t("Settings")}
          </button>
        </div>
      </div>
    </nav>
  );
}

interface ProjectRowProps {
  project: Project;
  route: Route;
  unread: ReadonlySet<string>;
  onEdit: (project: Project) => void;
}

function ProjectRow({ project, route, unread, onEdit }: ProjectRowProps) {
  const current = route.project === project.id;
  const [open, setOpen] = useState(current);
  const [all, setAll] = useState(false);
  useEffect(() => void (current && setOpen(true)), [current]);

  const { conversations } = project;
  const shown = conversations.filter((c, i) => all || i < SHOWN || c.id === route.conversation);
  const busy = conversations.some((c) => c.running);
  const fresh = conversations.some((c) => unread.has(c.id));
  const select = () => {
    if (!project.available) return;
    if (current) return setOpen(!open);
    setOpen(true);
    go(project.id, conversations[0]?.id);
  };
  return (
    <section className="project" data-open={open} data-missing={!project.available}>
      <div className="project-row">
        <button
          type="button"
          className="row"
          aria-expanded={open}
          title={project.available ? project.root : t("This folder is not there any more: {path}", { path: project.root })}
          onClick={select}
        >
          <ChevronRight className="chevron" size={14} aria-hidden="true" />
          <span className="label">{project.name}</span>
          {!open && busy && <Spinner size={13} />}
          {!open && !busy && fresh && <i className="dot" />}
        </button>
        <ProjectMenu project={project} onEdit={onEdit} />
        {project.available && (
          <IconButton
            icon={SquarePen}
            label={t("New conversation")}
            onClick={() => {
              setOpen(true);
              go(project.id);
            }}
          />
        )}
      </div>
      {open && project.available && (
        <ul className="threads">
          {conversations.length === 0 && <li className="muted nothing">{t("No conversation yet")}</li>}
          {shown.map((conversation) => (
            <Thread
              key={conversation.id}
              project={project}
              conversation={conversation}
              current={route.conversation === conversation.id}
              unread={unread.has(conversation.id)}
            />
          ))}
          {conversations.length > SHOWN && (
            <li>
              <button type="button" className="row muted" onClick={() => setAll(!all)}>
                {all ? t("Show less") : count(conversations.length - SHOWN, "{n} more", "{n} more")}
              </button>
            </li>
          )}
        </ul>
      )}
    </section>
  );
}

interface ThreadProps {
  project: Project;
  conversation: ConversationSummary;
  current: boolean;
  unread: boolean;
}

function Thread({ project, conversation, current, unread }: ThreadProps) {
  const { confirm, report } = useShared();
  const [naming, setNaming] = useState(false);
  const { id, title, running, waiting, updated } = conversation;
  const requests = projectApi(project.id);

  const rename = (wanted: string) => {
    setNaming(false);
    if (wanted.trim() && wanted !== title) requests.rename(id, wanted).catch(report);
  };
  const remove = async () => {
    const yes = await confirm({
      title: t("Delete this conversation?"),
      text: t("The messages are lost. The figures stay in the project."),
      action: t("Delete"),
      danger: true,
    });
    if (!yes) return;
    if (current) go(project.id, "", true);
    await requests.remove(id).catch(report);
  };

  if (naming) {
    return (
      <li>
        <input
          className="rename"
          aria-label={t("Name of the conversation")}
          defaultValue={title}
          maxLength={120}
          autoFocus
          onFocus={(e) => e.currentTarget.select()}
          onBlur={(e) => rename(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") rename(e.currentTarget.value);
            if (e.key === "Escape") setNaming(false);
          }}
        />
      </li>
    );
  }
  return (
    <li className="thread" data-unread={unread}>
      <a
        className="row"
        href={`#/p/${project.id}/c/${id}`}
        title={title}
        aria-current={current ? "page" : undefined}
        onDoubleClick={() => setNaming(true)}
      >
        <span className="label">{title || t("Untitled")}</span>
        {waiting ? (
          <span className="needs-you">{t("Your answer")}</span>
        ) : running ? (
          <Spinner size={13} />
        ) : unread ? (
          <i className="dot" title={t("New answer")} />
        ) : (
          <time>{ago(updated)}</time>
        )}
      </a>
      <Menu
        align="start"
        trigger={
          <button type="button" className="icon-button" aria-label={t("Actions on {name}", { name: title })}>
            <Ellipsis size={16} aria-hidden="true" />
          </button>
        }
      >
        <MenuItem icon={Pencil} onSelect={() => window.setTimeout(() => setNaming(true))}>
          {t("Rename")}
        </MenuItem>
        <MenuItem icon={Trash2} danger onSelect={() => void remove()}>
          {t("Delete")}
        </MenuItem>
      </Menu>
    </li>
  );
}

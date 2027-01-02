import { FolderPlus, House, MessageSquare, Monitor, Moon, PanelLeft, Settings as Gear, SquareChartGantt, SquarePen, Sun } from "lucide-react";
import { Tooltip } from "radix-ui";
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { api, follow, message, projectApi, type AppState, type Project, type Settings } from "./api";
import { usual } from "./choice";
import type { Command } from "./commands";
import { useUpdates } from "./desktop";
import { Finder } from "./Finder";
import { Guard } from "./Guard";
import { Home } from "./Home";
import { setLanguage, t } from "./i18n";
import { later } from "./later";
import { remember, remembered } from "./remember";
import { go, useRoute } from "./router";
import { setKitFont } from "./figureStyle";
import { SECTIONS } from "./settings/sections";
import { useAgentVersions } from "./agentVersions";
import { SharedContext, useCatalogs, type Question, type Section, type Shared } from "./shared";
import { Sidebar } from "./Sidebar";
import { applyTheme } from "./theme";
import { Confirm, Resizer } from "./ui";

const ProjectScreen = later(() => import("./ProjectScreen").then((m) => m.ProjectScreen));
const ProjectDialog = later(() => import("./ProjectDialog").then((m) => m.ProjectDialog));
const AddFolderDialog = later(() => import("./ProjectDialog").then((m) => m.AddFolderDialog));
const SettingsDialog = later(() => import("./settings/SettingsDialog").then((m) => m.SettingsDialog));
// the page opens on a project: its screen comes while the server answers
if (window.location.hash.startsWith("#/p/")) ProjectScreen.load().catch(() => undefined);

const SIDEBAR = { min: 200, max: 420, usual: 268 };
const ERROR_SECONDS = 6;

/** Project being edited, or "new". */
type Editing = Project | "new" | null;

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(true);
  const [section, setSection] = useState<Section | null>(null);
  const [editing, setEditing] = useState<Editing>(null);
  const [growing, setGrowing] = useState<Project | null>(null);
  const [question, setQuestion] = useState<(Question & { answer: (yes: boolean) => void }) | null>(null);
  const [notice, setNotice] = useState("");
  const [finding, setFinding] = useState(false);
  const catalogs = useCatalogs();
  const agents = useAgentVersions();
  const updates = useUpdates();
  const route = useRoute();
  const sidebar = useSidebar();
  const unread = useUnread(projects, route.conversation);

  useEffect(() => {
    Promise.all([api.state(), api.settings()]).then(
      ([found, saved]) => {
        setState(found);
        setSettings(saved);
      },
      (e) => setError(message(e)),
    );
    return follow<Project[]>("/api/events", setProjects, setConnected);
  }, []);

  const reload = useCallback(() => api.state().then(setState), []);
  // an agent or another window can change the figure styles
  const styles = projects?.[0]?.styles;
  const known = useRef(styles);
  useEffect(() => {
    if (known.current !== undefined && styles !== known.current) reload().catch(() => undefined);
    known.current = styles;
  }, [styles, reload]);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), ERROR_SECONDS * 1000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const theme = settings?.theme;
  useEffect(() => void (theme && applyTheme(theme)), [theme]);

  const project = projects?.find((p) => p.id === route.project);
  const opened = project?.available ? project.id : "";
  const shared = useMemo<Shared | null>(
    () =>
      state && settings && projects && {
        state,
        reload,
        settings,
        setSettings,
        catalogs,
        agents,
        updates,
        configure: (wanted = "general") => setSection(wanted),
        projects,
        current: opened,
        addFolder: setGrowing,
        start: async (id, text, files, document = "") => {
          const body = { text, ...usual(settings), figure: "", document, attach_image: false, files };
          const created = await projectApi(id).start(body);
          setSection(null);
          go(id, created.id);
        },
        confirm: (asked) => new Promise((answer) => setQuestion({ ...asked, answer })),
        report: (e) => setNotice(message(e)),
      },
    [state, reload, settings, projects, opened, catalogs, agents, updates],
  );

  // a project or a conversation that has been removed
  const gone =
    projects !== null &&
    ((route.project && !project?.available) ||
      (route.conversation && !project?.conversations.some((c) => c.id === route.conversation)));
  useEffect(() => {
    if (!gone) return;
    // the list can arrive a little after the answer that creates a conversation
    const timer = window.setTimeout(() => go(opened, "", true), 800);
    return () => window.clearTimeout(timer);
  }, [gone, opened]);

  useEffect(() => {
    if (opened) api.openProject(opened).catch(() => undefined);
  }, [opened]);

  const ready = error !== "" || shared !== null;
  useEffect(() => {
    if (!ready) return;
    // the drawing of index.html, which waits for the first screen
    document.getElementById("boot")?.remove();
    // the other screens then open without waiting
    const timer = window.setTimeout(() => {
      for (const part of [ProjectScreen, ProjectDialog, AddFolderDialog, SettingsDialog]) part.load().catch(() => undefined);
    }, 600);
    return () => window.clearTimeout(timer);
  }, [ready]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "k") return;
      e.preventDefault();
      // over a dialog, which would stay below, there is nothing to go to
      if (!document.querySelector("[role=dialog], [role=alertdialog][data-state]")) setFinding(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (error) return <p className="fatal">{error}</p>;
  if (!shared || !projects) return null;
  setLanguage(shared.settings.language);
  setKitFont(shared.settings.kit_font);
  document.title = project ? `${project.name} - T4 Science` : "T4 Science";

  const themed = (wanted: Settings["theme"]) => () =>
    void api.setPreferences({ theme: wanted }).then(setSettings, shared.report);
  const commands = (): Command[] => [
    ...(project?.available
      ? [{ group: "Actions", icon: SquarePen, name: t("New conversation"), hint: project.name, run: () => go(project.id) } as const]
      : []),
    ...projects.flatMap((p) =>
      p.available
        ? [{ group: "Projects", icon: SquareChartGantt, name: p.name, run: () => go(p.id, p.conversations[0]?.id) } as const]
        : [],
    ),
    ...projects.flatMap((p) =>
      p.available
        ? p.conversations.map(
            (c) =>
              ({
                group: "Conversations",
                icon: MessageSquare,
                name: c.title || t("Untitled"),
                hint: p.name,
                run: () => go(p.id, c.id),
              }) as const,
          )
        : [],
    ),
    { group: "Actions", icon: FolderPlus, name: t("New project"), run: () => setEditing("new") },
    { group: "Actions", icon: House, name: t("Home"), run: () => go() },
    { group: "Actions", icon: PanelLeft, name: t("Show or hide the sidebar"), hint: "Ctrl+B", run: sidebar.toggle },
    { group: "Actions", icon: Sun, name: t("Light theme"), run: themed("light") },
    { group: "Actions", icon: Moon, name: t("Dark theme"), run: themed("dark") },
    { group: "Actions", icon: Monitor, name: t("Theme of the computer"), run: themed("system") },
    ...SECTIONS.map(
      ({ id, icon, name }) => ({ group: "Settings", icon: icon ?? Gear, name: t(name), run: () => setSection(id) }) as const,
    ),
  ];

  return (
    <SharedContext.Provider value={shared}>
      <Tooltip.Provider delayDuration={450} skipDelayDuration={200}>
        <div
          className="shell"
          data-sidebar={sidebar.open ? "open" : "closed"}
          data-moved={sidebar.moved || undefined}
          style={{ "--sidebar": `${sidebar.width}px` } as CSSProperties}
        >
          <Sidebar
            projects={projects}
            route={route}
            unread={unread}
            onHide={sidebar.toggle}
            onFind={() => setFinding(true)}
            onCreate={() => setEditing("new")}
            onEdit={setEditing}
          />
          {sidebar.open && (
            <Resizer
              label={t("Width of the sidebar")}
              value={sidebar.width}
              min={SIDEBAR.min}
              max={SIDEBAR.max}
              at={(x) => x}
              step={16}
              onChange={sidebar.resize}
            />
          )}
          <main className="main">
            <Guard of={`${route.project}/${route.conversation}`}>
              {project?.available ? (
                <ProjectScreen
                  key={project.id}
                  project={project}
                  conversation={route.conversation}
                  sidebar={sidebar}
                  onEdit={() => setEditing(project)}
                />
              ) : (
                <Home
                  projects={projects}
                  sidebar={sidebar}
                  onCreate={() => setEditing("new")}
                  onEdit={setEditing}
                />
              )}
            </Guard>
          </main>
        </div>
        {!connected && (
          <p className="toast" role="status">
            {t("Connection lost, trying again.")}
          </p>
        )}
        {notice && (
          <p className="toast error" role="alert">
            {notice}
          </p>
        )}
        {section && <SettingsDialog section={section} onSection={setSection} onClose={() => setSection(null)} />}
        {editing && (
          <ProjectDialog project={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />
        )}
        {growing && <AddFolderDialog project={growing} onClose={() => setGrowing(null)} />}
        {finding && <Finder commands={commands()} onClose={() => setFinding(false)} />}
        {question && (
          <Confirm
            question={question}
            onAnswer={(yes) => {
              question.answer(yes);
              setQuestion(null);
            }}
          />
        )}
      </Tooltip.Provider>
    </SharedContext.Provider>
  );
}

export interface SidebarState {
  open: boolean;
  /** It has been shown or hidden since the page opened: it then slides. */
  moved: boolean;
  width: number;
  toggle: () => void;
  resize: (width: number) => void;
}

function useSidebar(): SidebarState {
  const [open, setOpen] = useState(remembered("sidebar") !== "closed");
  const [width, setWidth] = useState(Number(remembered("sidebar-width")) || SIDEBAR.usual);
  const [moved, setMoved] = useState(false);
  const toggle = useCallback(() => {
    setMoved(true);
    setOpen((before) => !before);
  }, []);
  useEffect(() => remember("sidebar", open ? "open" : "closed"), [open]);
  useEffect(() => remember("sidebar-width", width), [width]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "b") return;
      e.preventDefault();
      toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggle]);
  return { open, moved, width, toggle, resize: setWidth };
}

/** Conversations whose answer ended while another screen was shown. */
function useUnread(projects: Project[] | null, current: string) {
  const [unread, setUnread] = useState<ReadonlySet<string>>(new Set());
  const working = useRef(new Set<string>());
  useEffect(() => {
    if (!projects) return;
    const all = projects.flatMap((p) => p.conversations);
    const ended = all.filter((c) => !c.running && working.current.has(c.id) && c.id !== current);
    working.current = new Set(all.filter((c) => c.running).map((c) => c.id));
    if (ended.length > 0) setUnread((before) => new Set([...before, ...ended.map((c) => c.id)]));
  }, [projects, current]);
  useEffect(() => {
    setUnread((before) => (before.has(current) ? new Set([...before].filter((id) => id !== current)) : before));
  }, [current]);
  return unread;
}

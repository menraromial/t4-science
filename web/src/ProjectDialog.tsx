import { Eye, Folder, FolderPlus, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { api, message, type Mode, type Project } from "./api";
import { grouped, styleName, widthName, widthsOf } from "./figureStyle";
import { FolderPicker } from "./FolderPicker";
import { t } from "./i18n";
import { go } from "./router";
import { useShared } from "./shared";
import { IconButton, Modal } from "./ui";

interface Props {
  /** Missing when the project is to be created. */
  project?: Project;
  onClose: () => void;
}

const nameOf = (path: string) => path.split("/").filter(Boolean).pop() ?? path;

/** Choice of a folder, added to the project at once. */
export function AddFolderDialog({ project, onClose }: { project: Project; onClose: () => void }) {
  const { report } = useShared();
  const paths = project.folders.map((f) => f.path);
  const last = paths[paths.length - 1] ?? (project.own ? "" : project.root);
  return (
    <Modal title={t("Add a folder to {name}", { name: project.name })} className="project-dialog" onClose={onClose}>
      <FolderPicker
        start={last.slice(0, last.lastIndexOf("/"))}
        onCancel={onClose}
        onPick={(path) => {
          api.changeProject(project.id, { folders: [...paths, path] }).then(onClose, report);
        }}
      />
    </Modal>
  );
}

export function ProjectDialog({ project, onClose }: Props) {
  const { state, settings } = useShared();
  const [name, setName] = useState(project?.name ?? "");
  const [folders, setFolders] = useState<string[]>(
    project ? [project.root, ...project.folders.map((f) => f.path)] : [],
  );
  const [mode, setMode] = useState<Mode>(project?.mode ?? "protected");
  const [format, setFormat] = useState(`${project?.template}/${project?.width}`);
  const [instructions, setInstructions] = useState(project?.instructions ?? "");
  const [picking, setPicking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [root = "", ...others] = folders;

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      if (project) {
        const [template, width] = format.split("/");
        await api.changeProject(project.id, { name, folders: others, mode, template, width, instructions });
      } else {
        const created = await api.createProject(folders, name);
        const changes = { mode, ...(instructions.trim() && { instructions }) };
        if (mode !== created.mode || instructions.trim()) await api.changeProject(created.id, changes);
        go(created.id);
      }
      onClose();
    } catch (e) {
      setError(message(e));
      setSaving(false);
    }
  };

  const title = project ? t("Project settings") : t("New project");
  if (picking) {
    const last = folders[folders.length - 1] ?? "";
    return (
      <Modal title={root ? t("Add a folder") : t("Choose the main folder")} className="project-dialog" onClose={onClose}>
        <FolderPicker
          start={last.slice(0, last.lastIndexOf("/"))}
          onCancel={() => setPicking(false)}
          onPick={(path) => {
            setFolders([...folders.filter((f) => f !== path), path]);
            setPicking(false);
          }}
        />
      </Modal>
    );
  }
  return (
    <Modal title={title} className="project-dialog" onClose={onClose}>
      <form
        className="dialog-body form"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="form-row">
          <h3>{t("Folders")}</h3>
          <p className="hint">
            {root
              ? t("The agent works with every folder listed here. They are only read, and the figures go into the first one, in t4-figures.")
              : t("Optional, and you can add some later. Without any, the figures go into a new folder in {place}.", {
                  place: settings.projects_place.replace(state.home, "~"),
                })}
          </p>
          <ul className="folders">
            {folders.map((path, i) => (
              <li key={path}>
                <Folder size={17} aria-hidden="true" />
                <div>
                  <strong>{nameOf(path)}</strong>
                  <small title={path}>{path.replace(state.home, "~")}</small>
                </div>
                {i === 0 && <span className="tag">{t("Main")}</span>}
                {!(project && i === 0) && (
                  <IconButton
                    icon={X}
                    label={t("Take {name} out of the project", { name: nameOf(path) })}
                    onClick={() => setFolders(folders.filter((f) => f !== path))}
                  />
                )}
              </li>
            ))}
            <li>
              <button type="button" className="row add" onClick={() => setPicking(true)}>
                <FolderPlus size={17} aria-hidden="true" />
                {root ? t("Add a folder") : t("Choose a folder")}
              </button>
            </li>
          </ul>
        </div>
        <label className="form-row">
          <h3>{t("Name")}</h3>
          <input
            maxLength={120}
            placeholder={root ? nameOf(root) : t("Left empty, the agent finds one")}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <fieldset className="form-row">
          <legend>{t("Privacy")}</legend>
          <div className="options">
            <label className="option">
              <input type="radio" name="mode" checked={mode === "protected"} onChange={() => setMode("protected")} />
              <ShieldCheck size={18} aria-hidden="true" />
              <span>
                <strong>{t("Protected")}</strong>
                <small>
                  {t("The agent receives the names of files and fields, the types, statistics and the numbers computed by the scripts, never the text values.")}
                </small>
              </span>
            </label>
            <label className="option">
              <input type="radio" name="mode" checked={mode === "open"} onChange={() => setMode("open")} />
              <Eye size={18} aria-hidden="true" />
              <span>
                <strong>{t("Open")}</strong>
                <small>
                  {t("The agent can read samples, error messages and images. They are sent to its provider.")}
                </small>
              </span>
            </label>
          </div>
        </fieldset>
        {project && (
          <label className="form-row">
            <h3>{t("Style of the new figures")}</h3>
            <select value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="/">{t("The same as the latest figure")}</option>
              {grouped(state.templates).map(({ title: group, styles }) => (
                <optgroup key={group} label={t(group)}>
                  {styles.flatMap(([id, style]) =>
                    widthsOf(style).map((width) => (
                      <option key={`${id}/${width}`} value={`${id}/${width}`}>
                        {styleName(id, style.name)}, {widthName(width)}
                      </option>
                    )),
                  )}
                </optgroup>
              ))}
            </select>
          </label>
        )}
        <label className="form-row">
          <h3>{t("Instructions for the agent")}</h3>
          <p className="hint">{t("Sent with each message of this project: units, vocabulary, what the files hold.")}</p>
          <textarea
            rows={4}
            maxLength={4000}
            value={instructions}
            placeholder={t("e.g. the durations are in milliseconds, the machine vega-2 was replaced in March")}
            onChange={(e) => setInstructions(e.target.value)}
          />
        </label>
        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        <div className="dialog-foot">
          <button type="button" className="button" onClick={onClose}>
            {t("Cancel")}
          </button>
          <button className="button primary" disabled={saving}>
            {project ? t("Save") : t("Create the project")}
          </button>
        </div>
      </form>
    </Modal>
  );
}

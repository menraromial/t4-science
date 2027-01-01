import { ArrowUp, ChevronRight, Folder as FolderIcon, House } from "lucide-react";
import { useEffect, useState } from "react";
import { api, message, type Folder } from "./api";
import { count, t } from "./i18n";
import { useShared } from "./shared";
import { IconButton } from "./ui";

interface Props {
  start: string;
  onPick: (path: string) => void;
  onCancel: () => void;
}

const nameOf = (path: string) => path.split("/").filter(Boolean).pop() ?? "/";

/** Folder of this machine, by browsing or by typing its path. */
export function FolderPicker({ start, onPick, onCancel }: Props) {
  const { state } = useShared();
  const [wanted, setWanted] = useState(start || state.home);
  const [folder, setFolder] = useState<Folder | null>(null);
  const [typed, setTyped] = useState(start || state.home);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    api.folders(wanted).then(
      (found) => {
        if (!current) return;
        setFolder(found);
        setTyped(found.path);
        setError("");
      },
      (e) => current && setError(message(e)),
    );
    return () => {
      current = false;
    };
  }, [wanted]);

  const inside = (name: string) => `${folder?.path === "/" ? "" : folder?.path}/${name}`;
  const places = [state.home, ...state.places];
  return (
    <div className="picker">
      <form
        className="picker-path"
        onSubmit={(e) => {
          e.preventDefault();
          setWanted(typed);
        }}
      >
        <IconButton
          icon={ArrowUp}
          label={t("Parent folder")}
          disabled={!folder || folder.parent === folder.path}
          onClick={() => folder && setWanted(folder.parent)}
        />
        <input
          aria-label={t("Path of the folder")}
          spellCheck={false}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
      </form>
      <div className="chips">
        {places.map((path) => (
          <button
            key={path}
            type="button"
            className="chip"
            aria-pressed={folder?.path === path}
            onClick={() => setWanted(path)}
          >
            {path === state.home ? <House size={13} aria-hidden="true" /> : null}
            {path === state.home ? t("Home folder") : nameOf(path)}
          </button>
        ))}
      </div>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <ul className="picker-list" key={folder?.path}>
        {folder?.folders.map((name) => (
          <li key={name}>
            <button type="button" className="row" onClick={() => setWanted(inside(name))}>
              <FolderIcon size={16} aria-hidden="true" />
              <span className="label">{name}</span>
              <ChevronRight className="enter" size={14} aria-hidden="true" />
            </button>
          </li>
        ))}
        {folder?.folders.length === 0 && <li className="nothing muted">{t("No subfolder here.")}</li>}
      </ul>
      <div className="dialog-foot">
        <span className="muted">
          {folder && `${nameOf(folder.path)} · ${count(folder.files, "{n} file", "{n} files")}`}
        </span>
        <button type="button" className="button" onClick={onCancel}>
          {t("Back")}
        </button>
        <button
          type="button"
          className="button primary"
          disabled={!folder}
          onClick={() => folder && onPick(folder.path)}
        >
          {t("Choose this folder")}
        </button>
      </div>
    </div>
  );
}

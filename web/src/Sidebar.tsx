import { useMemo, useState } from "react";
import { api, exportUrl, type DataFile, type Mode, type Project } from "./api";
import type { Selection } from "./App";

const SHOWN = 300;

interface Props {
  project: Project;
  files: DataFile[];
  figures: string[];
  revision: number;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  onProject: (project: Project | null) => void;
}

function size(bytes: number) {
  if (bytes < 1000) return `${bytes} o`;
  const units = ["ko", "Mo", "Go", "To"];
  let value = bytes;
  let unit = -1;
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000;
    unit += 1;
  }
  return `${value.toFixed(value < 10 ? 1 : 0).replace(".", ",")} ${units[unit]}`;
}

export function Sidebar(props: Props) {
  const { project, files, figures, revision, selection, onSelect, onProject } = props;
  const [filter, setFilter] = useState("");
  const shown = useMemo(() => {
    const wanted = filter.toLowerCase();
    return files.filter((f) => f.path.toLowerCase().includes(wanted));
  }, [files, filter]);
  const isCurrent = (kind: "figure" | "file", name: string) =>
    selection?.kind === kind && selection.name === name ? "true" : undefined;

  return (
    <nav className="sidebar" aria-label="Projet">
      <header>
        <strong title={project.root}>{project.name}</strong>
        <button className="quiet" onClick={() => onProject(null)}>
          Changer
        </button>
      </header>
      <Privacy mode={project.mode} onProject={onProject} />
      <h2>Figures</h2>
      {figures.length === 0 && <p className="hint">Elles apparaîtront ici.</p>}
      <ul className="figure-list">
        {figures.map((name) => (
          <li key={name}>
            <button
              aria-current={isCurrent("figure", name)}
              onClick={() => onSelect({ kind: "figure", name })}
            >
              <span className="thumb">
                <img
                  src={exportUrl(name, "png", revision)}
                  alt=""
                  onLoad={(e) => (e.currentTarget.style.visibility = "visible")}
                  onError={(e) => (e.currentTarget.style.visibility = "hidden")}
                />
              </span>
              {name}
            </button>
          </li>
        ))}
      </ul>
      <h2>Données</h2>
      {files.length > 12 && (
        <input
          className="filter"
          aria-label="Filtrer les fichiers"
          placeholder="Filtrer"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      )}
      <ul className="file-list">
        {shown.slice(0, SHOWN).map((file) => (
          <li key={file.path}>
            <button
              aria-current={isCurrent("file", file.path)}
              title={file.path}
              onClick={() => onSelect({ kind: "file", name: file.path })}
            >
              <span>{file.path}</span>
              <small>{size(file.size)}</small>
            </button>
          </li>
        ))}
      </ul>
      {shown.length > SHOWN && (
        <p className="hint">{shown.length - SHOWN} autres fichiers, utilise le filtre.</p>
      )}
    </nav>
  );
}

function Privacy({ mode, onProject }: { mode: Mode; onProject: (project: Project) => void }) {
  const [asking, setAsking] = useState(false);
  const choose = (next: Mode) => {
    setAsking(false);
    api.setMode(next).then(onProject, () => undefined);
  };
  return (
    <div className="privacy">
      <div className="segmented" role="group" aria-label="Confidentialité">
        <button aria-pressed={mode === "protege"} onClick={() => choose("protege")}>
          Protégé
        </button>
        <button
          aria-pressed={mode === "ouvert"}
          onClick={() => mode !== "ouvert" && setAsking(true)}
        >
          Ouvert
        </button>
      </div>
      {asking ? (
        <div className="confirm">
          <p>
            L'agent pourra lire des extraits, les messages d'erreur et les images. Ils partiront
            chez son fournisseur.
          </p>
          <button onClick={() => choose("ouvert")}>Passer en ouvert</button>
          <button className="quiet" onClick={() => setAsking(false)}>
            Annuler
          </button>
        </div>
      ) : (
        <p className="hint">
          {mode === "protege"
            ? "L'agent reçoit les noms de fichiers et de champs, les types, des statistiques et les nombres calculés par les scripts, jamais les valeurs textuelles."
            : "L'agent peut lire des extraits de données et voir les figures."}
        </p>
      )}
    </div>
  );
}

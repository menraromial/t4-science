import { useCallback, useEffect, useState } from "react";
import { api, message, type AppState } from "./api";

export function Welcome({ state, onOpened }: { state: AppState; onOpened: () => void }) {
  const [path, setPath] = useState(state.home);
  const [parent, setParent] = useState("");
  const [folders, setFolders] = useState<string[]>([]);
  const [error, setError] = useState("");

  const browse = useCallback((target: string, keepPath = false) => {
    api.folders(target).then(
      (found) => {
        if (!keepPath) setPath(found.path);
        setParent(found.parent);
        setFolders(found.folders);
        setError("");
      },
      (e) => setError(message(e)),
    );
  }, []);
  // le premier chargement ne doit pas écraser un chemin déjà en cours de saisie
  useEffect(() => browse(state.home, true), [browse, state.home]);

  const open = (target: string) =>
    api.open(target).then(onOpened, (e) => setError(message(e)));

  return (
    <main className="welcome">
      <header>
        <img src="/icon.svg" alt="" width={36} height={36} />
        <h1>T4 Science</h1>
      </header>
      <p>
        Ouvre un dossier de données. Les figures iront dans un sous-dossier <code>t4-figures</code>,
        et tes fichiers ne seront pas modifiés.
      </p>
      {state.recent.length > 0 && (
        <section>
          <h2>Récents</h2>
          <ul className="folder-list">
            {state.recent.map((recent) => (
              <li key={recent}>
                <button onClick={() => open(recent)}>
                  <strong>{recent.split("/").pop()}</strong>
                  <span>{recent}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h2>Choisir un dossier</h2>
        <form
          className="path-form"
          onSubmit={(e) => {
            e.preventDefault();
            void open(path);
          }}
        >
          <input
            aria-label="Chemin du dossier"
            value={path}
            spellCheck={false}
            onChange={(e) => setPath(e.target.value)}
          />
          <button className="primary">Ouvrir ce dossier</button>
        </form>
        {error && <p className="error-text" role="alert">{error}</p>}
        <ul className="folder-list browse">
          {parent && parent !== path && (
            <li>
              <button onClick={() => browse(parent)}>.. (dossier parent)</button>
            </li>
          )}
          {folders.map((name) => (
            <li key={name}>
              <button onClick={() => browse(`${path}/${name}`)}>{name}</button>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}

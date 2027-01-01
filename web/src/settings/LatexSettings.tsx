import { Download, Trash2 } from "lucide-react";
import { api, type Latex } from "../api";
import { fileSize, formatNumber, t, type TextKey } from "../i18n";
import { useShared } from "../shared";
import { IconButton, Segmented } from "../ui";
import { useLatex } from "../useLatex";
import { Setting, type Save } from "./SettingsDialog";

const HINTS: Record<string, TextKey> = {
  pdflatex: "The usual one, and the fastest. It does not read the fonts of the machine.",
  xelatex: "Reads any font of the machine.",
  lualatex: "Reads any font of the machine. The first PDF takes longer.",
  tectonic: "A small compiler that downloads the packages a document needs, then keeps them.",
};

export function LatexSettings({ save }: { save: Save }) {
  const { settings } = useShared();
  const { latex } = settings;
  const { state, error, loading, read, act } = useLatex();
  const set = (changes: Partial<Latex>) => save({ latex: { ...latex, ...changes } });
  const engines = state?.engines ?? [];
  const tectonic = state?.tectonic;
  const going = tectonic?.download && !tectonic.download.error ? tectonic.download : null;
  const done = going?.size ? (going.received ?? 0) / going.size : 0;
  const offered = tectonic && !engines.some((e) => e.id === "tectonic");
  const absent = latex.engine !== "" && state !== null && !engines.some((e) => e.id === latex.engine);

  const choice = (id: string, name: string, hint: string, detail = "") => (
    <label>
      <input type="radio" name="latex-engine" checked={latex.engine === id} onChange={() => void set({ engine: id })} />
      <span>
        <strong>
          {name} {detail && <small className="version">{detail}</small>}
        </strong>
        <small>{hint}</small>
      </span>
    </label>
  );
  return (
    <>
      <h2>LaTeX</h2>
      <p className="hint">{t("Reports, slides and articles become PDF files with a compiler of this machine.")}</p>
      <Setting
        name={t("Who compiles")}
        hint={
          latex.by === "application"
            ? t("The PDF follows what you type and what the agent writes.")
            : t("The PDF changes only when the agent compiles: it chooses the compiler and fixes the errors. It uses the compilers below.")
        }
      >
        <Segmented
          label={t("Who compiles")}
          value={latex.by}
          options={[
            { value: "application", label: t("The application") },
            { value: "agent", label: t("The agent") },
          ]}
          onChange={(by) => void set({ by })}
        />
      </Setting>
      <h3>{t("Compiler")}</h3>
      {state && engines.length === 0 && (
        <p className="notice">
          {t("No LaTeX compiler was found on this machine.")}{" "}
          {state.install ? t("Download Tectonic below, or install TeX Live with this command:") : t("Download Tectonic below, or install TeX Live with the package manager of your system.")}
          {state.install && <code>{state.install}</code>}
        </p>
      )}
      <ul className="voice-models">
        <li>{choice("", t("Automatic"), t("Takes, among those of this machine, the one that suits each document."))}</li>
        {engines.map(({ id, name, detail, path, own }) => (
          <li key={id} title={path}>
            {choice(id, name, t(HINTS[id]!), detail)}
            {own && tectonic && (
              <IconButton
                icon={Trash2}
                label={t("Delete Tectonic and its packages")}
                onClick={() => void act(api.deleteTectonic())}
              />
            )}
          </li>
        ))}
        {offered && (
          <li>
            <span className="offered">
              <strong>
                Tectonic <small className="version">{tectonic.version}</small>
              </strong>
              <small>{t(HINTS.tectonic!)}</small>
              {tectonic.download?.error && <small className="error-text">{t("The download failed: {detail}", { detail: tectonic.download.error })}</small>}
            </span>
            {going ? (
              <div className="download">
                <progress value={done} aria-label={t("Download")} />
                <small>{formatNumber(Math.round(done * 100))} %</small>
                <button type="button" className="button quiet small" onClick={() => void act(api.cancelTectonic())}>
                  {t("Cancel")}
                </button>
              </div>
            ) : (
              <button type="button" className="button small" disabled={loading} onClick={() => void act(api.downloadTectonic())}>
                <Download size={14} aria-hidden="true" />
                {fileSize(tectonic.size)}
              </button>
            )}
          </li>
        )}
      </ul>
      {absent && (
        <p className="error-text">{t("The compiler you chose is no longer on this machine. Each document takes the one that suits it.")}</p>
      )}
      <p className="hint">{t("A document that needs another compiler, or whose settings name one, keeps its own.")}</p>
      <Setting
        name={t("Folder of LaTeX")}
        hint={t("Only if yours is not in the list: TeX Live in a folder of your own, for instance. Leave it empty otherwise.")}
        below
      >
        <input
          aria-label={t("Folder of LaTeX")}
          spellCheck={false}
          placeholder="/opt/texlive/2026"
          defaultValue={latex.folder}
          onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
          onBlur={(e) => {
            const folder = e.target.value.trim();
            if (folder !== latex.folder) void set({ folder }).then(read);
          }}
        />
      </Setting>
      {state && !state.folder_holds && (
        <p className="error-text" role="alert">
          {t("There is no LaTeX compiler in this folder.")}
        </p>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

import { python } from "@codemirror/lang-python";
import CodeMirror from "@uiw/react-codemirror";
import { useCallback, useEffect, useState } from "react";
import { api, exportUrl, message, type Figure, type RunResult, type Template } from "./api";
import { Explanation } from "./Explanation";
import { FigureCanvas } from "./FigureCanvas";
import type { StyleEditor } from "./style";

interface Props {
  name: string;
  templates: Record<string, Template>;
  revision: number;
  onChanged: () => Promise<unknown>;
  onAsk: (text: string) => void;
  editor: StyleEditor;
  selected: string;
  onSelect: (id: string) => void;
}

const extensions = [python()];
const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
const mm = (value: number) => value.toFixed(1).replace(".", ",");

export function FigureView(props: Props) {
  const { name, templates, revision, onChanged, onAsk, editor, selected, onSelect } = props;
  const [figure, setFigure] = useState<Figure | null>(null);
  const [edited, setEdited] = useState<string | null>(null);
  const [showCode, setShowCode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  useEffect(() => {
    let current = true;
    api.figure(name).then(
      (found) => current && setFigure(found),
      (e) => current && setFailure(message(e)),
    );
    return () => {
      current = false;
    };
  }, [name, revision]);

  const perform = useCallback(
    async (action: () => Promise<RunResult>) => {
      setBusy(true);
      setFailure("");
      try {
        const result = await action();
        if (!result.ok) setFailure(result.output.trim());
        await onChanged();
        return true;
      } catch (e) {
        setFailure(message(e));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [onChanged],
  );

  if (!figure) return failure ? <p className="error-text">{failure}</p> : null;
  const template = templates[figure.template];
  const widths = Object.keys(template?.largeurs_po ?? {});
  const setFormat = (id: string, width: string, comma: boolean) =>
    perform(() => api.setFormat(name, id, width, comma));
  const pickTemplate = (id: string) => {
    const offered = Object.keys(templates[id]?.largeurs_po ?? {});
    const width = offered.includes(figure.width) ? figure.width : (offered[0] ?? "pleine");
    void setFormat(id, width, figure.decimal_comma);
  };
  const script = edited ?? figure.script;
  const run = async () => {
    // le script est enregistré même s'il échoue ; seule une panne de liaison garde la saisie
    if (await perform(() => api.saveScript(name, script))) setEdited(null);
  };

  return (
    <article className="figure-view">
      <div className="toolbar">
        <h1>{name}</h1>
        <label>
          <span className="visually-hidden">Gabarit de publication</span>
          <select
            value={figure.template}
            disabled={busy}
            onChange={(e) => pickTemplate(e.target.value)}
          >
            {Object.entries(templates).map(([id, item]) => (
              <option key={id} value={id}>
                {item.nom}
              </option>
            ))}
          </select>
        </label>
        {widths.length > 1 && (
          <div className="segmented" role="group" aria-label="Largeur">
            {widths.map((width) => (
              <button
                key={width}
                disabled={busy}
                aria-pressed={figure.width === width}
                onClick={() => setFormat(figure.template, width, figure.decimal_comma)}
              >
                {width === "colonne" ? "Une colonne" : "Pleine largeur"}
              </button>
            ))}
          </div>
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={figure.decimal_comma}
            disabled={busy}
            onChange={(e) => setFormat(figure.template, figure.width, e.target.checked)}
          />
          Virgule décimale
        </label>
        <div className="exports">
          {["pdf", "svg", "png"].map((ext) => (
            <a
              key={ext}
              className="button"
              aria-disabled={!figure.rendered_at}
              href={`${exportUrl(name, ext, figure.rendered_at)}&download=true`}
            >
              {ext.toUpperCase()}
            </a>
          ))}
        </div>
      </div>

      <div className="canvas" aria-busy={busy}>
        {editor.preview ? (
          <FigureCanvas
            name={name}
            preview={editor.preview}
            selected={selected}
            onSelect={onSelect}
            onMoveText={(id, dx, dy) => {
              const { style } = editor;
              const before = style.textes?.[id]?.decalage ?? [0, 0];
              const decalage: [number, number] = [before[0] + dx, before[1] + dy];
              const textes = { ...style.textes, [id]: { ...style.textes?.[id], decalage } };
              editor.change({ ...style, textes });
              onSelect(id);
            }}
            onMoveLegend={(id, x, y) => {
              const { style } = editor;
              const position: [number, number] = [x, y];
              const legendes = { ...style.legendes, [id]: { ...style.legendes?.[id], position } };
              editor.change({ ...style, legendes });
              onSelect(id);
            }}
          />
        ) : figure.rendered_at ? (
          <img
            className="paper"
            src={exportUrl(name, "png", figure.rendered_at)}
            alt={`Figure ${name}`}
          />
        ) : (
          <p className="hint">Cette figure n'a pas encore été produite.</p>
        )}
        {editor.busy && <span className="drawing">{editor.preview ? "Dessin…" : "Préparation…"}</span>}
      </div>
      {editor.preview && (
        <p className="hint">
          Clique sur une courbe, un axe, un texte ou la légende pour changer son style. Les textes et
          la légende se déplacent à la souris.
        </p>
      )}

      {figure.stale && !failure && (
        <p className="error-text">
          Le code actuel n'a pas produit cette image : sa dernière exécution a échoué.
        </p>
      )}
      {failure && (
        <div className="failure" role="alert">
          <strong>Le script a échoué.</strong>
          {figure.rendered_at && " La dernière image réussie reste affichée."}
          <pre>{failure}</pre>
          <button onClick={() => onAsk(`Le script échoue avec ce message :\n${failure.slice(-1500)}`)}>
            Transmettre ce message à l'agent
          </button>
        </div>
      )}
      <Report figure={figure} onAsk={onAsk} />

      <div className="code-bar">
        <button aria-expanded={showCode} onClick={() => setShowCode(!showCode)}>
          {showCode ? "Masquer le code" : "Voir le code"}
        </button>
        {figure.versions > 0 && edited === null && (
          <button disabled={busy} onClick={() => perform(() => api.restore(name))}>
            Version précédente
          </button>
        )}
        {edited !== null && (
          <>
            <button className="primary" disabled={busy} onClick={run}>
              Exécuter
            </button>
            <button className="quiet" disabled={busy} onClick={() => setEdited(null)}>
              Abandonner mes modifications
            </button>
          </>
        )}
      </div>
      {showCode && (
        <CodeMirror
          className="code"
          value={script}
          extensions={extensions}
          theme={dark ? "dark" : "light"}
          onChange={(value) => setEdited(value === figure.script ? null : value)}
        />
      )}
      <Explanation figure={figure} onAsk={onAsk} />
    </article>
  );
}

function Report({ figure, onAsk }: { figure: Figure; onAsk: (text: string) => void }) {
  const { report, data } = figure;
  if (!report) return null;
  return (
    <div className="report">
      <p>
        <strong>
          {mm(report.width_mm)} × {mm(report.height_mm)} mm
        </strong>
        {report.defects.length === 0
          ? " Aucun défaut relevé."
          : ` ${report.defects.length} défaut${report.defects.length > 1 ? "s" : ""} à corriger.`}
        {data.length > 0 && (
          <span title={data.join("\n")}>
            {" "}
            {data.length} fichier{data.length > 1 ? "s" : ""} lu{data.length > 1 ? "s" : ""}.
          </span>
        )}
      </p>
      {report.defects.length > 0 && (
        <>
          <ul>
            {report.defects.map((defect) => (
              <li key={defect}>{defect}</li>
            ))}
          </ul>
          <button onClick={() => onAsk("Corrige les défauts relevés par le contrôle sur cette figure.")}>
            Demander la correction
          </button>
        </>
      )}
    </div>
  );
}

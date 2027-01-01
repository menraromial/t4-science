import type { Figure } from "./api";
import { RichText } from "./RichText";

const FILES_SHOWN = 6;

interface Props {
  figure: Figure;
  onAsk: (text: string) => void;
}

export function Explanation({ figure, onAsk }: Props) {
  const { explanation, results, name } = figure;
  if (!figure.rendered_at) return null;
  if (!explanation) {
    return (
      <section className="explanation" aria-label="Explication de la figure">
        <p className="hint">Cette figure n'a pas encore d'explication.</p>
        <button
          onClick={() =>
            onAsk(
              `Explique la figure ${name} : axes, données, transformations et ce qu'elle montre. ` +
                "Ajoute au script les résultats numériques nécessaires, sans changer le tracé.",
            )
          }
        >
          Demander l'explication
        </button>
      </section>
    );
  }
  return (
    <section className="explanation" aria-label="Explication de la figure">
      {explanation.stale && (
        <div className="notice">
          <p>Le code a changé depuis cette explication.</p>
          <button onClick={() => onAsk(`Mets à jour l'explication de la figure ${name}.`)}>
            Demander la mise à jour
          </button>
        </div>
      )}
      {!explanation.stale && explanation.restyled && (
        <div className="notice">
          <p>Des couleurs ou des traits ont changé depuis cette explication.</p>
          <button
            onClick={() =>
              onAsk(
                `J'ai changé l'aspect de la figure ${name}. Mets à jour son explication avec les ` +
                  "couleurs, traits et marqueurs actuels, sans modifier le script.",
              )
            }
          >
            Demander la mise à jour
          </button>
        </div>
      )}
      {explanation.sections.map(({ id, title, text }) => (
        <section key={id} data-section={id}>
          <h2>{title}</h2>
          <RichText text={text} />
          {id === "donnees" && <Files names={figure.data} />}
        </section>
      ))}
      {results.length > 0 && <Results results={results} />}
    </section>
  );
}

function Files({ names }: { names: string[] }) {
  if (names.length === 0) return null;
  const others = names.length - FILES_SHOWN;
  return (
    <p className="hint" title={names.join("\n")}>
      Fichiers lus par le script : {names.slice(0, FILES_SHOWN).join(", ")}
      {others > 0 && ` et ${others} autre${others > 1 ? "s" : ""}`}.
    </p>
  );
}

function Results({ results }: { results: Figure["results"] }) {
  const grouped = results.some((r) => r.group);
  return (
    <details>
      <summary>Nombres calculés par le script ({results.length})</summary>
      <p className="hint">Ils sont transmis à l'agent, qui s'appuie dessus pour l'explication.</p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Résultat</th>
              {grouped && <th>Groupe</th>}
              <th className="num">Valeur</th>
            </tr>
          </thead>
          <tbody>
            {results.map((r) => (
              <tr key={`${r.key} ${r.group}`}>
                <th>{r.key}</th>
                {grouped && <td>{r.group}</td>}
                <td className="num">{r.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

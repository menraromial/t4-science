import type { Figure, SectionId } from "./api";
import { RichText } from "./RichText";
import { count, t, type TextKey } from "./i18n";

const FILES_SHOWN = 6;
const TITLES: Record<SectionId, TextKey> = {
  summary: "In short",
  reading: "How to read the figure",
  data: "Data",
  transformations: "Transformations",
  findings: "What the figure shows",
  limits: "Limits",
};

interface Props {
  figure: Figure;
  onAsk: (text: string) => void;
}

export function Explanation({ figure, onAsk }: Props) {
  const { explanation, results, name } = figure;
  const request: TextKey =
    figure.kind === "diagram"
      ? "Explain the diagram {name}: its parts in the order of the arrows, and what the colours and the lines mean."
      : "Explain the figure {name}: axes, data, transformations and what it shows. Add to the script the numerical results you need, without changing the drawing.";
  if (!figure.rendered_at) return null;
  if (!explanation) {
    return (
      <section className="explanation" aria-label={t("Explanation of the figure")}>
        <p className="hint">{t("This figure has no explanation yet.")}</p>
        <button
          type="button"
          className="button small"
          onClick={() => onAsk(t(request, { name }))}
        >
          {t("Ask for the explanation")}
        </button>
      </section>
    );
  }
  return (
    <section className="explanation" aria-label={t("Explanation of the figure")}>
      {explanation.stale && (
        <div className="notice">
          <p>{t("The code has changed since this explanation.")}</p>
          <button type="button" className="button small" onClick={() => onAsk(t("Update the explanation of the figure {name}.", { name }))}>
            {t("Ask for the update")}
          </button>
        </div>
      )}
      {!explanation.stale && explanation.restyled && (
        <div className="notice">
          <p>{t("Colours or lines have changed since this explanation.")}</p>
          <button
            type="button"
            className="button small"
            onClick={() =>
              onAsk(
                t(
                  "I changed the look of the figure {name}. Update its explanation with the current colours, lines and markers, without changing the script.",
                  { name },
                ),
              )
            }
          >
            {t("Ask for the update")}
          </button>
        </div>
      )}
      {explanation.sections.map(({ id, text }) => (
        <section key={id} data-section={id}>
          <h3>{t(TITLES[id])}</h3>
          <RichText text={text} />
          {id === "data" && <Files names={figure.data} />}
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
      {t("Files read by the script: {files}", { files: names.slice(0, FILES_SHOWN).join(", ") })}
      {others > 0 && ` ${count(others, "and {n} other", "and {n} others")}`}.
    </p>
  );
}

function Results({ results }: { results: Figure["results"] }) {
  const grouped = results.some((r) => r.group);
  return (
    <details>
      <summary>{t("Numbers computed by the script ({n})", { n: results.length })}</summary>
      <p className="hint">{t("They are passed on to the agent, which relies on them for the explanation.")}</p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>{t("Result")}</th>
              {grouped && <th>{t("Group")}</th>}
              <th className="num">{t("Value")}</th>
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

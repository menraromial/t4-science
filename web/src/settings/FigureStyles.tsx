import { ArrowLeft, ChevronRight, Images, MessageSquare, Plus } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { copyOf, fullLook, grouped, styleName, toMm, widthsOf, type FigureStyle } from "../figureStyle";
import { FigureStyleForm } from "../FigureStyleForm";
import { formatNumber, t } from "../i18n";
import { useShared } from "../shared";
import { StyleRequest } from "./StyleRequest";

/** Style being changed, the one a new style starts from ("" leaves the choice), or the one that the
 * agent is asked to write ("" for a new one). */
type Step = { change: string } | { from: string } | { ask: string } | null;

export function FigureStyles() {
  const { state, reload, confirm, report } = useShared();
  const [step, setStep] = useState<Step>(null);
  const styles = state.templates;

  const back = (
    <button
      type="button"
      className="button quiet small back"
      onClick={() => setStep(step && "ask" in step && step.ask ? { change: step.ask } : null)}
    >
      <ArrowLeft size={15} aria-hidden="true" />
      {t("Back")}
    </button>
  );
  if (step && "ask" in step) {
    const style = styles[step.ask];
    return (
      <>
        {back}
        <h2>{style ? t("Improve {name} with the agent", { name: style.name }) : t("New style from examples")}</h2>
        <StyleRequest style={style} onCancel={() => setStep(style ? { change: step.ask } : null)} />
      </>
    );
  }
  if (step) {
    const changed = "change" in step ? step.change : undefined;
    const start = "from" in step ? styles[step.from] : undefined;
    const remove = async () => {
      const agreed = await confirm({
        title: t("Delete the style {name}?", { name: styles[changed!]?.name ?? "" }),
        text: t("The figures that use it keep their look."),
        action: t("Delete"),
        danger: true,
      });
      if (!agreed) return;
      await api.removeStyle(changed!).then(reload).then(() => setStep(null), report);
    };
    return (
      <>
        {back}
        <h2>{changed ? styles[changed]?.name : start ? t("New style from {name}", { name: styleName("from" in step ? step.from : "", start.name) }) : t("New style")}</h2>
        {changed && (
          <button type="button" className="button" onClick={() => setStep({ ask: changed })}>
            <MessageSquare size={15} aria-hidden="true" />
            {t("Improve it with the agent")}
          </button>
        )}
        <FigureStyleForm
          id={changed}
          initial={start && copyOf(start)}
          onDone={() => setStep(null)}
          onCancel={() => setStep(null)}
          onDelete={changed ? () => void remove() : undefined}
        />
      </>
    );
  }
  return (
    <>
      <h2>{t("Figure styles")}</h2>
      <p className="hint">
        {t("A style sets the widths, the font, the colours and the lines of a figure, and tells the agent what you want. Start from one of these and make it yours, or give the agent figures you like, documents or web pages. Your styles can be used in all your projects, those of today and the next ones.")}
      </p>
      <div className="actions">
        <button type="button" className="button primary" onClick={() => setStep({ from: "" })}>
          <Plus size={16} aria-hidden="true" />
          {t("New style")}
        </button>
        <button type="button" className="button" onClick={() => setStep({ ask: "" })}>
          <Images size={15} aria-hidden="true" />
          {t("From images, documents or web pages")}
        </button>
      </div>
      {grouped(styles).map(({ title, styles: members }) => (
        <section key={title} className="preset-group">
          <h3>{t(title)}</h3>
          <ul className="provider-cards">
            {members.map(([id, style]) => (
              <li key={id} className="provider-card">
                <button
                  type="button"
                  className="provider-open"
                  onClick={() => setStep(style.kind === "own" ? { change: id } : { from: id })}
                >
                  <span className="provider-text">
                    <strong>{styleName(id, style.name)}</strong>
                    <small>{summary(style)}</small>
                  </span>
                  <span className="palette" aria-hidden="true">
                    {fullLook(style).colors.slice(0, 8).map((c, i) => (
                      <i key={i} style={{ background: c }} />
                    ))}
                  </span>
                  {style.kind !== "own" && <small>{t("Make it mine")}</small>}
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}

function summary(style: FigureStyle) {
  const widths = widthsOf(style).map((width) => formatNumber(toMm(style.widths_in[width]!)));
  return [t("{widths} mm", { widths: widths.join(" / ") }), `${formatNumber(style.size)}\u00a0pt`, fullLook(style).font].join(" · ");
}

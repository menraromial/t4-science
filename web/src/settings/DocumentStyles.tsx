import { ArrowLeft, FileUp, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { api, message } from "../api";
import { AttachmentList, FilePicker, givenFiles, useFiles, type Attachment } from "../Attachments";
import { documentStyleName, FigureStyleSelect, StyleCards, useDocumentStyles } from "../DocumentDialogs";
import { MAX_SOURCES, SOURCES } from "../DocumentView";
import { KINDS, previewUrl, type DocumentKind, type DocumentStyle, type Problem } from "../documents";
import { t, type TextKey } from "../i18n";
import { useShared } from "../shared";
import { Segmented, Spinner } from "../ui";
import { StyleRequest } from "./StyleRequest";

type Step = { style: DocumentStyle } | "files" | "agent" | null;

const GROUPS: { title: TextKey; kind: DocumentKind }[] = [
  { title: "Reports", kind: "report" },
  { title: "Presentations", kind: "slides" },
  { title: "Articles", kind: "article" },
];

/** Looks that the documents can take. */
export function DocumentStyles() {
  const { styles, reload } = useDocumentStyles();
  const [step, setStep] = useState<Step>(null);
  const done = () => {
    void reload();
    setStep(null);
  };
  if (!styles) return <div className="skeleton tall" />;
  if (step) {
    return (
      <>
        <button type="button" className="button quiet small back" onClick={done}>
          <ArrowLeft size={15} aria-hidden="true" />
          {t("Back")}
        </button>
        {step === "files" ? (
          <FromFiles onDone={(style) => setStep({ style })} />
        ) : step === "agent" ? (
          <>
            <h2>{t("New document style from examples")}</h2>
            <StyleRequest documents onCancel={done} />
          </>
        ) : (
          <StyleDetails key={step.style.id} style={step.style} onDone={done} />
        )}
      </>
    );
  }
  const own = styles.filter((s) => s.own);
  return (
    <>
      <h2>{t("Document styles")}</h2>
      <p className="hint">
        {t("A document style sets the layout, the fonts and the colours of a report, of slides or of an article. Yours are made from your LaTeX files, and stay on this machine.")}
      </p>
      <div className="actions">
        <button type="button" className="button primary" onClick={() => setStep("files")}>
          <FileUp size={15} aria-hidden="true" />
          {t("From my LaTeX files")}
        </button>
        <button type="button" className="button" onClick={() => setStep("agent")}>
          <Sparkles size={15} aria-hidden="true" />
          {t("With the agent")}
        </button>
      </div>
      {own.length > 0 && (
        <section className="preset-group">
          <h3>{t("My styles")}</h3>
          <StyleCards styles={own} onChoose={(style) => setStep({ style })} />
        </section>
      )}
      {GROUPS.map(({ title, kind }) => (
        <section key={kind} className="preset-group">
          <h3>{t(title)}</h3>
          <StyleCards styles={styles.filter((s) => !s.own && s.kind === kind)} onChoose={(style) => setStep({ style })} />
        </section>
      ))}
    </>
  );
}

/** A preamble, a package, a class or a whole document: only its look is kept. */
function FromFiles({ onDone }: { onDone: (style: DocumentStyle) => void }) {
  const [files, setFiles] = useState<Attachment[]>([]);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<DocumentKind>("report");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { add, zone } = useFiles({ files, max: MAX_SOURCES, onFiles: setFiles, onError: (e) => setError(message(e)) });
  return (
    <form
      className="form"
      {...zone}
      onSubmit={(e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        api.addDocumentStyle({ name, kind, notes: "", figure_style: "", files: givenFiles(files) }).then(onDone, (failure) => {
          setError(message(failure));
          setBusy(false);
        });
      }}
    >
      <h2>{t("New document style")}</h2>
      <div className="form-row">
        <h3>{t("LaTeX files")}</h3>
        <p className="hint">
          {t("A document, a preamble, packages (.sty) or a class (.cls), with the logos and the fonts they need. The text of the document is left out.")}
        </p>
        <AttachmentList files={files} onRemove={(id) => setFiles((now) => now.filter((f) => f.id !== id))} />
        <FilePicker accept={SOURCES} onPick={(picked) => void add(picked)}>
          <FileUp size={18} aria-hidden="true" />
          {t("Choose files or drop them here")}
        </FilePicker>
      </div>
      <div className="form-row">
        <h3>{t("Kind of document")}</h3>
        <div>
          <Segmented
            label={t("Kind of document")}
            value={kind}
            options={KINDS.map(({ value, label }) => ({ value, label: t(label) }))}
            onChange={setKind}
          />
        </div>
      </div>
      <label>
        <span>{t("Name of the style")}</span>
        <input maxLength={80} value={name} placeholder={t("e.g. My thesis, Our lab")} onChange={(e) => setName(e.target.value)} />
      </label>
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button primary" disabled={busy || files.length === 0 || !name.trim()}>
          {t("Add this style")}
        </button>
        {busy && (
          <span className="hint asking">
            <Spinner />
            {t("Trying it on a sample…")}
          </span>
        )}
      </div>
    </form>
  );
}

function StyleDetails({ style, onDone }: { style: DocumentStyle; onDone: () => void }) {
  const { confirm, report } = useShared();
  const [name, setName] = useState(style.name);
  const [notes, setNotes] = useState(style.notes);
  const [figures, setFigures] = useState(style.figure_style);
  const [error, setError] = useState("");
  const remove = async () => {
    const agreed = await confirm({
      title: t("Delete the style {name}?", { name: style.name }),
      text: t("The documents made with it keep their look."),
      action: t("Delete"),
      danger: true,
    });
    if (agreed) await api.removeDocumentStyle(style.id).then(onDone, report);
  };
  return (
    <>
      <h2>{documentStyleName(style)}</h2>
      {style.problems && <Trial problems={style.problems} />}
      <div className="style-details" data-kind={style.kind}>
        {style.preview && (
          <span className="style-picture">
            <img src={previewUrl(style)} alt={t("Sample of this style")} />
          </span>
        )}
        {style.own ? (
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              api.changeDocumentStyle(style.id, { name, notes, figure_style: figures }).then(onDone, (failure) => setError(message(failure)));
            }}
          >
            <label>
              <span>{t("Name of the style")}</span>
              <input maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label>
              <span>{t("Style of the figures")}</span>
              <FigureStyleSelect value={figures} onChange={setFigures} />
            </label>
            <label>
              <span>{t("Instructions for the agent")}</span>
              <textarea
                rows={6}
                maxLength={4000}
                value={notes}
                placeholder={t("e.g. use the block keyidea for the result of a slide, no footnotes, ten slides at most")}
                onChange={(e) => setNotes(e.target.value)}
              />
            </label>
            {error && <p className="error-text" role="alert">{error}</p>}
            <div className="form-actions">
              <button className="button primary" disabled={!name.trim()}>
                {t("Save")}
              </button>
              <button type="button" className="button quiet danger" onClick={() => void remove()}>
                <Trash2 size={15} aria-hidden="true" />
                {t("Delete")}
              </button>
            </div>
          </form>
        ) : (
          <p className="hint">{t("To make it yours, create a document with this style, change its sources, then choose “Keep its look as a style”.")}</p>
        )}
      </div>
    </>
  );
}

/** Result of the style on the sample. */
function Trial({ problems }: { problems: Problem[] }) {
  if (problems.length === 0) return <p className="ok-text">{t("This style compiles without an error.")}</p>;
  return (
    <div className="defects" role="alert">
      <strong>{t("The style is saved, but it does not compile yet:")}</strong>
      <ul>
        {problems.slice(0, 8).map(({ text, file, line }, i) => (
          <li key={i}>
            {text} {file && line > 0 && <small>{`${file}:${line}`}</small>}
          </li>
        ))}
      </ul>
    </div>
  );
}

import { Check, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api as application, message, type ProjectApi } from "./api";
import { KINDS, kindName, previewUrl, type DocumentChanges, type DocumentKind, type DocumentStyle, type TextDocument } from "./documents";
import { grouped, styleName } from "./figureStyle";
import { ago, LANGUAGES, t, type Language } from "./i18n";
import { remember, remembered } from "./remember";
import { useLatex } from "./useLatex";
import { useShared } from "./shared";
import { Modal, Segmented, Spinner } from "./ui";

/** Styles of documents of the application and of the user, null while they are read. */
export function useDocumentStyles() {
  const { report } = useShared();
  const [styles, setStyles] = useState<DocumentStyle[] | null>(null);
  const reload = () => application.documentStyles().then(setStyles, report);
  useEffect(() => void reload(), []);
  return { styles, reload };
}

/** What a new document starts with. */
export interface Beginning {
  kind?: DocumentKind;
  figures?: string[];
  /** Document that it is made from. */
  from?: TextDocument;
}

interface CreateProps {
  api: ProjectApi;
  figures: string[];
  beginning: Beginning;
  onCreated: (name: string) => void;
  onClose: () => void;
}

/** New report, slides or article from figures, written by the agent or only put together. */
export function CreateDialog({ api, figures, beginning, onCreated, onClose }: CreateProps) {
  const { settings, start, report } = useShared();
  const { styles } = useDocumentStyles();
  const { from } = beginning;
  const [kind, setKind] = useState<DocumentKind>(beginning.kind ?? "report");
  const [picked, setPicked] = useState<Partial<Record<DocumentKind, string>>>({});
  const [title, setTitle] = useState(from?.title ?? "");
  const [author, setAuthor] = useState(remembered("author"));
  const [language, setLanguage] = useState<Language>(from?.language ?? settings.language);
  const [shown, setShown] = useState<string[]>(beginning.figures ?? from?.figures ?? figures);
  const [wish, setWish] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const offered = styles?.filter((s) => s.kind === kind) ?? [];
  const style = offered.find((s) => s.id === picked[kind]) ?? offered[0];
  const create = async (written: boolean) => {
    if (!title.trim()) return setError(t("Give a title to this document."));
    if (!style) return;
    setBusy(true);
    setError("");
    try {
      remember("author", author);
      const ordered = figures.filter((f) => shown.includes(f));
      const made = await api.createDocument({ title, author, style: style.id, figures: ordered, language });
      onCreated(made.name);
      if (written) {
        const text = [
          t(REQUESTS[kind], { title: made.title, name: made.name }),
          from && t("Start from the text of the document {name}.", { name: from.name }),
          wish.trim(),
        ];
        // this window is closed by now
        await start(api.id, text.filter(Boolean).join("\n\n"), [], made.name).catch(report);
      }
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };

  return (
    <Modal title={from ? t("New document from {name}", { name: from.title }) : t("New document")} className="new-document" onClose={onClose}>
      <form
        className="dialog-body form"
        onSubmit={(e) => {
          e.preventDefault();
          void create(true);
        }}
      >
        <Segmented
          label={t("Kind of document")}
          value={kind}
          options={KINDS.map(({ value, label }) => ({ value, label: t(label) }))}
          onChange={setKind}
        />
        <label>
          <span>{t("Title")}</span>
          <input data-first maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <div className="two">
          <label className="form-row">
            <span>{t("Authors")}</span>
            <input maxLength={500} value={author} onChange={(e) => setAuthor(e.target.value)} />
          </label>
          <label className="form-row">
            <span>{t("Language of the text")}</span>
            <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
              {LANGUAGES.map(({ id, name }) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <fieldset>
          <legend>{t("Style")}</legend>
          {styles ? (
            <StyleCards styles={offered} chosen={style?.id ?? ""} onChoose={({ id }) => setPicked((p) => ({ ...p, [kind]: id }))} />
          ) : (
            <div className="skeleton tall" />
          )}
        </fieldset>
        {figures.length > 0 && (
          <fieldset>
            <legend>{t("Figures to show")}</legend>
            <ul className="figure-choice">
              {figures.map((name) => (
                <li key={name}>
                  <label>
                    <input
                      type="checkbox"
                      checked={shown.includes(name)}
                      onChange={(e) => setShown((now) => (e.target.checked ? [...now, name] : now.filter((n) => n !== name)))}
                    />
                    <span className="thumb">
                      <img src={api.exportUrl(name, "png", null)} alt="" loading="lazy" />
                    </span>
                    <small>{name}</small>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        )}
        <label>
          <span>{t("What the agent must know (optional)")}</span>
          <textarea
            rows={3}
            maxLength={4000}
            value={wish}
            placeholder={t("e.g. who will read it, its length, what to insist on, the context of the study")}
            onChange={(e) => setWish(e.target.value)}
          />
        </label>
        {error && <p className="error-text" role="alert">{error}</p>}
        <div className="dialog-foot">
          {busy && <Spinner />}
          <span className="space" />
          <button type="button" className="button" disabled={busy || !style} onClick={() => void create(false)}>
            {t("Only put the explanations together")}
          </button>
          <button className="button primary" disabled={busy || !style}>
            <Sparkles size={15} aria-hidden="true" />
            {t("Write it with the agent")}
          </button>
        </div>
      </form>
    </Modal>
  );
}

const REQUESTS = {
  report: "Write the report “{title}” (document {name}).",
  slides: "Write the slides “{title}” (document {name}).",
  article: "Write a first version of the article “{title}” (document {name}).",
} as const;

interface CardsProps {
  styles: DocumentStyle[];
  chosen?: string;
  onChoose: (style: DocumentStyle) => void;
}

export function StyleCards({ styles, chosen, onChoose }: CardsProps) {
  return (
    <ul className="style-cards">
      {styles.map((style) => (
        <li key={style.id}>
          <button
            type="button"
            className="style-card"
            data-kind={style.kind}
            aria-pressed={chosen === undefined ? undefined : style.id === chosen}
            onClick={() => onChoose(style)}
          >
            <span className="style-picture">
              {style.preview ? <img src={previewUrl(style)} alt="" loading="lazy" /> : <span>{t(kindName(style.kind))}</span>}
            </span>
            <span className="style-name">
              {chosen === style.id && <Check size={14} aria-hidden="true" />}
              {documentStyleName(style)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

const WORDS = ["Classic", "Colour", "Light", "Talk", "Course"] as const;

/** Shipped names that are words are translated, those of publishers are not. */
export function documentStyleName({ name, own }: DocumentStyle) {
  const word = own ? undefined : WORDS.find((w) => w === name);
  return word ? t(word) : name;
}

/** Style given to the figures of a document. */
export function FigureStyleSelect({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { templates } = useShared().state;
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("That of each figure in the project")}</option>
      {grouped(templates).map(({ title, styles }) => (
        <optgroup key={title} label={t(title)}>
          {styles.map(([id, { name }]) => (
            <option key={id} value={id}>
              {styleName(id, name)}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

interface FormProps {
  title: string;
  action: string;
  ready?: boolean;
  onSave: () => Promise<void>;
  onClose: () => void;
  children: ReactNode;
}

/** Small form in a window. An error keeps it open. */
function FormDialog({ title, action, ready = true, onSave, onClose, children }: FormProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Modal title={title} onClose={onClose}>
      <form
        className="dialog-body form"
        onSubmit={(e) => {
          e.preventDefault();
          setBusy(true);
          onSave().catch((failure) => {
            setError(message(failure));
            setBusy(false);
          });
        }}
      >
        {children}
        {error && <p className="error-text" role="alert">{error}</p>}
        <div className="dialog-foot">
          {busy && <Spinner />}
          <button type="button" className="button" onClick={onClose}>
            {t("Cancel")}
          </button>
          <button className="button primary" disabled={busy || !ready}>
            {action}
          </button>
        </div>
      </form>
    </Modal>
  );
}

interface OptionsProps {
  document: TextDocument;
  onSave: (changes: DocumentChanges) => Promise<void>;
  onClose: () => void;
}

export function OptionsDialog({ document, onSave, onClose }: OptionsProps) {
  const [title, setTitle] = useState(document.title);
  const [figureStyle, setFigureStyle] = useState(document.figure_style);
  const [language, setLanguage] = useState(document.language);
  const [engine, setEngine] = useState(document.engine);
  const engines = useLatex().state?.engines ?? [];
  return (
    <FormDialog
      title={t("Settings of the document")}
      action={t("Save")}
      ready={title.trim() !== ""}
      onSave={() => onSave({ title, figure_style: figureStyle, language, engine })}
      onClose={onClose}
    >
      <label>
        <span>{t("Name in the list")}</span>
        <input data-first maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label>
        <span>{t("Style of the figures")}</span>
        <FigureStyleSelect value={figureStyle} onChange={setFigureStyle} />
      </label>
      <label>
        <span>{t("Language of the numbers")}</span>
        <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
          {LANGUAGES.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label>
        <span>{t("LaTeX engine")}</span>
        <select value={engine} onChange={(e) => setEngine(e.target.value)}>
          <option value="">{t("The one of the LaTeX settings, or the one that the document needs")}</option>
          {engines.map(({ id, name, detail }) => (
            <option key={id} value={id}>
              {name} ({detail})
            </option>
          ))}
          {engine !== "" && !engines.some((e) => e.id === engine) && (
            <option value={engine}>{t("{name}, absent from this machine", { name: engine })}</option>
          )}
        </select>
      </label>
    </FormDialog>
  );
}

interface VersionsProps {
  api: ProjectApi;
  name: string;
  onRestored: (file: string) => Promise<void>;
  onClose: () => void;
}

export function VersionsDialog({ api, name, onRestored, onClose }: VersionsProps) {
  const { report } = useShared();
  const [versions, setVersions] = useState<{ id: string; file: string; at: number }[] | null>(null);
  useEffect(() => void api.documentVersions(name).then(setVersions, report), [api, name, report]);
  return (
    <Modal title={t("Former versions")} onClose={onClose}>
      <div className="dialog-body form">
        <p className="hint">{t("The text that is replaced becomes a version too, so nothing is lost.")}</p>
        {versions?.length === 0 && <p>{t("No former version yet.")}</p>}
        <ul className="versions">
          {versions?.map(({ id, file, at }) => (
            <li key={id}>
              <span className="label">{file}</span>
              <time title={new Date(at * 1000).toLocaleString()}>{ago(at, "long")}</time>
              <button
                type="button"
                className="button small"
                onClick={() => void api.restoreDocument(name, id).then((done) => onRestored(done.file), report)}
              >
                <RotateCcw size={14} aria-hidden="true" />
                {t("Put back")}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </Modal>
  );
}

/** Make a style from the look of a document. */
export function LookDialog({ project, document, onClose }: { project: string; document: TextDocument; onClose: () => void }) {
  const { configure } = useShared();
  const [name, setName] = useState("");
  return (
    <FormDialog
      title={t("Keep its look as a style")}
      action={t("Save")}
      ready={name.trim() !== ""}
      onSave={async () => {
        const { kind, figure_style } = document;
        await application.addDocumentStyle({ name, kind, notes: "", figure_style, project, document: document.name });
        onClose();
        configure("documents");
      }}
      onClose={onClose}
    >
      <p className="hint">{t("The fonts, the colours and the layout are kept, without the text. You can then use this style in all your projects.")}</p>
      <label>
        <span>{t("Name of the style")}</span>
        <input data-first maxLength={80} value={name} placeholder={t("e.g. My thesis, Our lab")} onChange={(e) => setName(e.target.value)} />
      </label>
    </FormDialog>
  );
}

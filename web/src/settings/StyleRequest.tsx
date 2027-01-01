import { ImagePlus } from "lucide-react";
import { useState } from "react";
import { message, type Project } from "../api";
import { AttachmentList, FilePicker, givenFiles, useFiles, type Attachment } from "../Attachments";
import type { FigureStyle } from "../figureStyle";
import { t } from "../i18n";
import { useShared } from "../shared";

interface Props {
  /** Style to improve. Missing for a new one. */
  style?: FigureStyle;
  /** A style of documents, and not of figures. */
  documents?: boolean;
  onCancel: () => void;
}

/** One address per line, or separated by spaces. `https://` can be left out. */
function addressesOf(text: string) {
  const words = text.split(/[\s,;]+/).filter(Boolean);
  return [...new Set(words.map((word) => (/^https?:\/\//i.test(word) ? word : `https://${word}`)))];
}

const isAddress = (text: string) => {
  const host = URL.canParse(text) ? new URL(text).hostname : "";
  return /^[^.\s]+(\.[^.\s]+)+$/.test(host);
};

/** Gives the agent what it needs to write a style, in a conversation where it can be refined. */
export function StyleRequest({ style, documents, onCancel }: Props) {
  const { projects, current, start } = useShared();
  const usable = projects.filter((p) => p.available);
  const [project, setProject] = useState(() => current || latest(usable)?.id || "");
  const [pages, setPages] = useState("");
  const [name, setName] = useState("");
  const [wish, setWish] = useState("");
  const [files, setFiles] = useState<Attachment[]>([]);
  const { add, zone } = useFiles({ files, onFiles: setFiles, onError: (e) => setError(message(e)) });
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const addresses = addressesOf(pages);
  const wrong = addresses.find((address) => !isAddress(address));
  const send = async () => {
    if (wrong) return setError(t("This web address is not valid: {url}", { url: wrong }));
    const list = addresses.map((address) => `- ${address}`).join("\n");
    const text = [
      style
        ? t("Improve my figure style “{name}”.", { name: style.name })
        : documents
          ? t("Make a document style from what I give you: create a document with this look, show it to me, then keep it as a style.")
          : t("Make a figure style from what I give you."),
      !style && name.trim() && t("Name of the style: {name}", { name: name.trim() }),
      list && `${t("Pages to follow:")}\n${list}`,
      files.length > 0 &&
        (documents
          ? t("Take the look of the files I give you: fonts, colours, layout.")
          : t("Take the look of the figures in the files I give you, and follow the rules they state.")),
      wish.trim() && `${t("What I want:")}\n${wish.trim()}`,
    ];
    setSending(true);
    setError("");
    try {
      await start(project, text.filter(Boolean).join("\n\n"), givenFiles(files));
    } catch (e) {
      setError(message(e));
      setSending(false);
    }
  };

  const examples = (
    <div className="form-row">
      <h3>{style ? t("Images and documents (optional)") : t("Images and documents")}</h3>
      <p className="hint">
        {documents
          ? t("A document or slides whose look you like, a template, a logo: PDF, images, LaTeX, Word or PowerPoint. They go to your AI provider when the agent looks at them.")
          : t("Figures you like, an article, a guide or a template: images, PDF, Word, PowerPoint or text. They go to your AI provider when the agent looks at them.")}
      </p>
      <AttachmentList files={files} onRemove={(id) => setFiles((now) => now.filter((f) => f.id !== id))} />
      <FilePicker onPick={(picked) => void add(picked)}>
        <ImagePlus size={18} aria-hidden="true" />
        {t("Choose files, drop them here or paste an image")}
      </FilePicker>
    </div>
  );
  const address = (
    <label className="form-row">
      <h3>{style ? t("Web pages (optional)") : t("Web pages")}</h3>
      <p className="hint">
        {documents
          ? t("Instructions of a conference or a journal, a template, the page of a visual identity. One address per line.")
          : t("Instructions of a conference or a journal, a guide, a PDF, an article whose figures you like. One address per line.")}
      </p>
      <textarea
        rows={4}
        spellCheck={false}
        value={pages}
        placeholder="https://www.usenix.org/conference/osdi27/call-for-papers"
        onChange={(e) => setPages(e.target.value)}
      />
    </label>
  );
  const wishes = (
    <label className="form-row">
      <h3>{style ? t("What should change") : t("What you want besides (optional)")}</h3>
      <textarea
        autoFocus={!!style}
        rows={4}
        maxLength={4000}
        value={wish}
        placeholder={
          documents
            ? t("e.g. sober slides in dark blue, the logo of the laboratory on the first page, large figures")
            : t("e.g. the font of the article, larger labels, colours that stay readable in greyscale")
        }
        onChange={(e) => setWish(e.target.value)}
      />
    </label>
  );

  return (
    <form
      className="form"
      {...zone}
      onSubmit={(e) => {
        e.preventDefault();
        void send();
      }}
    >
      <p className="hint">
        {t("The agent looks at what you give, writes the style and asks you before it saves it. You then tell it what you do not like, in the same conversation.")}
      </p>
      {!style && examples}
      {!style && address}
      {!style && (
        <label className="form-row">
          <h3>{t("Name (optional)")}</h3>
          <input maxLength={80} value={name} placeholder={t("e.g. My thesis, Our lab")} onChange={(e) => setName(e.target.value)} />
        </label>
      )}
      {wishes}
      {style && examples}
      {style && address}
      {usable.length > 1 && (
        <label className="form-row">
          <h3>{t("Project of the conversation")}</h3>
          <select value={project} onChange={(e) => setProject(e.target.value)}>
            {usable.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      )}
      {usable.length === 0 && <p className="notice">{t("Create a project first: the conversation with the agent takes place in it.")}</p>}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <div className="dialog-foot">
        <button type="button" className="button" onClick={onCancel}>
          {t("Cancel")}
        </button>
        <button
          className="button primary"
          disabled={sending || !project || (addresses.length + files.length === 0 && !wish.trim())}
        >
          {t("Ask the agent")}
        </button>
      </div>
    </form>
  );
}

const latest = (projects: Project[]) => projects.reduce<Project | undefined>((a, b) => (a && a.opened >= b.opened ? a : b), undefined);

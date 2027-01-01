import { FileText, FileUp, Plus } from "lucide-react";
import type { ProjectApi } from "./api";
import { FilePicker, givenFiles, useFiles } from "./Attachments";
import { describe, MAX_SOURCES, SOURCES } from "./DocumentView";
import type { DocumentList } from "./documents";
import { ago, t } from "./i18n";
import { useShared } from "./shared";

interface Props {
  api: ProjectApi;
  list: DocumentList;
  onOpen: (name: string) => void;
  onNew: () => void;
}

/** Documents of the project, with their first page. */
export function Documents({ api, list, onOpen, onNew }: Props) {
  const { configure, report } = useShared();
  const { add, zone } = useFiles({
    files: [],
    max: MAX_SOURCES,
    onError: report,
    onFiles: (change) => void api.bringDocument(givenFiles(change([]))).then(({ name }) => onOpen(name), report),
  });
  const actions = (
    <div className="actions">
      <button type="button" className="button primary" onClick={onNew}>
        <Plus size={16} aria-hidden="true" />
        {t("New document")}
      </button>
      <FilePicker icon={FileUp} label={t("Open a LaTeX document")} plain accept={SOURCES} onPick={(picked) => void add(picked)} />
    </div>
  );
  const { available, documents } = list;
  return (
    <div className="documents" {...zone}>
      {!available && (
        <p className="notice">
          {t("No LaTeX compiler was found on this machine, so no PDF can be made.")}
          <button type="button" className="button small" onClick={() => configure("latex")}>
            {t("Choose a compiler")}
          </button>
        </p>
      )}
      {documents.length === 0 ? (
        <div className="nothing-yet">
          <span className="badge-icon">
            <FileText size={22} aria-hidden="true" />
          </span>
          <h2>{t("Make a report or slides from your figures")}</h2>
          <p>{t("The agent writes the text from the figures, their explanations and the numbers they computed. You get a PDF and its LaTeX sources.")}</p>
          {actions}
        </div>
      ) : (
        <>
          {actions}
          <ul className="document-cards">
            {documents.map((document) => {
              const { name, title, kind, compiled, updated } = document;
              return (
                <li key={name}>
                  <button type="button" className="document-card" data-kind={kind} onClick={() => onOpen(name)}>
                    <span className="style-picture">
                      {compiled?.pdf_at ? (
                        <img src={api.pageUrl(name, 1, 480, compiled.pdf_at)} alt="" loading="lazy" />
                      ) : (
                        <FileText size={22} aria-hidden="true" />
                      )}
                    </span>
                    <strong title={title}>{title}</strong>
                    <small>
                      {describe(document)} · {ago(updated, "long")}
                    </small>
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}

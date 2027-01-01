import {
  Archive,
  ChartSpline,
  ChevronRight,
  BookText,
  Database,
  FileText,
  Folder,
  FolderPlus,
  Maximize2,
  Minimize2,
  Search,
  Table2,
  Workflow,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import type { DataFile, Project, ProjectApi } from "./api";
import { DataView } from "./DataView";
import { DiagramDialog } from "./DiagramDialog";
import { CreateDialog, type Beginning } from "./DocumentDialogs";
import { Documents } from "./Documents";
import type { DocumentList } from "./documents";
import { DocumentView } from "./DocumentView";
import { FigureView } from "./FigureView";
import { fileSize, formatNumber, t } from "./i18n";
import { useShared } from "./shared";
import type { StyleEditor } from "./style";
import { IconButton } from "./ui";

const SHOWN = 300;
export type BenchTab = "figures" | "documents" | "data";

interface Props {
  api: ProjectApi;
  tab: BenchTab;
  onTab: (tab: BenchTab) => void;
  figures: string[] | null;
  figure: string;
  onFigure: (name: string) => void;
  /** A figure that was just created. */
  onDrawn: (name: string) => void;
  documents: DocumentList | null;
  /** Document that is open, or "". */
  document: string;
  onDocument: (name: string) => void;
  files: DataFile[] | null;
  file: string;
  onFile: (path: string) => void;
  project: Project;
  revision: number;
  onChanged: () => Promise<unknown>;
  onAsk: (text: string) => void;
  editor: StyleEditor;
  styling: boolean;
  onStyling: (on: boolean) => void;
  selected: string;
  onSelect: (id: string) => void;
  wide: boolean;
  onWide: (wide: boolean) => void;
  onClose: () => void;
}

/** Figures and data of the project. */
export function Bench(props: Props) {
  const { api, tab, onTab, figures, figure, files, file, onFile, wide, onWide, onClose, onAsk } = props;
  const { documents, document, onDocument } = props;
  const [beginning, setBeginning] = useState<Beginning | null>(null);
  const [drawing, setDrawing] = useState(false);
  const tabs = [
    { id: "figures", icon: ChartSpline, name: t("Figures"), size: figures?.length },
    { id: "documents", icon: BookText, name: t("Documents"), size: documents?.documents.length },
    { id: "data", icon: Database, name: t("Data"), size: files?.length },
  ] as const;
  return (
    <aside className="bench" aria-label={t("Figures and data")}>
      {beginning && (
        <CreateDialog
          api={api}
          figures={figures ?? []}
          beginning={beginning}
          onCreated={(name) => {
            setBeginning(null);
            onDocument(name);
            onTab("documents");
          }}
          onClose={() => setBeginning(null)}
        />
      )}
      {drawing && (
        <DiagramDialog
          api={api}
          onCreated={(name) => {
            setDrawing(false);
            props.onDrawn(name);
          }}
          onClose={() => setDrawing(false)}
        />
      )}
      <header className="bar">
        <div className="tabs" role="tablist">
          {tabs.map(({ id, icon: Icon, name, size }) => (
            <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => onTab(id)}>
              <Icon size={15} aria-hidden="true" />
              {name}
              {Boolean(size) && <small>{formatNumber(size!)}</small>}
            </button>
          ))}
        </div>
        <span className="space" />
        {tab === "figures" && <IconButton icon={Workflow} label={t("New diagram")} onClick={() => setDrawing(true)} />}
        <IconButton
          icon={wide ? Minimize2 : Maximize2}
          label={wide ? t("Show the conversation") : t("Use the whole width")}
          onClick={() => onWide(!wide)}
        />
        <IconButton icon={X} label={t("Hide the figures and the data")} onClick={onClose} />
      </header>
      {tab === "figures" ? (
        <>
          {figures && figures.length > 1 && <Strip {...props} figures={figures} />}
          <div className="bench-body" key={figure}>
            {figure && (
              <FigureView
                api={api}
                name={figure}
                revision={props.revision}
                onChanged={props.onChanged}
                onAsk={onAsk}
                editor={props.editor}
                styling={props.styling}
                onStyling={props.onStyling}
                selected={props.selected}
                onSelect={props.onSelect}
                onDocument={(kind) => setBeginning({ kind })}
              />
            )}
            {figures?.length === 0 && (
              <div className="nothing-yet">
                <span className="badge-icon">
                  <ChartSpline size={22} aria-hidden="true" />
                </span>
                <h2>{t("No figure yet")}</h2>
                <p>{t("Ask for one in the conversation: it appears here as soon as it is drawn.")}</p>
                <button type="button" className="button" onClick={() => setDrawing(true)}>
                  <Workflow size={15} aria-hidden="true" />
                  {t("New diagram")}
                </button>
              </div>
            )}
          </div>
        </>
      ) : tab === "documents" ? (
        <div className="bench-body" data-open={document !== ""} key={document}>
          {document ? (
            <DocumentView
              api={api}
              name={document}
              revision={props.revision}
              figures={figures ?? []}
              onAsk={onAsk}
              onBack={() => {
                onDocument("");
                void props.onChanged();
              }}
              onRemoved={() => {
                onDocument("");
                void props.onChanged();
              }}
              onOther={(from) => setBeginning({ from, kind: from.kind === "slides" ? "report" : "slides" })}
            />
          ) : (
            documents && <Documents api={api} list={documents} onOpen={onDocument} onNew={() => setBeginning({})} />
          )}
        </div>
      ) : (
        <div className="bench-body" key={file}>
          {file ? (
            <DataView api={api} path={file} onBack={() => onFile("")} onAsk={onAsk} />
          ) : (
            files && <Files files={files} project={props.project} onFile={onFile} />
          )}
        </div>
      )}
    </aside>
  );
}

interface StripProps {
  api: ProjectApi;
  figures: string[];
  figure: string;
  onFigure: (name: string) => void;
  revision: number;
}

function Strip({ api, figures, figure, onFigure, revision }: StripProps) {
  return (
    <ul className="strip" aria-label={t("Figures")}>
      {figures.map((name) => (
        <li key={name}>
          <button
            type="button"
            title={name}
            aria-current={name === figure ? "true" : undefined}
            ref={(node) => {
              if (name === figure) node?.scrollIntoView({ block: "nearest", inline: "nearest" });
            }}
            onClick={() => onFigure(name)}
          >
            <span className="thumb">
              <img
                src={api.exportUrl(name, "png", revision)}
                alt=""
                onLoad={(e) => (e.currentTarget.style.visibility = "visible")}
                onError={(e) => (e.currentTarget.style.visibility = "hidden")}
              />
            </span>
            <small>{name}</small>
          </button>
        </li>
      ))}
    </ul>
  );
}

const ICONS: [RegExp, typeof FileText][] = [
  [/\.(zip|tar|tgz|tar\.\w+)$/, Archive],
  [/\.(csv|tsv|parquet|xlsx?|ods|feather|arrow|npy|npz|h5|hdf5|nc|sqlite|db)(\.\w+)?$/, Table2],
];
const iconOf = (path: string) => ICONS.find(([kind]) => kind.test(path.toLowerCase()))?.[1] ?? FileText;

interface FilesProps {
  files: DataFile[];
  project: Project;
  onFile: (path: string) => void;
}

/** Files of every folder of the project. Those of an added folder start with its alias. */
function Files({ files, project, onFile }: FilesProps) {
  const { addFolder } = useShared();
  const { folders } = project;
  const [filter, setFilter] = useState("");
  const shown = useMemo(() => {
    const wanted = filter.toLowerCase();
    return files.filter((f) => f.path.toLowerCase().includes(wanted));
  }, [files, filter]);
  const groups = [
    { alias: "", path: "", files: shown.filter((f) => !f.path.startsWith("@")) },
    ...folders.map(({ alias, path }) => ({
      alias,
      path,
      files: shown.filter((f) => f.path.startsWith(`@${alias}/`)),
    })),
  ].filter((group) => group.alias || !project.own || group.files.length > 0);
  if (files.length === 0) {
    return (
      <div className="nothing-yet">
        <span className="badge-icon">
          <Database size={22} aria-hidden="true" />
        </span>
        <h2>{t("No data file")}</h2>
        <p>{t("Add the folder that holds your files: they are only read.")}</p>
        <button type="button" className="button" onClick={() => addFolder(project)}>
          <FolderPlus size={15} aria-hidden="true" />
          {t("Add a folder")}
        </button>
      </div>
    );
  }
  return (
    <div className="files">
      <label className="search">
        <Search size={14} aria-hidden="true" />
        <input
          aria-label={t("Filter the files")}
          placeholder={t("Filter the files")}
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      </label>
      {folders.length === 0 ? (
        <FileList files={shown} prefix="" onFile={onFile} />
      ) : (
        groups.map((group) => (
          <details key={group.alias} open>
            <summary title={group.path}>
              <ChevronRight className="chevron" size={14} aria-hidden="true" />
              <Folder size={15} aria-hidden="true" />
              {group.alias || t("Main folder")}
              <small>{formatNumber(group.files.length)}</small>
            </summary>
            <FileList files={group.files} prefix={group.alias && `@${group.alias}/`} onFile={onFile} />
          </details>
        ))
      )}
    </div>
  );
}

interface FileListProps {
  files: DataFile[];
  /** Start of the paths, already told by the title of the group. */
  prefix: string;
  onFile: (path: string) => void;
}

function FileList({ files, prefix, onFile }: FileListProps) {
  return (
    <>
      <ul>
        {files.slice(0, SHOWN).map(({ path, size }) => {
          const Icon = iconOf(path);
          return (
            <li key={path}>
              <button type="button" className="row" title={path} onClick={() => onFile(path)}>
                <Icon size={15} aria-hidden="true" />
                <span className="label">{path.slice(prefix.length)}</span>
                <small>{fileSize(size)}</small>
              </button>
            </li>
          );
        })}
      </ul>
      {files.length > SHOWN && (
        <p className="hint">{t("{n} other files, use the filter.", { n: formatNumber(files.length - SHOWN) })}</p>
      )}
    </>
  );
}

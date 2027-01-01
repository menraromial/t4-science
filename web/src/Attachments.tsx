import { FileText, Image as Picture, Paperclip, X } from "lucide-react";
import { useRef, useState, type ClipboardEvent, type DragEvent, type ReactNode } from "react";
import type { GivenFile } from "./api";
import { fileSize, t } from "./i18n";
import { IconButton } from "./ui";

const MAX_FILES = 10;
const MAX_BYTES = 40_000_000;
const SHOWN = /^image\/(png|jpeg|webp|gif|bmp)$/;
const ACCEPTED = "image/*,.pdf,.docx,.pptx,.svg,.tex,.cls,.sty,.bib,.md,.txt,.html,.mplstyle,.json,.yaml,.yml";

/** File chosen by the user, kept in the page until the message is sent. */
export interface Attachment {
  id: number;
  name: string;
  size: number;
  /** Address that holds the content: "data:type;base64,...". */
  url: string;
  picture: boolean;
}

let next = 0;

const read = (file: File) =>
  new Promise<Attachment>((done, fail) => {
    const reader = new FileReader();
    reader.onerror = () => fail(new Error(t("{name} cannot be read.", { name: file.name })));
    reader.onload = () =>
      done({ id: next++, name: file.name, size: file.size, url: String(reader.result), picture: SHOWN.test(file.type) });
    reader.readAsDataURL(file);
  });

/** What the server receives. */
export const givenFiles = (files: Attachment[]): GivenFile[] =>
  files.map(({ name, url }) => ({ name, data: url.slice(url.indexOf(",") + 1) }));

interface FilesState {
  files: Attachment[];
  onFiles: (change: (now: Attachment[]) => Attachment[]) => void;
  onError: (error: unknown) => void;
}

/** Files that are chosen, dropped or pasted. */
export function useFiles({ files, onFiles, onError }: FilesState) {
  const [over, setOver] = useState(false);
  const inside = useRef(0);
  const add = async (given: File[]) => {
    try {
      if (files.length + given.length > MAX_FILES) {
        throw new Error(t("A message holds {count} files at most.", { count: MAX_FILES }));
      }
      if ([...files, ...given].reduce((sum, f) => sum + f.size, 0) > MAX_BYTES) {
        throw new Error(t("The files of a message are too large (40 MB at most)."));
      }
      const added = await Promise.all(given.map(read));
      onFiles((now) => [...now, ...added].slice(0, MAX_FILES));
    } catch (e) {
      onError(e);
    }
  };
  const hasFiles = (e: DragEvent) => e.dataTransfer.types.includes("Files");
  const leave = () => {
    inside.current = 0;
    setOver(false);
  };
  return {
    add,
    zone: {
      "data-over": over || undefined,
      onDragEnter: (e: DragEvent) => {
        if (!hasFiles(e)) return;
        inside.current += 1;
        setOver(true);
      },
      onDragLeave: (e: DragEvent) => {
        if (hasFiles(e) && --inside.current <= 0) leave();
      },
      onDragOver: (e: DragEvent) => {
        if (hasFiles(e)) e.preventDefault();
      },
      onDrop: (e: DragEvent) => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        leave();
        void add([...e.dataTransfer.files]);
      },
      onPaste: (e: ClipboardEvent) => {
        const pasted = [...e.clipboardData.files];
        // a text copied from a word processor also comes with a picture of itself
        if (pasted.length === 0 || e.clipboardData.types.includes("text/plain")) return;
        e.preventDefault();
        void add(pasted);
      },
    },
  };
}

interface PickerProps {
  onPick: (files: File[]) => void;
  /** Content of a wide button. A small one with a paperclip without it. */
  children?: ReactNode;
}

/** Opens the list of files of the system. */
export function FilePicker({ onPick, children }: PickerProps) {
  const input = useRef<HTMLInputElement>(null);
  const open = () => input.current?.click();
  return (
    <>
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept={ACCEPTED}
        onChange={(e) => {
          onPick([...(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
      {children ? (
        <button type="button" className="drop" onClick={open}>
          {children}
        </button>
      ) : (
        <IconButton icon={Paperclip} label={t("Add pictures or documents")} onClick={open} />
      )}
    </>
  );
}

interface ListProps {
  files: Attachment[];
  onRemove: (id: number) => void;
}

/** Chosen files, each with a button that removes it. */
export function AttachmentList({ files, onRemove }: ListProps) {
  if (files.length === 0) return null;
  return (
    <ul className="attachments">
      {files.map((file) => (
        <li key={file.id} className="attachment">
          {file.picture ? <img src={file.url} alt="" /> : <FileIcon name={file.name} />}
          <span className="attachment-text">
            <span title={file.name}>{file.name}</span>
            <small>{fileSize(file.size)}</small>
          </span>
          <IconButton icon={X} size={14} label={t("Remove {name}", { name: file.name })} onClick={() => onRemove(file.id)} />
        </li>
      ))}
    </ul>
  );
}

const PICTURE = /\.(png|jpe?g|webp|gif|bmp|tiff?)$/i;

function FileIcon({ name }: { name: string }) {
  const Icon = PICTURE.test(name) ? Picture : FileText;
  return (
    <span className="attachment-icon" aria-hidden="true">
      <Icon size={18} />
    </span>
  );
}

interface SentProps {
  names: string[];
  urlOf: (name: string) => string;
}

/** Files of a message already sent. A picture or a PDF opens in another tab. */
export function SentFiles({ names, urlOf }: SentProps) {
  return (
    <ul className="attachments sent">
      {names.map((name) => {
        const picture = PICTURE.test(name);
        const content = picture ? (
          <img src={urlOf(name)} alt={name} loading="lazy" />
        ) : (
          <>
            <FileIcon name={name} />
            <span className="attachment-text">
              <span title={name}>{name}</span>
            </span>
          </>
        );
        return (
          <li key={name} className="attachment" data-picture={picture || undefined}>
            {picture || /\.pdf$/i.test(name) ? (
              <a href={urlOf(name)} target="_blank" rel="noreferrer" title={name}>
                {content}
              </a>
            ) : (
              content
            )}
          </li>
        );
      })}
    </ul>
  );
}

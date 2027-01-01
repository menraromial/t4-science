import type { EditorView } from "@codemirror/view";
import { X } from "lucide-react";
import { useState } from "react";
import type { ProjectApi } from "./api";
import type { DocumentPicture, TextDocument } from "./documents";
import { count, t } from "./i18n";
import { useShared } from "./shared";
import { IconButton } from "./ui";

/** What LaTeX shows, and the other pictures, which the server turns into PNG. */
export const PICTURES = "image/*,.pdf,.eps";
const PICTURE = /\.(png|jpe?g|webp|gif|bmp|tiff?|pdf|eps)$/i;
export const isPicture = (file: File) => PICTURE.test(file.name) || file.type.startsWith("image/");

const START = "\\begin{document}";
const END = "\\end{document}";

export interface Spot {
  from: number;
  to: number;
  /** The line there is empty: the passage takes its place. */
  empty: boolean;
}

const spotAt = ({ state: { doc } }: EditorView, position: number): Spot => {
  const line = doc.lineAt(position);
  const empty = line.text.trim() === "";
  return { from: empty ? line.from : line.to, to: line.to, empty };
};

/** Where a passage goes: after the line of the cursor, or at the end of the text from the preamble. */
export function spotOf(view: EditorView): Spot {
  const source = view.state.doc.toString();
  const head = view.state.selection.main.head;
  const start = source.indexOf(START);
  const end = source.lastIndexOf(END);
  const outside = start >= 0 && end > start && (head < start + START.length || head > end);
  return spotAt(view, outside ? Math.max(end - 1, 0) : head);
}

/** LaTeX that shows pictures, and where: each on its slide, or in its figure. */
export function picturePassage(view: EditorView, kind: TextDocument["kind"], pictures: DocumentPicture[]) {
  const source = view.state.doc.toString();
  const slides = kind === "slides";
  const size = slides ? "width=\\linewidth,height=0.7\\textheight,keepaspectratio" : "width=0.8\\linewidth";
  const shown = pictures.map(
    ({ name, pages }) => `  \\includegraphics[${pages > 1 ? "page=1," : ""}${size}]{${name}}\n`,
  );
  const alone = shown.map((line) =>
    slides
      ? `\\begin{frame}{}\n  \\centering\n${line}\\end{frame}\n`
      : `\\begin{figure}[htbp]\n  \\centering\n${line}  \\caption{}\n\\end{figure}\n`,
  );
  const spot = spotOf(view);
  for (const name of slides ? ["frame"] : ["figure*", "figure"]) {
    const begin = source.lastIndexOf(`\\begin{${name}}`, spot.from);
    const close = `\\end{${name}}`;
    const end = begin < 0 ? -1 : source.indexOf(close, begin);
    if (end < spot.from) continue;
    // a slide or a figure that waits for its picture, else the next one
    const waits = shown.length === 1 && !/\\(?:includegraphics|titlepage|maketitle)/.test(source.slice(begin, end));
    return waits ? { text: shown[0]!, spot } : { text: alone.join("\n"), spot: spotAt(view, end + close.length) };
  }
  return { text: alone.join("\n"), spot };
}

interface Props {
  api: ProjectApi;
  document: TextDocument;
  /** Text on the screen, to warn when it still shows the picture. */
  source: string;
  onInsert: (picture: DocumentPicture) => void;
  onRemoved: () => Promise<void>;
}

/** Pictures of the document. A click puts one in the source. */
export function PictureTray({ api, document, source, onInsert, onRemoved }: Props) {
  const { confirm, report } = useShared();
  const remove = async ({ name }: DocumentPicture) => {
    const agreed = await confirm({
      title: t("Delete the file {name}?", { name }),
      text: source.includes(name)
        ? t("The source still shows it. Also remove the line that names it.")
        : t("You will have to add it again to use it."),
      action: t("Delete"),
      danger: true,
    });
    if (agreed) await api.removeSource(document.name, name).then(onRemoved).catch(report);
  };
  return (
    <ul className="picture-tray" aria-label={t("Pictures of the document")}>
      {document.pictures.map((picture) => {
        const short = picture.name.slice(picture.name.lastIndexOf("/") + 1);
        return (
          <li key={picture.name}>
            <button type="button" title={t("Insert {name}", { name: picture.name })} onClick={() => onInsert(picture)}>
              <Thumbnail url={api.pictureUrl(document.name, picture.name, Math.max(document.updated, document.compiled?.at ?? 0))} name={short} />
              <small>{short}</small>
              {picture.pages > 1 && <small className="muted">{count(picture.pages, "{n} page", "{n} pages")}</small>}
            </button>
            <IconButton icon={X} size={12} label={t("Delete {name}", { name: picture.name })} onClick={() => void remove(picture)} />
          </li>
        );
      })}
    </ul>
  );
}

/** An EPS file has a picture once it is compiled. */
function Thumbnail({ url, name }: { url: string; name: string }) {
  const [absent, setAbsent] = useState("");
  return (
    <span className="thumb">
      {absent === url ? name.slice(name.lastIndexOf(".") + 1).toUpperCase() : <img src={url} alt="" onError={() => setAbsent(url)} />}
    </span>
  );
}

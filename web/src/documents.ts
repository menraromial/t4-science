import { useCallback, useEffect, useRef, useState } from "react";
import { message, Refusal, type GivenFile, type ProjectApi } from "./api";
import type { Language, TextKey } from "./i18n";

export type DocumentKind = "report" | "slides" | "article";

export interface Problem {
  level: "error" | "warning";
  file: string;
  /** 0 when it is unknown. */
  line: number;
  text: string;
}

export interface DocumentPicture {
  name: string;
  /** More than 1 for some PDF files. */
  pages: number;
}

export interface TextDocument {
  name: string;
  title: string;
  kind: DocumentKind;
  main: string;
  engine: string;
  figure_style: string;
  language: Language;
  created: number;
  updated: number;
  files: { name: string; size: number; text: boolean }[];
  /** Pictures and PDF files added to it, without the figures of the project. */
  pictures: DocumentPicture[];
  /** Those of the project that it shows. */
  figures: string[];
  compiled: {
    ok: boolean;
    at: number;
    engine: string;
    problems: Problem[];
    /** Size of each page, in points. */
    pages: [number, number][];
    pdf_at: number;
  } | null;
}

export interface DocumentList {
  /** False when LaTeX is not installed. */
  available: boolean;
  documents: TextDocument[];
}

export interface DocumentDraft {
  title: string;
  author: string;
  style: string;
  figures: string[];
  language: Language;
}

export type DocumentChanges = Partial<Pick<TextDocument, "title" | "engine" | "figure_style" | "language">>;

export interface DocumentStyle {
  id: string;
  name: string;
  kind: DocumentKind;
  notes: string;
  figure_style: string;
  own: boolean;
  /** Date of its picture, if it has one. */
  preview: number | null;
  /** Only when it has just been tried. */
  problems?: Problem[];
}

export interface DocumentStyleDraft {
  name: string;
  kind: DocumentKind;
  notes: string;
  figure_style: string;
  files?: GivenFile[];
  /** Document whose look is taken. */
  project?: string;
  document?: string;
}

/** A place on a page, in points from its top left corner. */
export interface Place {
  page: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export const KINDS: { value: DocumentKind; label: TextKey }[] = [
  { value: "report", label: "Report" },
  { value: "slides", label: "Slides" },
  { value: "article", label: "Article" },
];
export const kindName = (kind: DocumentKind) => KINDS.find((k) => k.value === kind)!.label;

export const previewUrl = (style: DocumentStyle) =>
  `/api/document-styles/${style.id}/preview?v=${style.preview ?? 0}`;

const PAUSE = 900; // milliseconds without typing before the text is saved and compiled

interface Source {
  file: string;
  text: string;
  /** Mark of the text that the server has. */
  mark: string;
  saved: boolean;
}

/** A document on the screen: its source is saved while it is typed, then compiled. */
export function useDocument(api: ProjectApi, name: string, revision: number, byAgent: boolean) {
  const [document, setDocument] = useState<TextDocument | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [failure, setFailure] = useState("");
  const now = useRef<Source | null>(null);
  const compiling = useRef(false);
  const again = useRef(false);
  const saving = useRef<Promise<unknown>>(Promise.resolve());

  const keep = useCallback((next: Source | null) => {
    now.current = next;
    setSource(next);
  }, []);

  /** Make the PDF again, unless the agent is the one that does it. */
  const compile = useCallback(async () => {
    if (byAgent) return setDocument(await api.document(name));
    again.current = compiling.current;
    if (compiling.current) return;
    compiling.current = true;
    setBusy(true);
    try {
      do {
        again.current = false;
        setDocument(await api.compile(name));
      } while (again.current);
      setFailure("");
    } catch (e) {
      setFailure(message(e));
    } finally {
      compiling.current = false;
      setBusy(false);
    }
  }, [api, name, byAgent]);

  /** False if the text could not be saved. `force` replaces what was written elsewhere. */
  const save = useCallback(
    (force = false) => {
      const step = saving.current.then(async () => {
        const sent = now.current;
        if (!sent || sent.saved) return true;
        try {
          const { mark } = await api.saveSource(name, sent.file, sent.text, force ? null : sent.mark);
          const after = now.current;
          if (after?.file === sent.file) keep({ ...after, mark, saved: after.text === sent.text });
          setConflict(false);
          return true;
        } catch (e) {
          if (e instanceof Refusal && e.status === 409) setConflict(true);
          else setFailure(message(e));
          return false;
        }
      });
      saving.current = step;
      return step;
    },
    [api, name, keep],
  );

  const open = useCallback(
    async (file: string) => {
      if (now.current?.file === file || !(await save())) return;
      try {
        const { text, mark } = await api.source(name, file);
        keep({ file, text, mark, saved: true });
      } catch (e) {
        setFailure(message(e));
      }
    },
    [api, name, keep, save],
  );

  /** Read again what the agent has written. */
  const reload = useCallback(
    async (force = false) => {
      const shown = now.current;
      if (!shown) return;
      const { text, mark } = await api.source(name, shown.file);
      const last = now.current;
      if (last?.file !== shown.file || last.mark === mark) return;
      if (last.saved || force) {
        keep({ file: shown.file, text, mark, saved: true });
        setConflict(false);
      } else setConflict(true);
    },
    [api, name, keep],
  );

  useEffect(() => {
    let current = true;
    api.document(name).then(
      (found) => {
        if (!current) return;
        setDocument(found);
        if (now.current) reload().catch(() => undefined);
        else void open(found.main);
        // also when a figure has been drawn again
        void compile();
      },
      (e) => current && setFailure(message(e)),
    );
    return () => {
      current = false;
    };
  }, [api, name, revision, compile, open, reload]);

  const typed = source && !source.saved && !conflict ? source.text : null;
  useEffect(() => {
    if (typed === null) return;
    const timer = window.setTimeout(() => void save().then((done) => (done ? compile() : undefined)), PAUSE);
    return () => window.clearTimeout(timer);
  }, [typed, save, compile]);

  // what is typed just before leaving the document
  useEffect(() => () => void save(), [save]);

  const type = useCallback(
    (text: string) => {
      const before = now.current;
      if (before && before.text !== text) keep({ ...before, text, saved: false });
    },
    [keep],
  );

  return { document, setDocument, source, type, open, save, reload, compile, busy, conflict, failure };
}
export type DocumentState = ReturnType<typeof useDocument>;

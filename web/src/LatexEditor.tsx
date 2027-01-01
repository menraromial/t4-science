import { autocompletion, type Completion, type CompletionContext } from "@codemirror/autocomplete";
import { StreamLanguage } from "@codemirror/language";
import { stex } from "@codemirror/legacy-modes/mode/stex";
import { lintGutter, setDiagnostics, type Diagnostic } from "@codemirror/lint";
import { Prec } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import CodeMirror from "@uiw/react-codemirror";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Problem } from "./documents";
import { useDark } from "./theme";

const COMMANDS = [
  ..."section subsection subsubsection paragraph textbf textit emph texttt footnote label ref eqref cite citep citet".split(" "),
  ..."includegraphics caption centering figvalue href url item frac sqrt sum int alpha beta gamma delta lambda mu sigma".split(" "),
  ..."leq geq neq approx times cdot mathrm mathbf left right hline toprule midrule bottomrule pause alert".split(" "),
  ..."node draw path coordinate foreach".split(" "),
];
const ENVIRONMENTS = [
  ..."figure figure* table table* tabular equation equation* align align* itemize enumerate description".split(" "),
  ..."center quote abstract frame columns column block keypoints diagram tikzpicture scope".split(" "),
];

interface Props {
  value: string;
  onChange: (value: string) => void;
  problems: Problem[];
  /** Line to show. `id` grows each time. */
  goal: { line: number; id: number };
  figures: string[];
  /** Names of the pictures of the document. */
  pictures: string[];
  /** Keys of the bibliography. */
  entries: string[];
  /** Ctrl+Enter on a line. */
  onLocate: (line: number) => void;
  onReady?: (view: EditorView) => void;
}

/** Editor of a LaTeX source. Loaded when a source is opened, like the other editor. */
export default function LatexEditor({ value, onChange, problems, goal, figures, pictures, entries, onLocate, onReady }: Props) {
  const [view, setView] = useState<EditorView | null>(null);
  const known = useRef({ figures, pictures, entries, onLocate });
  known.current = { figures, pictures, entries, onLocate };
  const extensions = useMemo(
    () => [
      StreamLanguage.define(stex),
      EditorView.lineWrapping,
      lintGutter(),
      autocompletion({ override: [(context) => complete(context, known.current)] }),
      // before the usual keys, which insert a line
      Prec.highest(
        keymap.of([
          {
            key: "Mod-Enter",
            run: ({ state }) => {
              known.current.onLocate(state.doc.lineAt(state.selection.main.head).number);
              return true;
            },
          },
        ]),
      ),
    ],
    [],
  );

  useEffect(() => {
    if (!view) return;
    const marks = problems.filter((p) => p.line > 0 && p.line <= view.state.doc.lines);
    const diagnostics = marks.map<Diagnostic>((p) => {
      const line = view.state.doc.line(p.line);
      const start = line.from + (line.text.length - line.text.trimStart().length);
      return { from: Math.min(start, line.to), to: line.to, severity: p.level, message: p.text };
    });
    view.dispatch(setDiagnostics(view.state, diagnostics));
  }, [view, problems]);

  useEffect(() => {
    if (!view || goal.line < 1) return;
    const line = view.state.doc.line(Math.min(goal.line, view.state.doc.lines));
    view.dispatch({
      selection: { anchor: line.from },
      effects: EditorView.scrollIntoView(line.from, { y: "center" }),
    });
    view.focus();
  }, [view, goal]);

  return (
    <CodeMirror
      className="latex"
      height="100%"
      value={value}
      extensions={extensions}
      basicSetup={{ autocompletion: false, foldGutter: false }}
      theme={useDark() ? "dark" : "light"}
      onChange={onChange}
      onCreateEditor={(created) => {
        setView(created);
        onReady?.(created);
      }}
    />
  );
}

/** What can be written at the cursor: a command, a label, a reference, a figure, a value. */
function complete(context: CompletionContext, { figures, pictures, entries }: Pick<Props, "figures" | "pictures" | "entries">) {
  const inside = context.matchBefore(/\\(\w+)\*?(?:\[[^\]]*\])?\{[^{}]*/);
  if (inside) {
    const command = /^\\(\w+)/.exec(inside.text)![1]!;
    const typed = inside.text.slice(inside.text.lastIndexOf("{") + 1);
    const start = command.startsWith("cite") ? typed.lastIndexOf(",") + 1 : 0;
    const options = (names: string[], type: string): Completion[] => names.map((label) => ({ label, type }));
    const from = context.pos - typed.length + start;
    if (/ref$/.test(command)) {
      const labels = [...context.state.doc.toString().matchAll(/\\label\{([^}]+)\}/g)].map((m) => m[1]!);
      return { from, options: options([...new Set(labels)], "constant") };
    }
    if (command.startsWith("cite")) return { from, options: options(entries, "constant") };
    if (command === "begin" || command === "end") return { from, options: options(ENVIRONMENTS, "type") };
    if (command === "includegraphics") {
      return { from, options: options([...pictures, ...figures.map((name) => `figures/${name}.pdf`)], "constant") };
    }
    if (command === "logo") return { from, options: options(pictures, "constant") };
    if (command === "figvalue") return { from, options: options(figures, "constant") };
    return null;
  }
  const word = context.matchBefore(/\\\w*/);
  if (!word) return null;
  return { from: word.from, options: ["begin", ...COMMANDS].map((name) => ({ label: `\\${name}`, type: "keyword" })) };
}

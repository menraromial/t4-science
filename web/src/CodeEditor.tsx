import { python } from "@codemirror/lang-python";
import { EditorView } from "@codemirror/view";
import CodeMirror from "@uiw/react-codemirror";
import { useEffect, useState } from "react";
import { useDark } from "./theme";

const extensions = [python()];

interface Props {
  value: string;
  onChange: (value: string) => void;
  /** Line to show. `id` grows each time. */
  goal: { line: number; id: number };
}

/** Loaded when the code is opened: it is the heaviest part of the interface. */
export default function CodeEditor({ goal, ...props }: Props) {
  const [view, setView] = useState<EditorView | null>(null);
  useEffect(() => {
    if (!view || goal.line < 1) return;
    const line = view.state.doc.line(Math.min(goal.line, view.state.doc.lines));
    view.dispatch({ selection: { anchor: line.from }, effects: EditorView.scrollIntoView(line.from, { y: "center" }) });
    view.dom.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [view, goal]);
  return (
    <CodeMirror
      className="code"
      value={props.value}
      extensions={extensions}
      theme={useDark() ? "dark" : "light"}
      onChange={props.onChange}
      onCreateEditor={setView}
    />
  );
}

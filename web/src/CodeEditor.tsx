import { python } from "@codemirror/lang-python";
import CodeMirror from "@uiw/react-codemirror";
import { useDark } from "./theme";

const extensions = [python()];

/** Loaded when the code is opened: it is the heaviest part of the interface. */
export default function CodeEditor(props: { value: string; onChange: (value: string) => void }) {
  return (
    <CodeMirror
      className="code"
      value={props.value}
      extensions={extensions}
      theme={useDark() ? "dark" : "light"}
      onChange={props.onChange}
    />
  );
}

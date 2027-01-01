import {
  BookText,
  ChevronDown,
  CircleAlert,
  CircleCheck,
  Download,
  FileText,
  History,
  Palette,
  PencilLine,
  Play,
  Plus,
  Presentation,
  RulerDimensionLine,
  Settings2,
  Shapes,
  Sparkles,
} from "lucide-react";
import { DropdownMenu } from "radix-ui";
import type { DocumentKind, Problem } from "./documents";
import { Fragment, lazy, Suspense, useCallback, useEffect, useState } from "react";
import { message, type Figure, type ProjectApi, type RunResult } from "./api";
import { useSketch } from "./diagram";
import { Explanation } from "./Explanation";
import { FigureCanvas } from "./FigureCanvas";
import { copyOf, grouped, styleName, widthsOf, withEdits, withoutEdits } from "./figureStyle";
import { FigureStyleDialog } from "./FigureStyleForm";
import { count, formatNumber, t } from "./i18n";
import { KeepModelDialog } from "./DiagramDialog";
import { DiagramEditor } from "./DiagramEditor";
import { useShared } from "./shared";
import type { StyleEditor } from "./style";
import { Menu, MenuChoice, MenuItem, MenuLine, MenuTitle, Segmented, Spinner, Tip } from "./ui";

const CodeEditor = lazy(() => import("./CodeEditor"));
const LatexEditor = lazy(() => import("./LatexEditor"));
const NOTHING: never[] = [];
const mm = (value: number) => formatNumber(Number(value.toFixed(1)));

interface Props {
  api: ProjectApi;
  name: string;
  revision: number;
  onChanged: () => Promise<unknown>;
  onAsk: (text: string) => void;
  editor: StyleEditor;
  styling: boolean;
  onStyling: (on: boolean) => void;
  selected: string;
  onSelect: (id: string) => void;
  /** Make a document with the figures of the project. */
  onDocument: (kind: DocumentKind) => void;
}

export function FigureView(props: Props) {
  const { api, name, revision, onChanged, onAsk, editor, styling, onStyling, selected, onSelect } = props;
  const [figure, setFigure] = useState<Figure | null>(null);
  const [edited, setEdited] = useState<string | null>(null);
  const [below, setBelow] = useState<"explanation" | "code">("explanation");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [problems, setProblems] = useState<Problem[]>(NOTHING);
  const [goal, setGoal] = useState({ line: 0, id: 0 });
  const [shaping, setShaping] = useState<"change" | "new" | null>(null);
  const [keeping, setKeeping] = useState(false);
  const { templates } = useShared().state;

  useEffect(() => {
    let current = true;
    api.figure(name).then(
      (found) => {
        if (!current) return;
        setFigure(found);
        // what was typed is now saved
        setEdited((now) => (now === found.script ? null : now));
      },
      (e) => current && setFailure(message(e)),
    );
    return () => {
      current = false;
    };
    // a style that changes can leave the drawing behind
  }, [api, name, revision, templates]);

  const perform = useCallback(
    async (action: () => Promise<RunResult>) => {
      setBusy(true);
      setFailure("");
      try {
        const result = await action();
        setProblems(result.problems);
        if (!result.ok) setFailure(result.output.trim());
        await onChanged();
      } catch (e) {
        setFailure(message(e));
      } finally {
        setBusy(false);
      }
    },
    [onChanged],
  );

  const sketch = useSketch({
    api,
    figure,
    edited,
    setEdited,
    onDrawn: (result) => {
      setProblems(result.problems);
      setFailure(result.ok ? "" : result.output.trim());
      return onChanged();
    },
  });

  if (!figure) return failure ? <p className="error-text">{failure}</p> : <div className="skeleton tall" />;
  const script = edited ?? figure.script;
  const diagram = figure.kind === "diagram";
  const goTo = (line: number) => {
    setBelow("code");
    setGoal(({ id }) => ({ line, id: id + 1 }));
  };
  // the script is saved even if it fails; only a lost connection keeps what was typed
  const run = () => perform(() => api.saveScript(name, script));

  const current = templates[figure.template];
  const redraw = (template: string) => {
    const offered: string[] = widthsOf(templates[template] ?? current);
    const width = offered.includes(figure.width) ? figure.width : "full";
    return api.setFormat(name, template, width, figure.decimal_comma);
  };
  const shaped = async (id: string) => {
    const made = shaping === "new";
    setShaping(null);
    await perform(async () => {
      // the new style holds these edits: kept here too, they would be applied twice
      if (made && !diagram) await api.setStyle(name, withoutEdits(editor.style));
      return redraw(id);
    });
  };
  return (
    <article className="figure-view">
      {shaping && current && (
        <FigureStyleDialog
          title={shaping === "new" ? t("New style from this figure") : t("Change this style")}
          id={shaping === "change" ? figure.template : undefined}
          initial={shaping === "new" ? withEdits(copyOf(current), editor.style, editor.preview) : undefined}
          onDone={(id) => void shaped(id)}
          onCancel={() => setShaping(null)}
        />
      )}
      {keeping && <KeepModelDialog api={api} figure={name} onClose={() => setKeeping(false)} />}
      <div className="toolbar">
        <h2>{name}</h2>
        <FormatMenu
          figure={figure}
          busy={busy}
          onChange={(template, width, comma) => void perform(() => api.setFormat(name, template, width, comma))}
          onEdit={setShaping}
        />
        {!diagram && (
          <button
            type="button"
            className="button small"
            aria-pressed={styling}
            disabled={!figure.rendered_at}
            onClick={() => onStyling(!styling)}
          >
            <Palette size={15} aria-hidden="true" />
            {t("Adjust")}
          </button>
        )}
        <ExportMenu api={api} figure={figure} onDocument={props.onDocument} onKeep={() => setKeeping(true)} />
      </div>

      {sketch.sketch && figure.rendered_at && figure.report ? (
        <DiagramEditor
          editor={sketch}
          name={name}
          printed={figure.report.width_mm}
          src={api.exportUrl(name, "png", figure.rendered_at)}
          vector={figure.exports.includes("figure.svg") ? api.exportUrl(name, "svg", figure.rendered_at) : null}
          busy={busy}
          onLine={goTo}
          typed={edited !== null && !sketch.ready && !sketch.drawing && !failure}
        />
      ) : (
      <div className="canvas" aria-busy={busy}>
        {editor.preview ? (
          <FigureCanvas
            name={name}
            preview={editor.preview}
            selected={selected}
            onSelect={onSelect}
            onMoveText={(id, dx, dy) => {
              const { style } = editor;
              const before = style.texts?.[id]?.offset ?? [0, 0];
              const offset: [number, number] = [before[0] + dx, before[1] + dy];
              const texts = { ...style.texts, [id]: { ...style.texts?.[id], offset } };
              editor.change({ ...style, texts });
              onSelect(id);
            }}
            onMoveLegend={(id, x, y) => {
              const { style } = editor;
              const position: [number, number] = [x, y];
              const legends = { ...style.legends, [id]: { ...style.legends?.[id], position } };
              editor.change({ ...style, legends });
              onSelect(id);
            }}
          />
        ) : figure.rendered_at ? (
          <img
            className="paper"
            src={api.exportUrl(name, "png", figure.rendered_at)}
            alt={t("Figure {name}", { name })}
          />
        ) : (
          <p className="hint">{t("This figure has not been produced yet.")}</p>
        )}
        {(editor.busy || busy || sketch.drawing) && (
          <span className="drawing" role="status">
            <Spinner size={13} />
            {editor.preview || diagram ? t("Drawing…") : t("Preparing…")}
          </span>
        )}
      </div>
      )}

      <Report figure={figure} onAsk={onAsk} />
      {figure.template_changed && !busy && (
        <p className="notice">
          {t("The style {name} has changed since this drawing.", { name: figure.template_name })}
          <button type="button" className="button small" onClick={() => void perform(() => redraw(figure.template))}>
            {t("Draw it again")}
          </button>
        </p>
      )}
      {figure.stale && !failure && !sketch.drawing && (
        <p className="error-text">{t("The current code did not produce this image: its last run failed.")}</p>
      )}
      {failure && (
        <div className="failure" role="alert">
          <strong>{diagram ? t("The diagram could not be drawn.") : t("The script failed.")}</strong>
          {figure.rendered_at && ` ${t("The last successful image stays on screen.")}`}
          {problems.length > 0 ? (
            <ul>
              {problems.map(({ line, text }, index) => (
                <li key={index}>
                  {line > 0 && (
                    <button type="button" className="link" onClick={() => goTo(line)}>
                      {t("Line {line}", { line })}
                    </button>
                  )}{" "}
                  {text}
                </li>
              ))}
            </ul>
          ) : (
            <pre>{failure}</pre>
          )}
          <button
            type="button"
            className="button small"
            onClick={() => onAsk(
                diagram
                  ? t("The diagram {name} cannot be drawn:\n{text}", { name, text: failure.slice(0, 1500) })
                  : t("The script fails with this message:\n{text}", { text: failure.slice(-1500) }),
              )
            }
          >
            {t("Send this message to the agent")}
          </button>
        </div>
      )}

      <div className="below-bar">
        <Segmented
          label={t("Under the figure")}
          value={below}
          options={[
            { value: "explanation", label: t("Explanation") },
            { value: "code", label: t("Code") },
          ]}
          onChange={setBelow}
        />
        {below === "code" && (
          <>
            <span className="space" />
            {figure.versions > 0 && edited === null && (
              <button
                type="button"
                className="button quiet small"
                disabled={busy}
                onClick={() => void perform(() => api.restore(name))}
              >
                <History size={14} aria-hidden="true" />
                {t("Previous version")}
              </button>
            )}
            {edited !== null && (
              <>
                <button type="button" className="button quiet small" disabled={busy} onClick={() => setEdited(null)}>
                  {t("Discard my changes")}
                </button>
                <button
                  type="button"
                  className="button primary small"
                  disabled={busy}
                  title={diagram ? "Ctrl+Enter" : undefined}
                  onClick={() => void run()}
                >
                  <Play size={14} aria-hidden="true" />
                  {t("Run")}
                </button>
              </>
            )}
          </>
        )}
      </div>
      {below === "code" ? (
        <Suspense fallback={<div className="skeleton tall" />}>
          {diagram ? (
            <div className="diagram-source">
              <LatexEditor
                value={script}
                onChange={(value) => setEdited(value === figure.script ? null : value)}
                problems={problems}
                goal={goal}
                figures={NOTHING}
                pictures={NOTHING}
                entries={NOTHING}
                onLocate={() => void run()}
              />
            </div>
          ) : (
            <CodeEditor value={script} onChange={(value) => setEdited(value === figure.script ? null : value)} />
          )}
        </Suspense>
      ) : (
        <Explanation figure={figure} onAsk={onAsk} />
      )}
    </article>
  );
}

interface FormatMenuProps {
  figure: Figure;
  busy: boolean;
  onChange: (template: string, width: string, decimalComma: boolean) => void;
  onEdit: (what: "change" | "new") => void;
}

/** Style the figure is drawn with: its width, its font and its colours follow. */
function FormatMenu({ figure, busy, onChange, onEdit }: FormatMenuProps) {
  const { state, configure } = useShared();
  const { templates } = state;
  const widths = widthsOf(templates[figure.template]);
  const pick = (id: string) => {
    const offered: string[] = widthsOf(templates[id]);
    onChange(id, offered.includes(figure.width) ? figure.width : (offered[0] ?? "full"), figure.decimal_comma);
  };
  return (
    <Menu
      trigger={
        <button type="button" className="button small" disabled={busy} aria-label={t("Style of the figure")}>
          <span className="label">{styleName(figure.template, figure.template_name)}</span>
          <ChevronDown size={13} aria-hidden="true" />
        </button>
      }
    >
      {grouped(templates).map(({ title, styles }) => (
        <Fragment key={title}>
          <MenuTitle>{t(title)}</MenuTitle>
          <MenuChoice
            value={figure.template}
            options={styles.map(([id, { name }]) => ({ value: id, label: styleName(id, name) }))}
            onChange={pick}
          />
        </Fragment>
      ))}
      <MenuLine />
      {templates[figure.template]?.kind === "own" && (
        <MenuItem icon={PencilLine} onSelect={() => onEdit("change")}>
          {t("Change this style")}
        </MenuItem>
      )}
      <MenuItem icon={Plus} onSelect={() => onEdit("new")}>
        {t("Make a style from this figure")}
      </MenuItem>
      <MenuItem icon={Settings2} onSelect={() => configure("styles")}>
        {t("All the styles")}
      </MenuItem>
      {widths.length > 1 && (
        <>
          <MenuLine />
          <MenuTitle>{t("Width")}</MenuTitle>
          <MenuChoice
            value={figure.width}
            options={widths.map((value) => ({
              value,
              label: value === "column" ? t("One column") : t("Full width"),
            }))}
            onChange={(width) => onChange(figure.template, width, figure.decimal_comma)}
          />
        </>
      )}
      {figure.kind === "plot" && (
        <>
          <MenuLine />
          <MenuTitle>{t("Numbers")}</MenuTitle>
          <MenuChoice
            value={figure.decimal_comma ? "comma" : "point"}
            options={[
              { value: "point", label: t("Decimal point (1.5)") },
              { value: "comma", label: t("Decimal comma (1,5)") },
            ]}
            onChange={(mark) => onChange(figure.template, figure.width, mark === "comma")}
          />
        </>
      )}
    </Menu>
  );
}

const FORMATS = [
  { ext: "pdf", hint: "LaTeX" },
  { ext: "svg", hint: "Inkscape, Illustrator" },
  { ext: "png", hint: "Word, PowerPoint" },
];

interface ExportProps {
  api: ProjectApi;
  figure: Figure;
  onDocument: (kind: DocumentKind) => void;
  /** Keep a diagram as a model. */
  onKeep: () => void;
}

function ExportMenu({ api, figure, onDocument, onKeep }: ExportProps) {
  return (
    <Menu
      trigger={
        <button type="button" className="button primary small" disabled={!figure.rendered_at}>
          <Download size={15} aria-hidden="true" />
          {t("Export")}
        </button>
      }
    >
      {FORMATS.filter(({ ext }) => figure.exports.includes(`figure.${ext}`)).map(({ ext, hint }) => (
        <DropdownMenu.Item key={ext} asChild className="menu-item">
          <a href={`${api.exportUrl(figure.name, ext, figure.rendered_at)}&download=true`}>
            <span className="menu-text">{ext.toUpperCase()}</span>
            <small>{hint}</small>
          </a>
        </DropdownMenu.Item>
      ))}
      <MenuLine />
      <MenuTitle>{t("With the other figures")}</MenuTitle>
      <MenuItem icon={BookText} onSelect={() => onDocument("report")}>
        {t("Make a report")}
      </MenuItem>
      <MenuItem icon={Presentation} onSelect={() => onDocument("slides")}>
        {t("Make slides")}
      </MenuItem>
      {figure.kind === "diagram" && (
        <>
          <MenuLine />
          <MenuTitle>{t("For the next diagrams")}</MenuTitle>
          <MenuItem icon={Shapes} onSelect={onKeep}>
            {t("Keep as a model")}
          </MenuItem>
        </>
      )}
    </Menu>
  );
}

function Report({ figure, onAsk }: { figure: Figure; onAsk: (text: string) => void }) {
  const { report, data } = figure;
  if (!report) return null;
  const { defects } = report;
  return (
    <div className="report">
      <ul className="facts">
        <li>
          <RulerDimensionLine size={14} aria-hidden="true" />
          {mm(report.width_mm)} × {mm(report.height_mm)} mm
        </li>
        <li data-tone={defects.length ? "bad" : "good"}>
          {defects.length ? <CircleAlert size={14} aria-hidden="true" /> : <CircleCheck size={14} aria-hidden="true" />}
          {defects.length
            ? count(defects.length, "{n} defect to fix", "{n} defects to fix")
            : t("No defect found")}
        </li>
        {data.length > 0 && (
          <Tip text={<span className="lines">{data.slice(0, 20).join("\n")}</span>}>
            <li tabIndex={0}>
              <FileText size={14} aria-hidden="true" />
              {count(data.length, "{n} file read", "{n} files read")}
            </li>
          </Tip>
        )}
      </ul>
      {defects.length > 0 && (
        <div className="defects">
          <ul>
            {defects.map((defect) => (
              <li key={defect}>{defect}</li>
            ))}
          </ul>
          <button
            type="button"
            className="button small"
            onClick={() => onAsk(t("Fix the defects found by the inspection on this figure."))}
          >
            <Sparkles size={14} aria-hidden="true" />
            {t("Ask for the fix")}
          </button>
        </div>
      )}
    </div>
  );
}

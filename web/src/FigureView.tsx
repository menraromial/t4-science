import {
  ChevronDown,
  CircleAlert,
  CircleCheck,
  Download,
  FileText,
  History,
  Palette,
  Play,
  RulerDimensionLine,
  Sparkles,
} from "lucide-react";
import { DropdownMenu } from "radix-ui";
import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { message, type Figure, type ProjectApi, type RunResult } from "./api";
import { Explanation } from "./Explanation";
import { FigureCanvas } from "./FigureCanvas";
import { count, formatNumber, t } from "./i18n";
import { useShared } from "./shared";
import type { StyleEditor } from "./style";
import { Menu, MenuChoice, MenuLine, MenuTitle, Segmented, Spinner, Tip } from "./ui";

const CodeEditor = lazy(() => import("./CodeEditor"));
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
}

export function FigureView(props: Props) {
  const { api, name, revision, onChanged, onAsk, editor, styling, onStyling, selected, onSelect } = props;
  const [figure, setFigure] = useState<Figure | null>(null);
  const [edited, setEdited] = useState<string | null>(null);
  const [below, setBelow] = useState<"explanation" | "code">("explanation");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  useEffect(() => {
    let current = true;
    api.figure(name).then(
      (found) => current && setFigure(found),
      (e) => current && setFailure(message(e)),
    );
    return () => {
      current = false;
    };
  }, [api, name, revision]);

  const perform = useCallback(
    async (action: () => Promise<RunResult>) => {
      setBusy(true);
      setFailure("");
      try {
        const result = await action();
        if (!result.ok) setFailure(result.output.trim());
        await onChanged();
        return true;
      } catch (e) {
        setFailure(message(e));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [onChanged],
  );

  if (!figure) return failure ? <p className="error-text">{failure}</p> : <div className="skeleton tall" />;
  const script = edited ?? figure.script;
  const run = async () => {
    // the script is saved even if it fails; only a lost connection keeps what was typed
    if (await perform(() => api.saveScript(name, script))) setEdited(null);
  };

  return (
    <article className="figure-view">
      <div className="toolbar">
        <h2>{name}</h2>
        <FormatMenu
          figure={figure}
          busy={busy}
          onChange={(template, width, comma) => void perform(() => api.setFormat(name, template, width, comma))}
        />
        <button
          type="button"
          className="button small"
          aria-pressed={styling}
          disabled={!figure.rendered_at}
          onClick={() => onStyling(!styling)}
        >
          <Palette size={15} aria-hidden="true" />
          {t("Style")}
        </button>
        <ExportMenu api={api} figure={figure} />
      </div>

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
        {(editor.busy || busy) && (
          <span className="drawing" role="status">
            <Spinner size={13} />
            {editor.preview ? t("Drawing…") : t("Preparing…")}
          </span>
        )}
      </div>

      <Report figure={figure} onAsk={onAsk} />
      {figure.stale && !failure && (
        <p className="error-text">{t("The current code did not produce this image: its last run failed.")}</p>
      )}
      {failure && (
        <div className="failure" role="alert">
          <strong>{t("The script failed.")}</strong>
          {figure.rendered_at && ` ${t("The last successful image stays on screen.")}`}
          <pre>{failure}</pre>
          <button
            type="button"
            className="button small"
            onClick={() => onAsk(t("The script fails with this message:\n{text}", { text: failure.slice(-1500) }))}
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
                <button type="button" className="button primary small" disabled={busy} onClick={() => void run()}>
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
          <CodeEditor value={script} onChange={(value) => setEdited(value === figure.script ? null : value)} />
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
}

/** Publication the figure is made for: its width and fonts follow. */
function FormatMenu({ figure, busy, onChange }: FormatMenuProps) {
  const { state } = useShared();
  const { templates } = state;
  const widthsOf = (id: string) => Object.keys(templates[id]?.widths_in ?? {});
  const widths = widthsOf(figure.template);
  const pick = (id: string) => {
    const offered = widthsOf(id);
    onChange(id, offered.includes(figure.width) ? figure.width : (offered[0] ?? "full"), figure.decimal_comma);
  };
  return (
    <Menu
      trigger={
        <button type="button" className="button small" disabled={busy} aria-label={t("Publication template")}>
          <span className="label">{templates[figure.template]?.name ?? figure.template}</span>
          <ChevronDown size={13} aria-hidden="true" />
        </button>
      }
    >
      <MenuTitle>{t("Publication template")}</MenuTitle>
      <MenuChoice
        value={figure.template}
        options={Object.entries(templates).map(([value, { name }]) => ({ value, label: name }))}
        onChange={pick}
      />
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
    </Menu>
  );
}

const FORMATS = [
  { ext: "pdf", hint: "LaTeX" },
  { ext: "svg", hint: "Inkscape, Illustrator" },
  { ext: "png", hint: "Word, PowerPoint" },
];

function ExportMenu({ api, figure }: { api: ProjectApi; figure: Figure }) {
  return (
    <Menu
      trigger={
        <button type="button" className="button primary small" disabled={!figure.rendered_at}>
          <Download size={15} aria-hidden="true" />
          {t("Export")}
        </button>
      }
    >
      {FORMATS.map(({ ext, hint }) => (
        <DropdownMenu.Item key={ext} asChild className="menu-item">
          <a href={`${api.exportUrl(figure.name, ext, figure.rendered_at)}&download=true`}>
            <span className="menu-text">{ext.toUpperCase()}</span>
            <small>{hint}</small>
          </a>
        </DropdownMenu.Item>
      ))}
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

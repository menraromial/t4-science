import { Check, ChevronRight, CircleAlert, Copy } from "lucide-react";
import { memo, useEffect, useState } from "react";
import type { ChatItem, ProjectApi } from "./api";
import { count, t, type TextKey } from "./i18n";
import { RichText } from "./RichText";
import { IconButton, Spinner } from "./ui";

const TOOLS: Record<string, TextKey> = {
  list_files: "Looks at the files",
  describe_data: "Describes",
  view_sample: "Reads a sample of",
  kit_help: "Opens the figure kit",
  read_model: "Studies the model",
  list_figures: "Lists the figures",
  read_figure: "Reads again",
  write_figure: "Produces",
  explain_figure: "Explains",
  view_figure: "Looks at",
};

const labelOf = (item: ChatItem) =>
  `${TOOLS[item.tool] ? t(TOOLS[item.tool]!) : item.tool} ${item.text}`.trim();

/** A message, or the actions done between two messages. */
type Block = { key: number; item: ChatItem; steps?: undefined } | { key: number; steps: ChatItem[] };

function blocksOf(items: ChatItem[]) {
  const blocks: Block[] = [];
  for (const item of items) {
    const last = blocks[blocks.length - 1];
    if (item.role !== "tool") blocks.push({ key: item.index, item });
    else if (last?.steps) last.steps.push(item);
    else blocks.push({ key: item.index, steps: [item] });
  }
  return blocks;
}

interface Props {
  items: ChatItem[];
  running: boolean;
  api: ProjectApi;
  onFigure: (name: string) => void;
}

export function Messages({ items, running, api, onFigure }: Props) {
  const blocks = blocksOf(items);
  const asked = items.findLast((i) => i.role === "user")?.at ?? 0;
  return (
    <div className="messages">
      {blocks.map((block, i) =>
        block.steps ? (
          <Steps
            key={block.key}
            steps={block.steps}
            current={running && i === blocks.length - 1}
            api={api}
            onFigure={onFigure}
          />
        ) : (
          <Entry key={block.key} item={block.item} writing={running && i === blocks.length - 1} />
        ),
      )}
      {running && <Working since={asked} />}
    </div>
  );
}

const Entry = memo(function Entry({ item, writing }: { item: ChatItem; writing: boolean }) {
  if (item.role === "user") return <p className="from-user">{item.text}</p>;
  if (item.role === "error") {
    return (
      <p className="failed" role="alert">
        <CircleAlert size={16} aria-hidden="true" />
        {item.text}
      </p>
    );
  }
  if (!item.text) return null;
  return (
    <div className="answer">
      <RichText text={item.text} />
      {!writing && <CopyButton text={item.text} />}
    </div>
  );
});

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return;
    const timer = window.setTimeout(() => setDone(false), 1500);
    return () => window.clearTimeout(timer);
  }, [done]);
  return (
    <IconButton
      className="copy"
      icon={done ? Check : Copy}
      size={14}
      label={done ? t("Copied") : t("Copy")}
      onClick={() => void navigator.clipboard.writeText(text).then(() => setDone(true))}
    />
  );
}

interface StepsProps {
  steps: ChatItem[];
  current: boolean;
  api: ProjectApi;
  onFigure: (name: string) => void;
}

/** Actions of the agent: the last one while it works, the whole list on request. */
function Steps({ steps, current, api, onFigure }: StepsProps) {
  const [open, setOpen] = useState(false);
  const last = steps[steps.length - 1]!;
  const made = new Map(
    steps.filter((s) => s.tool === "write_figure" && s.status === "ok").map((s) => [s.figure, s.at]),
  );
  return (
    <div className="steps">
      <button type="button" className="steps-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        {last.status === "running" && current ? <Spinner size={13} /> : <ChevronRight size={14} aria-hidden="true" />}
        <span className="label">{current ? labelOf(last) : count(steps.length, "{n} step", "{n} steps")}</span>
      </button>
      {open && (
        <ol>
          {steps.map((step) => (
            <li key={step.index} data-status={step.status}>
              {labelOf(step)}
              {step.status === "failed" && ` (${t("failed")})`}
            </li>
          ))}
        </ol>
      )}
      {[...made].map(([name, at]) => (
        <button key={name} type="button" className="made" onClick={() => onFigure(name)}>
          <span className="thumb">
            <img src={api.exportUrl(name, "png", Math.round(at))} alt="" />
          </span>
          <span>
            <strong>{name}</strong>
            <small>{t("Show the figure")}</small>
          </span>
        </button>
      ))}
    </div>
  );
}

function Working({ since }: { since: number }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => tick((n) => n + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = since ? Math.max(0, Math.round(Date.now() / 1000 - since)) : 0;
  return (
    <p className="working" role="status">
      <span>{t("Working…")}</span>
      {seconds > 2 && (
        <time>{seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`}</time>
      )}
    </p>
  );
}

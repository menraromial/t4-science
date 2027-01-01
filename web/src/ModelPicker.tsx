import { Check, ChevronDown, Gauge, RefreshCw, Search, Settings2 } from "lucide-react";
import { Popover } from "radix-ui";
import { useEffect, useState } from "react";
import type { Choice, Model, Provider } from "./api";
import { t, type TextKey } from "./i18n";
import { Logo } from "./Logo";
import { useShared, type Listed } from "./shared";
import { IconButton, Menu, MenuChoice, MenuTitle, Tip } from "./ui";

interface Props {
  choice: Choice;
  onChoice: (choice: Choice) => void;
}

const EFFORTS: Record<string, TextKey> = {
  none: "No reasoning",
  minimal: "Minimal effort",
  low: "Low effort",
  medium: "Medium effort",
  high: "High effort",
  xhigh: "Very high effort",
  max: "Maximum effort",
};

/** Efforts are named by the providers: an unknown one is shown as it is. */
export const effortName = (effort: string) =>
  effort ? (EFFORTS[effort] ? t(EFFORTS[effort]!) : effort) : t("Usual effort");

/** Name shown for a model, e.g. the one behind the default of an agent. */
export function modelName(id: string, listed?: Listed) {
  const found = listed?.catalog?.models.find((m) => m.id === id);
  if (id) return found?.name || id;
  return found?.name || t("Default model");
}

/** Efforts offered by a model. Empty when the provider does not tell. */
export const effortsOf = (id: string, listed?: Listed) =>
  listed?.catalog?.models.find((m) => m.id === id)?.efforts ?? [];

export function ModelPicker({ choice, onChoice }: Props) {
  const { settings, catalogs } = useShared();
  const [open, setOpen] = useState(false);
  const provider = settings.providers.find((p) => p.id === choice.provider);
  const { load } = catalogs;
  useEffect(() => {
    if (provider?.available) load(provider.id);
  }, [provider?.id, provider?.available, load]);
  if (!provider) return null;
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Tip text={t("{name}: who answers the next message", { name: provider.name })}>
        <Popover.Trigger asChild>
          <button type="button" className="button quiet small model-button">
            <Logo of={provider} />
            <span className="label">{modelName(choice.model, catalogs.of(provider.id))}</span>
            <ChevronDown size={13} aria-hidden="true" />
          </button>
        </Popover.Trigger>
      </Tip>
      <Popover.Portal>
        <Popover.Content className="menu models" side="top" align="start" sideOffset={6} collisionPadding={10}>
          <Chooser
            choice={choice}
            onChoice={(next) => {
              onChoice(next);
              setOpen(false);
            }}
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function Chooser({ choice, onChoice }: Props) {
  const { settings, catalogs, configure } = useShared();
  const [shown, setShown] = useState(choice.provider);
  const providers = settings.providers.filter((p) => p.enabled);
  const provider = providers.find((p) => p.id === shown);
  return (
    <>
      <div className="rail" role="tablist" aria-orientation="vertical" aria-label={t("Providers")}>
        {providers.map((p) => (
          <Tip key={p.id} text={p.available ? p.name : t("{name} (not installed)", { name: p.name })}>
            <button
              type="button"
              role="tab"
              aria-selected={p.id === shown}
              aria-label={p.name}
              data-missing={!p.available}
              onClick={() => setShown(p.id)}
            >
              <Logo of={p} size={20} />
            </button>
          </Tip>
        ))}
        <IconButton className="rail-end" icon={Settings2} label={t("Manage the providers")} onClick={() => configure("providers")} />
      </div>
      {provider && (
        <ModelList
          key={provider.id}
          provider={provider}
          listed={catalogs.of(provider.id)}
          choice={choice}
          onChoice={onChoice}
        />
      )}
    </>
  );
}

interface ModelListProps extends Props {
  provider: Provider;
  listed?: Listed;
}

function ModelList({ provider, listed, choice, onChoice }: ModelListProps) {
  const { catalogs } = useShared();
  const [search, setSearch] = useState("");
  const [older, setOlder] = useState(false);
  const { load } = catalogs;
  useEffect(() => {
    if (provider.available) load(provider.id);
  }, [provider.id, provider.available, load]);

  const current = choice.provider === provider.id ? choice.model : provider.model;
  const words = search.trim().toLowerCase();
  const known = listed?.catalog?.models ?? [];
  const all: Model[] = known.some((m) => m.id === current)
    ? known
    : [{ id: current, name: "", description: "", efforts: [], older: false }, ...known];
  const found = all.filter((m) => `${m.id} ${m.name} ${m.description}`.toLowerCase().includes(words));
  const visible = found.filter((m) => !m.older || older || words || m.id === current);
  const typed = search.trim();
  const isNew = typed !== "" && !all.some((m) => m.id === typed);

  const pick = (model: string) => {
    const wanted = choice.provider === provider.id ? choice.effort : provider.effort;
    const efforts = effortsOf(model, listed);
    onChoice({ provider: provider.id, model, effort: efforts.includes(wanted) ? wanted : "" });
  };
  return (
    <div className="model-list">
      <header>
        <strong>{provider.name}</strong>
        <small>{listed?.catalog?.version}</small>
        <IconButton
          icon={RefreshCw}
          size={14}
          className={listed?.loading ? "turning" : undefined}
          label={t("Read the list of models again")}
          disabled={listed?.loading || !provider.available}
          onClick={() => load(provider.id, true)}
        />
      </header>
      <label className="search">
        <Search size={14} aria-hidden="true" />
        <input
          autoFocus
          spellCheck={false}
          aria-label={t("Search a model")}
          placeholder={t("Search a model, or type its identifier")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => {
            if (e.key !== "Enter") return;
            e.preventDefault();
            if (visible[0]) pick(visible[0].id);
            else if (isNew) pick(typed);
          }}
        />
      </label>
      {!provider.available && (
        <p className="hint">{t("{name} is not installed on this machine.", { name: provider.name })}</p>
      )}
      {listed?.error && <p className="error-text">{listed.error}</p>}
      <div className="model-scroll">
        {listed?.loading && known.length === 0 && [1, 2, 3].map((i) => <div key={i} className="skeleton" />)}
        {visible.map((model) => (
          <button
            key={model.id}
            type="button"
            className="menu-item"
            aria-current={choice.provider === provider.id && model.id === choice.model ? "true" : undefined}
            onClick={() => pick(model.id)}
          >
            <span className="menu-text">
              {model.name || model.id || t("Default model")}
              <small>
                {model.id === "" && model.name ? t("Default model of the agent") : model.description}
              </small>
            </span>
            {choice.provider === provider.id && model.id === choice.model && <Check size={15} aria-hidden="true" />}
          </button>
        ))}
        {!older && !words && all.some((m) => m.older && m.id !== current) && (
          <button type="button" className="menu-item muted" onClick={() => setOlder(true)}>
            {t("Show the former models")}
          </button>
        )}
        {isNew && (
          <button type="button" className="menu-item" onClick={() => pick(typed)}>
            <span className="menu-text">{t("Use “{name}”", { name: typed })}</span>
          </button>
        )}
      </div>
    </div>
  );
}

export function EffortPicker({ choice, onChoice }: Props) {
  const { catalogs } = useShared();
  const efforts = effortsOf(choice.model, catalogs.of(choice.provider));
  if (efforts.length === 0) return null;
  return (
    <Menu
      align="start"
      side="top"
      trigger={
        <button type="button" className="button quiet small">
          <Gauge size={14} aria-hidden="true" />
          <span className="label">{effortName(choice.effort)}</span>
          <ChevronDown size={13} aria-hidden="true" />
        </button>
      }
    >
      <MenuTitle>{t("Time the model spends thinking")}</MenuTitle>
      <MenuChoice
        value={choice.effort}
        options={["", ...efforts].map((value) => ({ value, label: effortName(value) }))}
        onChange={(effort) => onChoice({ ...choice, effort })}
      />
    </Menu>
  );
}

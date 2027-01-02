import { ArrowDownToLine, ArrowLeft, ChevronRight, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Access, type Preset, type Provider, type ProviderDraft } from "../api";
import { count, t, type TextKey } from "../i18n";
import { Logo } from "../Logo";
import { effortName, modelName } from "../ModelPicker";
import { useShared } from "../shared";
import { Spinner, Switch } from "../ui";
import { KINDS, ProviderForm } from "./ProviderForm";
import { Install, SignIn, useAccess } from "./SignIn";

type Step = { at: "list" } | { at: "add" } | { at: "form"; provider?: Provider; preset?: Preset };

/** What the server must receive to keep a provider as it is. Null keeps a saved secret. */
const asDraft = (p: Provider): ProviderDraft => ({
  name: p.name,
  kind: p.kind,
  model: p.model,
  effort: p.effort,
  enabled: p.enabled,
  command: p.command,
  base_url: p.base_url,
  images: p.images,
  writable: p.writable,
  api_key: null,
  env: Object.fromEntries(p.env_names.map((name) => [name, null])),
});

const presetDraft = (p: Preset): ProviderDraft => ({
  name: p.name,
  kind: p.kind,
  model: p.model ?? "",
  effort: "",
  enabled: true,
  command: p.command ?? "",
  base_url: p.base_url ?? "",
  images: true,
  writable: p.writable ?? [],
  api_key: null,
  env: {},
});

export function Providers() {
  const { settings, setSettings, catalogs, report } = useShared();
  const [step, setStep] = useState<Step>({ at: "list" });
  const [changes, setChanges] = useState(0);
  const reload = () => api.settings().then(setSettings, report);
  /** The account of a provider has changed: its card asks everything again. */
  const renewed = (id: string) => {
    catalogs.forget(id);
    setChanges((n) => n + 1);
    void reload();
  };

  if (step.at === "list") {
    return (
      <>
        <h2>{t("Providers")}</h2>
        <p className="hint">
          {t("The agents and the models that can answer you. You choose one for each message, next to the message box.")}
        </p>
        <ul className="provider-cards">
          {settings.providers.map((provider) => (
            <ProviderCard
              key={`${provider.id} ${changes}`}
              provider={provider}
              onEdit={() => setStep({ at: "form", provider })}
              onEnable={(enabled) =>
                void api.changeProvider(provider.id, { ...asDraft(provider), enabled }).then(reload, report)
              }
            />
          ))}
        </ul>
        <button type="button" className="button" onClick={() => setStep({ at: "add" })}>
          <Plus size={16} aria-hidden="true" />
          {t("Add a provider")}
        </button>
        <p className="hint">
          {t("When this page opens, the application asks the publishers of your agents for the number of their latest version. It only updates an agent when you ask for it.")}
        </p>
      </>
    );
  }
  return (
    <>
      <button
        type="button"
        className="button quiet small back"
        onClick={() => setStep(step.at === "form" && !step.provider ? { at: "add" } : { at: "list" })}
      >
        <ArrowLeft size={15} aria-hidden="true" />
        {t("Back")}
      </button>
      {step.at === "add" ? (
        <PresetList presets={settings.presets} onPick={(preset) => setStep({ at: "form", preset })} />
      ) : (
        <ProviderPage
          provider={step.provider}
          preset={step.preset}
          onDone={(id) => {
            renewed(id ?? step.provider?.id ?? "");
            setStep({ at: "list" });
          }}
        />
      )}
    </>
  );
}

interface PageProps {
  provider?: Provider;
  preset?: Preset;
  /** `id`: provider that has just been signed in. */
  onDone: (id?: string) => void;
}

/** Sign-in in the browser when the provider has one, and the fields to fill in by hand. */
function ProviderPage({ provider, preset, onDone }: PageProps) {
  const { report, settings } = useShared();
  const shown = provider ?? preset;
  const custom = preset && !preset.command && !preset.base_url && preset.kind !== "claude" && preset.kind !== "codex";
  const [access, lookAgain] = useAccess(provider ? { provider: provider.id } : { preset: preset?.name ?? "" }, !custom);
  const [byHand, setByHand] = useState(Boolean(provider) || custom);
  const known = preset ?? settings.presets.find((p) => p.kind === provider?.kind && p.name === provider.name);
  const missing = access !== "asking" && !access.installed && known?.install;
  // without any sign-in there is nothing to choose between
  const fields = byHand || (access !== "asking" && access.ways.length === 0 && !missing);
  return (
    <>
      {shown && (
        <h2 className="with-logo">
          <Logo of={shown} size={24} />
          {shown.name}
        </h2>
      )}
      {missing && <Install name={known.name} line={missing} onInstalled={lookAgain} />}
      <SignIn
        access={access}
        target={provider ? { provider: provider.id } : { preset: preset?.name ?? "" }}
        onDone={onDone}
        onAdd={
          preset &&
          (() => void api.addProvider(presetDraft(preset)).then((added) => onDone(added.id), report))
        }
      />
      {fields ? (
        <ProviderForm provider={provider} preset={preset} onDone={() => onDone()} />
      ) : (
        <button type="button" className="button quiet by-hand" onClick={() => setByHand(true)}>
          {t("Set it up by hand")}
          <ChevronRight size={15} aria-hidden="true" />
        </button>
      )}
    </>
  );
}

interface CardProps {
  provider: Provider;
  onEdit: () => void;
  onEnable: (on: boolean) => void;
}

function ProviderCard({ provider, onEdit, onEnable }: CardProps) {
  const { catalogs, agents, report } = useShared();
  const { id, name, available, enabled } = provider;
  const listed = catalogs.of(id);
  const { load } = catalogs;
  useEffect(() => {
    if (available && enabled) load(id);
  }, [id, available, enabled, load]);

  // these commands answer at once, without a request to the provider
  const asked = provider.kind === "claude" || provider.kind === "codex";
  const [access, setAccess] = useState<Access | null>(null);
  useEffect(() => {
    if (available && enabled && asked) api.access({ provider: id }).then(setAccess, () => {});
  }, [id, available, enabled, asked]);

  const { ask, update } = agents;
  const command = provider.kind !== "openai";
  useEffect(() => {
    if (available && enabled && command) ask(id);
  }, [id, available, enabled, command, ask]);
  const versions = agents.of(id);
  const updating = agents.updating(id);

  const models = listed?.catalog?.models.filter((m) => m.id).length ?? 0;
  const state = !available ? "missing" : !enabled ? "off" : access?.signed_in === false ? "signed-out" : listed?.error ? "error" : listed?.catalog ? "ready" : "asking";
  const told = {
    missing: t("Not installed"),
    off: t("Turned off"),
    "signed-out": t("Not signed in"),
    error: listed?.error,
    asking: t("Asking for its models…"),
    ready: [
      listed?.catalog?.version && t("Version {version}", { version: listed.catalog.version }),
      listed?.catalog?.account && t("{plan} plan", { plan: capital(listed.catalog.account) }),
      models > 0 && count(models, "{n} model", "{n} models"),
    ]
      .filter(Boolean)
      .join(" · ") || t("Ready"),
  }[state];
  return (
    <li className="provider-card" data-state={state}>
      <button type="button" className="provider-open" aria-label={t("Settings of {name}", { name })} onClick={onEdit}>
        <span className="logo-box">
          <Logo of={provider} size={22} />
        </span>
        <span className="provider-text">
          <strong>{name}</strong>
          <small className="state">
            <i aria-hidden="true" />
            {told}
          </small>
          {state === "ready" && (
            <small>
              {[modelName(provider.model, listed), provider.effort && effortName(provider.effort)]
                .filter(Boolean)
                .join(" · ")}
            </small>
          )}
          {enabled && versions?.newer && (
            <small className="newer">{t("Version {version} is available.", { version: versions.latest })}</small>
          )}
        </span>
        <ChevronRight size={16} aria-hidden="true" />
      </button>
      {(state === "signed-out" || (state === "error" && provider.kind === "acp")) && (
        <button
          type="button"
          className="button primary small"
          aria-label={t("Sign in to {name}", { name })}
          onClick={onEdit}
        >
          {t("Sign in")}
        </button>
      )}
      {enabled && versions?.newer && (
        <button
          type="button"
          className="button small"
          aria-label={t("Update {name} to version {version}", { name, version: versions.latest })}
          disabled={updating}
          onClick={() => void update(id).then(() => load(id, true), report)}
        >
          {updating ? <Spinner size={14} /> : <ArrowDownToLine size={14} aria-hidden="true" />}
          {updating ? t("Updating…") : t("Update")}
        </button>
      )}
      <Switch label={t("Offer {name} in the conversations", { name })} on={enabled} onChange={onEnable} />
    </li>
  );
}

const capital = (word: string) => word.charAt(0).toUpperCase() + word.slice(1);

function PresetList({ presets, onPick }: { presets: Preset[]; onPick: (preset: Preset) => void }) {
  const groups: [TextKey, Preset[]][] = [
    ["Agents that run on this machine", presets.filter((p) => p.kind !== "openai")],
    ["Online APIs", presets.filter((p) => p.kind === "openai" && p.needs_key)],
    ["Models on this machine", presets.filter((p) => p.kind === "openai" && !p.needs_key)],
    [
      "Something else",
      [
        { name: t("Custom agent"), kind: "acp", command: "", writable: [] },
        { name: t("Custom API"), kind: "openai", base_url: "" },
      ],
    ],
  ];
  return (
    <>
      <h2>{t("Add a provider")}</h2>
      {groups.map(([title, offered]) => (
        <section key={title} className="preset-group">
          <h3>{t(title)}</h3>
          <div className="preset-list">
            {offered.map((preset) => (
              <button key={preset.name} type="button" onClick={() => onPick(preset)}>
                <Logo of={preset} size={20} />
                <span>
                  {preset.name}
                  <small>{preset.kind === "openai" ? "API" : preset.kind === "acp" ? "ACP" : t(KINDS[preset.kind])}</small>
                </span>
              </button>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}

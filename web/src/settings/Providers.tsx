import { ArrowLeft, ChevronRight, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Preset, type Provider, type ProviderDraft } from "../api";
import { count, t, type TextKey } from "../i18n";
import { Logo } from "../Logo";
import { effortName, modelName } from "../ModelPicker";
import { useShared } from "../shared";
import { Switch } from "../ui";
import { KINDS, ProviderForm } from "./ProviderForm";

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

export function Providers() {
  const { settings, setSettings, catalogs, report } = useShared();
  const [step, setStep] = useState<Step>({ at: "list" });
  const reload = () => api.settings().then(setSettings, report);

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
              key={provider.id}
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
        <ProviderForm
          provider={step.provider}
          preset={step.preset}
          onDone={() => {
            if (step.provider) catalogs.forget(step.provider.id);
            void reload();
            setStep({ at: "list" });
          }}
        />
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
  const { catalogs } = useShared();
  const { id, name, available, enabled } = provider;
  const listed = catalogs.of(id);
  const { load } = catalogs;
  useEffect(() => {
    if (available && enabled) load(id);
  }, [id, available, enabled, load]);

  const models = listed?.catalog?.models.filter((m) => m.id).length ?? 0;
  const state = !available ? "missing" : !enabled ? "off" : listed?.error ? "error" : listed?.catalog ? "ready" : "asking";
  const told = {
    missing: t("Not installed"),
    off: t("Turned off"),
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
        </span>
        <ChevronRight size={16} aria-hidden="true" />
      </button>
      <Switch label={t("Offer {name} in the conversations", { name })} on={enabled} onChange={onEnable} />
    </li>
  );
}

const capital = (word: string) => word.charAt(0).toUpperCase() + word.slice(1);

function PresetList({ presets, onPick }: { presets: Preset[]; onPick: (preset: Preset) => void }) {
  const groups: [TextKey, Preset[]][] = [
    ["Agents installed on this machine", presets.filter((p) => p.kind !== "openai")],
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

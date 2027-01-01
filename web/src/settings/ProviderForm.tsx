import { useId, useState } from "react";
import {
  api,
  message,
  type Catalog,
  type Preset,
  type Provider,
  type ProviderDraft,
  type ProviderKind,
} from "../api";
import { count, t, type TextKey } from "../i18n";
import { effortName } from "../ModelPicker";
import { useShared } from "../shared";

export const KINDS: Record<ProviderKind, TextKey> = {
  claude: "Claude Code command",
  codex: "Codex command",
  acp: "Agent Client Protocol (ACP)",
  openai: "OpenAI compatible API",
};
const EXPLAINED: Record<ProviderKind, TextKey> = {
  claude: "Uses the command installed on this machine, with its own sign-in.",
  codex: "Uses the command installed on this machine, with its own sign-in.",
  acp: "Any command that speaks the Agent Client Protocol on its standard input and output.",
  openai: "Any server that offers /chat/completions, online or on this machine.",
};

/** `saved`: the server knows the value, which is kept as long as nothing is typed. */
interface Variable {
  name: string;
  value: string;
  saved: boolean;
}

interface Props {
  provider?: Provider;
  preset?: Preset;
  onDone: () => void;
}

export function ProviderForm({ provider, preset, onDone }: Props) {
  const { catalogs, settings } = useShared();
  const start = provider ?? preset;
  const [name, setName] = useState(start?.name ?? "");
  const [kind, setKind] = useState<ProviderKind>(start?.kind ?? "openai");
  const [model, setModel] = useState(start?.model ?? "");
  const [effort, setEffort] = useState(provider?.effort ?? "");
  const [command, setCommand] = useState(start?.command ?? "");
  const [address, setAddress] = useState(start?.base_url ?? "");
  const [images, setImages] = useState(provider?.images ?? true);
  const [writable, setWritable] = useState((start?.writable ?? []).join("\n"));
  const [key, setKey] = useState<string | null>(provider?.has_key ? null : "");
  const [variables, setVariables] = useState<Variable[]>(
    (start?.env_names ?? []).map((n) => ({ name: n, value: "", saved: Boolean(provider) })),
  );
  const [tested, setTested] = useState<Catalog | null>(null);
  const [state, setState] = useState<"" | "testing" | "works" | "saving">("");
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const listId = useId();
  const isApi = kind === "openai";
  const keyPage = settings.presets.find((p) => p.base_url && p.base_url === address.trim())?.key_page;
  const { models } = tested ?? (provider && catalogs.of(provider.id)?.catalog) ?? { models: [] };
  const efforts = models.find((m) => m.id === model.trim())?.efforts ?? [];

  const draft = (): ProviderDraft => ({
    name: name.trim(),
    kind,
    model: model.trim(),
    effort: models.length === 0 || efforts.includes(effort) ? effort : "",
    enabled: provider?.enabled ?? true,
    command: isApi ? "" : command.trim(),
    base_url: isApi ? address.trim() : "",
    images,
    writable: kind === "acp" ? writable.split("\n").map((l) => l.trim()).filter(Boolean) : [],
    api_key: isApi ? key : "",
    env: isApi
      ? {}
      : Object.fromEntries(
          variables
            .filter((v) => v.name.trim())
            .map((v) => [v.name.trim(), v.saved && !v.value ? null : v.value]),
        ),
  });

  const test = async () => {
    setState("testing");
    setError("");
    try {
      setTested(await api.checkProvider(provider?.id ?? "", draft()));
      setState("works");
    } catch (e) {
      setState("");
      setError(message(e));
    }
  };
  const perform = async (action: () => Promise<unknown>) => {
    setState("saving");
    setError("");
    try {
      await action();
      onDone();
    } catch (e) {
      setState("");
      setError(message(e));
    }
  };
  const setVariable = (index: number, change: Partial<Variable>) =>
    setVariables(variables.map((v, i) => (i === index ? { ...v, ...change } : v)));
  const waiting = state === "testing" || state === "saving";

  return (
    <form
      className="form"
      onChange={() => state === "works" && setState("")}
      onSubmit={(e) => {
        e.preventDefault();
        void perform(() =>
          provider ? api.changeProvider(provider.id, draft()) : api.addProvider(draft()),
        );
      }}
    >
      <label>
        <span>{t("Name")}</span>
        <input required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label>
        <span>{t("Type")}</span>
        <select value={kind} onChange={(e) => setKind(e.target.value as ProviderKind)}>
          {(Object.keys(KINDS) as ProviderKind[]).map((id) => (
            <option key={id} value={id}>
              {t(KINDS[id])}
            </option>
          ))}
        </select>
      </label>
      <p className="hint">{t(EXPLAINED[kind])}</p>

      {isApi ? (
        <>
          <label>
            <span>{t("Address")}</span>
            <input
              required
              type="url"
              spellCheck={false}
              placeholder="https://example.org/v1"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
            />
          </label>
          <label>
            <span>{t("API key")}</span>
            <input
              type="password"
              autoComplete="off"
              placeholder={
                key === null
                  ? t("Saved. Type another one to replace it.")
                  : t("Optional for a local server")
              }
              value={key ?? ""}
              onChange={(e) => setKey(e.target.value || (provider?.has_key ? null : ""))}
            />
          </label>
          {keyPage && (
            <a className="link" href={keyPage} target="_blank" rel="noreferrer">
              {t("Create a key on the site of the provider")}
            </a>
          )}
          {provider?.has_key && key === null && (
            <button type="button" className="link" onClick={() => setKey("")}>
              {t("Remove the key")}
            </button>
          )}
        </>
      ) : (
        <label>
          <span>{kind === "acp" ? t("Command") : t("Path of the program")}</span>
          <input
            required={kind === "acp"}
            spellCheck={false}
            placeholder={kind === "acp" ? "my-agent --acp" : t("Found automatically")}
            value={command}
            onChange={(e) => setCommand(e.target.value)}
          />
        </label>
      )}

      <label>
        <span>{t("Model")}</span>
        <input
          required={isApi}
          spellCheck={false}
          list={listId}
          placeholder={isApi ? "" : t("Default model of the agent")}
          value={model}
          onChange={(e) => setModel(e.target.value)}
        />
        <datalist id={listId}>
          {models.filter((m) => m.id).map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </datalist>
      </label>
      {efforts.length > 0 && (
        <label>
          <span>{t("Effort")}</span>
          <select value={effort} onChange={(e) => setEffort(e.target.value)}>
            {["", ...efforts].map((value) => (
              <option key={value} value={value}>
                {effortName(value)}
              </option>
            ))}
          </select>
        </label>
      )}
      {isApi && (
        <label className="check">
          <input type="checkbox" checked={images} onChange={(e) => setImages(e.target.checked)} />
          {t("This model accepts images")}
        </label>
      )}

      {kind === "acp" && (
        <>
          <label>
            <span>{t("Folders where the agent can write, one per line")}</span>
            <textarea
              rows={3}
              spellCheck={false}
              placeholder="~/.my-agent"
              value={writable}
              onChange={(e) => setWritable(e.target.value)}
            />
          </label>
          <p className="hint">
            {t(
              "This agent runs in a sandbox that hides your project and your personal folders. It only keeps its own settings, listed here.",
            )}
          </p>
        </>
      )}

      {!isApi && (
        <fieldset>
          <legend>{t("Environment variables")}</legend>
          {variables.map((variable, i) => (
            <div key={i} className="variable">
              <input
                aria-label={t("Name")}
                placeholder="MY_API_KEY"
                spellCheck={false}
                pattern="[A-Za-z_][A-Za-z0-9_]*"
                value={variable.name}
                onChange={(e) => setVariable(i, { name: e.target.value, saved: false })}
              />
              <input
                type="password"
                autoComplete="off"
                aria-label={t("Value")}
                placeholder={variable.saved ? t("Saved value") : t("Value")}
                value={variable.value}
                onChange={(e) => setVariable(i, { value: e.target.value })}
              />
              <button
                type="button"
                className="button small"
                onClick={() => setVariables(variables.filter((_, other) => other !== i))}
              >
                {t("Remove")}
              </button>
            </div>
          ))}
          <div>
            <button
              type="button"
              className="button small"
              onClick={() => setVariables([...variables, { name: "", value: "", saved: false }])}
            >
              {t("Add a variable")}
            </button>
          </div>
        </fieldset>
      )}
      <p className="hint">
        {t("Keys are saved in a file that only your account can read, and are never shown again.")}
      </p>

      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {state === "works" && (
        <p className="ok-text" role="status">
          {t("The connection works.")}{" "}
          {models.length > 0 &&
            count(
              models.length,
              "{n} model offered, to choose in the Model field.",
              "{n} models offered, to choose in the Model field.",
            )}
        </p>
      )}
      <div className="form-actions">
        <button className="button primary" disabled={waiting}>
          {t("Save")}
        </button>
        <button
          type="button"
          className="button"
          disabled={waiting}
          title={t("The test sends a very short question to the provider.")}
          onClick={test}
        >
          {state === "testing" ? t("Testing…") : t("Test the connection")}
        </button>
        {provider && !deleting && (
          <button type="button" className="button quiet danger" onClick={() => setDeleting(true)}>
            {t("Delete")}
          </button>
        )}
      </div>
      {provider && deleting && (
        <div className="notice">
          <p>{t("Delete this provider, its keys and the account signed in here? The sign-in of your terminal stays.")}</p>
          <button
            type="button"
            className="button danger-fill small"
            disabled={waiting}
            onClick={() => perform(() => api.removeProvider(provider.id))}
          >
            {t("Delete")}
          </button>
          <button type="button" className="button quiet small" onClick={() => setDeleting(false)}>
            {t("Cancel")}
          </button>
        </div>
      )}
    </form>
  );
}

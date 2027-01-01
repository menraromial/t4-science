import { Download, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, message, type Voice, type VoiceState } from "../api";
import { fileSize, formatNumber, languageName, t, type TextKey } from "../i18n";
import { useShared } from "../shared";
import { IconButton, Segmented } from "../ui";
import { Setting, type Save } from "./SettingsDialog";

const MODELS: Record<string, { name: TextKey; hint: TextKey }> = {
  base: { name: "Fast", hint: "Enough for short sentences in a quiet room." },
  small: { name: "Balanced", hint: "Understands technical words better. Advised for most machines." },
  large: { name: "Precise", hint: "The most exact one. It needs a recent processor to answer quickly." },
};
const REMOTE_MODEL = "gpt-4o-mini-transcribe";

export function VoiceSettings({ save }: { save: Save }) {
  const { settings } = useShared();
  const { voice } = settings;
  const [state, setState] = useState<VoiceState | null>(null);
  const [error, setError] = useState("");
  const services = settings.providers.filter((p) => p.kind === "openai");
  const set = (changes: Partial<Voice>) => save({ voice: { ...voice, ...changes } });

  const read = useCallback(
    () => api.voice().then((found) => (setState(found), found), (e) => void setError(message(e))),
    [],
  );
  useEffect(() => void read(), [read]);
  const loading = Boolean(state?.download && !state.download.error);
  useEffect(() => {
    if (!loading) return;
    const timer = window.setInterval(() => void read(), 500);
    return () => window.clearInterval(timer);
  }, [loading, read]);

  const act = (action: Promise<void>) =>
    action.then(() => setError(""), (e) => setError(message(e))).then(() => void read());
  const local = voice.provider === "";
  return (
    <>
      <h2>{t("Voice")}</h2>
      <p className="hint">
        {t("The microphone button of the message box writes what you say. You can correct the text before sending it.")}
      </p>
      <Setting
        name={t("Who writes what you say")}
        hint={
          local
            ? `${t("Your voice does not leave this machine.")}${
                services.length === 0 ? ` ${t("To use a provider instead, add an API in the providers.")}` : ""
              }`
            : t("Your voice is sent to this provider, which may charge for it.")
        }
      >
        <Segmented
          label={t("Who writes what you say")}
          value={local ? "local" : "remote"}
          disabled={services.length === 0 && local}
          options={[
            { value: "local", label: t("This machine") },
            { value: "remote", label: t("A provider") },
          ]}
          onChange={(way) =>
            void set(way === "local" ? { provider: "", model: "small" } : { provider: services[0]!.id, model: REMOTE_MODEL })
          }
        />
      </Setting>
      {local && (
        <ul className="voice-models">
          {state?.models.map(({ id, size, installed }) => {
            const text = MODELS[id];
            const going = state.download?.model === id ? state.download : null;
            const done = going?.size ? (going.received ?? 0) / going.size : 0;
            return (
              <li key={id}>
                <label>
                  <input
                    type="radio"
                    name="voice-model"
                    checked={voice.model === id}
                    onChange={() => void set({ model: id })}
                  />
                  <span>
                    <strong>{text ? t(text.name) : id}</strong>
                    <small>{text && t(text.hint)}</small>
                    {going?.error && <small className="error-text">{going.error}</small>}
                  </span>
                </label>
                {going && !going.error ? (
                  <div className="download">
                    <progress value={done} aria-label={t("Download")} />
                    <small>{formatNumber(Math.round(done * 100))} %</small>
                    <button type="button" className="button quiet small" onClick={() => void act(api.cancelVoice())}>
                      {t("Cancel")}
                    </button>
                  </div>
                ) : installed ? (
                  <IconButton
                    icon={Trash2}
                    label={t("Delete this model ({size})", { size: fileSize(size) })}
                    onClick={() => void act(api.deleteVoice(id))}
                  />
                ) : (
                  <button
                    type="button"
                    className="button small"
                    disabled={loading}
                    onClick={() => void set({ model: id }).then(() => act(api.downloadVoice(id)))}
                  >
                    <Download size={14} aria-hidden="true" />
                    {fileSize(size)}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {!local && (
        <>
          <Setting name={t("Provider")}>
            <select
              aria-label={t("Provider")}
              value={voice.provider}
              onChange={(e) => void set({ provider: e.target.value })}
            >
              {services.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Setting>
          <Setting name={t("Model")} hint={t("A model that turns speech into text, offered by this provider.")}>
            <input
              key={voice.provider}
              aria-label={t("Model")}
              spellCheck={false}
              defaultValue={voice.model}
              onBlur={(e) => e.target.value.trim() && void set({ model: e.target.value.trim() })}
            />
          </Setting>
        </>
      )}
      <Setting name={t("Language you speak")} hint={t("Choosing it avoids mistakes on short sentences.")}>
        <select
          aria-label={t("Language you speak")}
          value={voice.language}
          onChange={(e) => void set({ language: e.target.value })}
        >
          <option value="auto">{t("Detected")}</option>
          {settings.answer_languages.map((code) => (
            <option key={code} value={code}>
              {languageName(code)}
            </option>
          ))}
        </select>
      </Setting>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

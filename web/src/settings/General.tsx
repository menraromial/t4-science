import { useState } from "react";
import { LANGUAGES, languageName, t } from "../i18n";
import { useShared } from "../shared";
import { Segmented } from "../ui";
import { Setting, type Save } from "./SettingsDialog";

export function General({ save }: { save: Save }) {
  const { settings } = useShared();
  const [instructions, setInstructions] = useState(settings.instructions);
  return (
    <>
      <h2>{t("General")}</h2>
      <Setting name={t("Language of the interface")}>
        <Segmented
          label={t("Language of the interface")}
          value={settings.language}
          options={LANGUAGES.map(({ id, name }) => ({ value: id, label: name }))}
          onChange={(language) => void save({ language })}
        />
      </Setting>
      <Setting
        name={t("Language of the answers")}
        hint={t("If you ask for a language in your message, the agent always follows it.")}
      >
        <select
          aria-label={t("Language of the answers")}
          value={settings.answer_language}
          onChange={(e) => void save({ answer_language: e.target.value })}
        >
          <option value="auto">{t("The one of my message")}</option>
          {settings.answer_languages.map((code) => (
            <option key={code} value={code}>
              {languageName(code)}
            </option>
          ))}
        </select>
      </Setting>
      <Setting
        name={t("Key that sends a message")}
        hint={
          settings.send_key === "enter"
            ? t("Shift+Enter starts a new line.")
            : t("Enter starts a new line.")
        }
      >
        <Segmented
          label={t("Key that sends a message")}
          value={settings.send_key}
          options={[
            { value: "enter", label: t("Enter") },
            { value: "ctrl-enter", label: t("Ctrl+Enter") },
          ]}
          onChange={(send_key) => void save({ send_key })}
        />
      </Setting>
      <Setting
        below
        name={t("Folder of the new projects")}
        hint={t("A project created without a folder gets one of its own there. The existing projects do not move.")}
      >
        <input
          key={settings.projects_folder}
          aria-label={t("Folder of the new projects")}
          spellCheck={false}
          placeholder={settings.projects_place}
          defaultValue={settings.projects_folder}
          onBlur={(e) => {
            const projects_folder = e.target.value.trim();
            if (projects_folder !== settings.projects_folder) void save({ projects_folder });
          }}
        />
      </Setting>
      <Setting
        below
        name={t("Personal instructions")}
        hint={t("Sent with each message, in every project: your field, your habits, the style of your answers.")}
      >
        <textarea
          rows={5}
          maxLength={4000}
          aria-label={t("Personal instructions")}
          placeholder={t("e.g. I study the energy used by clusters. Give the uncertainty of each number.")}
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          onBlur={() => instructions !== settings.instructions && void save({ instructions })}
        />
      </Setting>
    </>
  );
}

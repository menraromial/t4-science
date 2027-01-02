import { useCallback, useState, type ReactNode } from "react";
import { api, message, type Preferences } from "../api";
import { t } from "../i18n";
import { useShared, type Section } from "../shared";
import { Modal } from "../ui";
import { About } from "./About";
import { Appearance } from "./Appearance";
import { DocumentStyles } from "./DocumentStyles";
import { FigureStyles } from "./FigureStyles";
import { General } from "./General";
import { LatexSettings } from "./LatexSettings";
import { Providers } from "./Providers";
import { SECTIONS } from "./sections";
import { VoiceSettings } from "./VoiceSettings";

/** Save preferences at once. The error is shown at the top of the dialog. */
export type Save = (changes: Partial<Preferences>) => Promise<void>;

interface Props {
  section: Section;
  onSection: (section: Section) => void;
  onClose: () => void;
}

export function SettingsDialog({ section, onSection, onClose }: Props) {
  const { setSettings } = useShared();
  const [error, setError] = useState("");
  const save = useCallback<Save>(
    (changes) =>
      api.setPreferences(changes).then(
        (saved) => {
          setSettings(saved);
          setError("");
        },
        (e) => setError(message(e)),
      ),
    [setSettings],
  );
  return (
    <Modal title={t("Settings")} className="settings" onClose={onClose}>
      <div className="settings-nav" role="tablist" aria-orientation="vertical" aria-label={t("Settings")}>
        {SECTIONS.map(({ id, icon: Icon, name }) => (
          <button
            key={id}
            type="button"
            role="tab"
            className="row"
            aria-selected={id === section}
            onClick={() => onSection(id)}
          >
            <Icon size={16} aria-hidden="true" />
            {t(name)}
          </button>
        ))}
      </div>
      <div className="settings-body" role="tabpanel" key={section}>
        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        {section === "general" && <General save={save} />}
        {section === "appearance" && <Appearance save={save} />}
        {section === "styles" && <FigureStyles />}
        {section === "documents" && <DocumentStyles />}
        {section === "latex" && <LatexSettings save={save} />}
        {section === "providers" && <Providers />}
        {section === "voice" && <VoiceSettings save={save} />}
        {section === "about" && <About />}
      </div>
    </Modal>
  );
}

interface SettingProps {
  name: string;
  hint?: string;
  /** Under the text when the control is large. */
  below?: boolean;
  children: ReactNode;
}

/** One line of the settings: what it is on the left, its control on the right. */
export function Setting({ name, hint, below, children }: SettingProps) {
  return (
    <div className="setting" data-below={below} role="group" aria-label={name}>
      <div>
        <h3>{name}</h3>
        {hint && <p className="hint">{hint}</p>}
      </div>
      {children}
    </div>
  );
}

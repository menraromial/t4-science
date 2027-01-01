import { Monitor, Moon, Sun, type LucideIcon } from "lucide-react";
import type { Theme } from "../api";
import { t, type TextKey } from "../i18n";
import { useShared } from "../shared";
import { Setting, type Save } from "./SettingsDialog";

const THEMES: { id: Theme; icon: LucideIcon; name: TextKey }[] = [
  { id: "system", icon: Monitor, name: "System" },
  { id: "light", icon: Sun, name: "Light" },
  { id: "dark", icon: Moon, name: "Dark" },
];

export function Appearance({ save }: { save: Save }) {
  const { settings } = useShared();
  return (
    <>
      <h2>{t("Appearance")}</h2>
      <Setting below name={t("Theme")} hint={t("“System” follows the theme of your computer. The figures keep their white paper.")}>
        <div className="themes">
          {THEMES.map(({ id, icon: Icon, name }) => (
            <button
              key={id}
              type="button"
              aria-pressed={settings.theme === id}
              onClick={() => void save({ theme: id })}
            >
              <span className="theme-sample" data-sample={id} aria-hidden="true">
                <Sample />
                {id === "system" && <Sample />}
              </span>
              <span>
                <Icon size={15} aria-hidden="true" />
                {t(name)}
              </span>
            </button>
          ))}
        </div>
      </Setting>
    </>
  );
}

/** Small drawing of the window. */
const Sample = () => (
  <svg viewBox="0 0 120 72">
    <rect className="s-back" width="120" height="72" />
    <rect className="s-side" width="30" height="72" />
    <path className="s-text" d="M6 12H22M6 20H18M6 28H20M40 14H74M40 22H66" />
    <rect className="s-accent" x="40" y="54" width="72" height="10" rx="3" />
  </svg>
);

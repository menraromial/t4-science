import { t } from "../i18n";
import { useShared } from "../shared";
import { UpdateLine } from "../Update";

const SHORTCUTS = [
  ["Ctrl+K", "Go to a project, a figure or a setting"],
  ["Ctrl+B", "Show or hide the sidebar"],
  ["Ctrl+Z", "Undo a change of style"],
  ["Ctrl+Shift+Z", "Redo a change of style"],
] as const;

export function About() {
  const { settings, updates } = useShared();
  return (
    <>
      <h2>{t("About")}</h2>
      <div className="about">
        <img src="/icon.svg" alt="" width={44} height={44} />
        <div>
          <strong>T4 Science</strong>
          <p className="hint">{t("Version {version}", { version: settings.version })}</p>
        </div>
      </div>
      {updates && <UpdateLine updates={updates} />}
      <p className="hint">
        {t("Everything runs on this machine. Only what the agent needs leaves it, towards the provider you chose.")}
      </p>
      <h3>{t("Keyboard shortcuts")}</h3>
      <dl className="shortcuts">
        {SHORTCUTS.map(([keys, name]) => (
          <div key={keys}>
            <dt>{t(name)}</dt>
            <dd>
              <kbd>{keys === "Ctrl+Shift+Z" ? t("Ctrl+Shift+Z") : keys}</kbd>
            </dd>
          </div>
        ))}
      </dl>
      <p className="hint">
        {t("The logos belong to their owners. They come from Lobe Icons, under the MIT licence.")}
      </p>
    </>
  );
}

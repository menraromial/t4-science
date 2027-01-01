import { ArrowDownToLine, RotateCw } from "lucide-react";
import { useState } from "react";
import type { Updates } from "./desktop";
import { fileSize, formatNumber, t } from "./i18n";
import { useShared } from "./shared";
import { Modal, Spinner } from "./ui";

const RELEASES = "https://github.com/menraromial/t4-science/releases/tag/v";

const asPercent = (percent: number) => formatNumber(percent / 100, { style: "percent" });

/** Button at the bottom of the sidebar, shown only when there is a version to install. */
export function UpdateButton({ working }: { working: boolean }) {
  const { updates } = useShared();
  const [open, setOpen] = useState(false);
  if (!updates || !["available", "downloading", "ready", "installing"].includes(updates.status)) return null;
  const { status, percent, skipped } = updates;
  if (skipped && !open) return null;
  return (
    <>
      <button type="button" className="row update" onClick={() => setOpen(true)}>
        {status === "downloading" || status === "installing" ? (
          <Spinner size={16} />
        ) : status === "ready" ? (
          <RotateCw size={16} aria-hidden="true" />
        ) : (
          <ArrowDownToLine size={16} aria-hidden="true" />
        )}
        <span className="label">
          {status === "downloading"
            ? t("Downloading the update")
            : status === "ready"
              ? t("Restart to update")
              : status === "installing"
                ? t("Installing the update")
                : t("Update available")}
        </span>
        <small>{status === "downloading" ? asPercent(percent) : updates.version}</small>
      </button>
      {open && <UpdateDialog updates={updates} working={working} onClose={() => setOpen(false)} />}
    </>
  );
}

function Failure({ failed }: { failed: Updates["failed"] }) {
  if (failed !== "download" && failed !== "install") return null;
  return (
    <p className="error-text" role="alert">
      {failed === "download"
        ? t("The download failed. Check the connection, then try again.")
        : t("The update could not be installed. The current version still works.")}
    </p>
  );
}

interface DialogProps {
  updates: Updates;
  working: boolean;
  onClose: () => void;
}

function UpdateDialog({ updates, working, onClose }: DialogProps) {
  const { settings } = useShared();
  const { status, version, size, percent, failed } = updates;
  return (
    <Modal title={t("T4 Science {version}", { version })} className="update-dialog" onClose={onClose}>
      <div className="dialog-body">
        {status === "ready" ? (
          <p>{t("The update is downloaded. The application installs it and opens again by itself.")}</p>
        ) : status === "installing" ? (
          <p className="signed-in" role="status">
            <Spinner size={17} />
            {t("Installing. The application opens again by itself, in about a minute.")}
          </p>
        ) : (
          <p>
            {t("You have version {version}.", { version: settings.version })}{" "}
            {size > 0 && t("The download is at most {size}.", { size: fileSize(size) })}
          </p>
        )}
        <p>
          <a href={RELEASES + version} target="_blank" rel="noreferrer">
            {t("See what changes")}
          </a>
        </p>
        {status === "downloading" && (
          <p className="update-progress">
            <progress max={100} value={percent} aria-label={t("Downloading the update")} />
            <small>{asPercent(percent)}</small>
          </p>
        )}
        {status === "ready" && working && (
          <p className="notice">{t("An agent is still answering. Restarting now stops it.")}</p>
        )}
        <Failure failed={failed} />
        <div className="dialog-foot">
          {status === "available" && (
            <>
              <button
                type="button"
                className="button"
                onClick={() => {
                  updates.skip();
                  onClose();
                }}
              >
                {t("Skip this version")}
              </button>
              <button type="button" className="button primary" onClick={updates.download}>
                {t("Update")}
              </button>
            </>
          )}
          {(status === "downloading" || status === "installing") && (
            <button type="button" className="button" onClick={onClose}>
              {t("Continue in the background")}
            </button>
          )}
          {status === "ready" && (
            <>
              <button type="button" className="button" onClick={onClose}>
                {t("Later")}
              </button>
              <button type="button" className="button primary" onClick={updates.install}>
                {t("Restart")}
              </button>
            </>
          )}
        </div>
      </div>
    </Modal>
  );
}

/** Line of the About page: search now, or come back to a skipped version. */
export function UpdateLine({ updates }: { updates: Updates }) {
  const { status, version, percent, failed } = updates;
  const text = {
    none: failed === "check" ? t("The check failed. Look at the connection, then try again.") : t("You have the latest version."),
    checking: t("Checking for updates"),
    available: t("Version {version} is available.", { version }),
    downloading: `${t("Downloading the update")} (${asPercent(percent)})`,
    installing: t("Installing the update"),
    ready: t("Version {version} is ready to install.", { version }),
  }[status];
  return (
    <>
      <div className="setting">
        <div>
          <h3>{t("Updates")}</h3>
          <p className="hint" role="status">{text}</p>
          <Failure failed={failed} />
        </div>
        {status === "available" ? (
          <button type="button" className="button" onClick={updates.download}>
            {t("Update")}
          </button>
        ) : status === "ready" ? (
          <button type="button" className="button" onClick={updates.install}>
            {t("Restart")}
          </button>
        ) : (
          <button
            type="button"
            className="button"
            disabled={status !== "none"}
            onClick={updates.check}
          >
            {t("Check for updates")}
          </button>
        )}
      </div>
      <p className="hint">
        {t("The application asks GitHub for the number of the latest version when it opens, then every six hours.")}
      </p>
    </>
  );
}

"use strict";
// Updates of the application, from the releases published on GitHub. Nothing is downloaded nor
// installed before the user asks for it.

const PERIOD = 6 * 3600 * 1000;

/**
 * @param updater `autoUpdater` of electron-updater.
 * @param publish receives the state each time it changes. Its `status` is "none", "checking",
 * "available", "downloading" or "ready"; `failed` names the last action that did not work.
 */
function followUpdates(updater, publish) {
  updater.autoDownload = false;
  // without a click on "Restart", closing the application only closes it
  updater.autoInstallOnAppQuit = false;
  let state = { status: "none", version: "", size: 0, percent: 0, failed: "" };
  const set = (change) => {
    state = { ...state, ...change };
    publish(state);
  };

  // the other errors also come from the promises below
  updater.on("error", () => state.status === "ready" && set({ failed: "install" }));
  updater.on("download-progress", ({ percent }) => {
    const whole = Math.floor(percent);
    if (state.status === "downloading" && whole !== state.percent) set({ percent: whole });
  });

  /** A check made in the background stays silent when the network is down. */
  async function check({ silent = false } = {}) {
    if (!["none", "available"].includes(state.status)) return;
    const before = state.status;
    set({ status: "checking", failed: "" });
    try {
      const found = await updater.checkForUpdates();
      if (!found?.isUpdateAvailable) return set({ status: "none", version: "", size: 0 });
      const { version, files } = found.updateInfo;
      set({ status: "available", version, size: packageSize(files) });
    } catch {
      set({ status: before, failed: silent ? "" : "check" });
    }
  }

  async function download() {
    if (state.status !== "available") return;
    set({ status: "downloading", percent: 0, failed: "" });
    try {
      await updater.downloadUpdate();
      set({ status: "ready", percent: 100 });
    } catch {
      set({ status: "available", failed: "download" });
    }
  }

  /** Close the application, replace it and open it again. */
  function install() {
    if (state.status !== "ready") return;
    set({ failed: "" });
    updater.quitAndInstall();
  }

  void check({ silent: true });
  const timer = setInterval(() => void check({ silent: true }), PERIOD);
  return { state: () => state, check, download, install, stop: () => clearInterval(timer) };
}

/** Size of the package that this installation would download. */
function packageSize(files = []) {
  const extension = process.env.APPIMAGE ? ".AppImage" : ".deb";
  return files.find(({ url }) => url.endsWith(extension))?.size ?? 0;
}

module.exports = { followUpdates };

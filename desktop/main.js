"use strict";
// Desktop window of T4 Science: starts the local server, shows its interface, stops it at the end.

const { app, BrowserWindow, Menu, dialog, ipcMain, nativeTheme, session, shell } = require("electron");
const { autoUpdater } = require("electron-updater");
const { spawn } = require("node:child_process");
const path = require("node:path");
const { serverEnvironment } = require("./environment");
const { followUpdates } = require("./updates");

const START_TIMEOUT = 60_000;
const ADDRESS = /(http:\/\/127\.0\.0\.1:\d+)\/api\/login\?token=[\w-]+/;

const WAITING = `data:text/html,${encodeURIComponent(
  '<title>T4 Science</title><style>html{color-scheme:light dark}body{font:15px sans-serif;' +
    "color:#7d8492;display:grid;place-items:center;height:90vh}</style>T4 Science",
)}`;

let server = null;
let window = null;
let origin = null;
let quitting = false;

/** Python shipped with the application, or the one of the repository during development. */
function pythonPath() {
  const root = app.isPackaged
    ? path.join(process.resourcesPath, "python")
    : path.join(__dirname, "..", ".venv");
  return path.join(root, "bin", "python3");
}

/** Start the server and give the address it prints. */
async function startServer() {
  const environment = await serverEnvironment();
  return new Promise((resolve, reject) => {
    server = spawn(pythonPath(), ["-m", "t4science.cli", "--no-browser", "--stop-with-input"], {
      env: environment,
      cwd: app.getPath("home"),
      // the system closes this input if the application crashes, which stops the server
      stdio: ["pipe", "pipe", "pipe"],
    });
    let printed = "";
    let errors = "";
    const timer = setTimeout(
      () => reject(new Error(`The server did not start.\n${errors}`)),
      START_TIMEOUT,
    );
    server.stdout.on("data", (data) => {
      printed += data;
      const found = ADDRESS.exec(printed);
      if (!found) return;
      clearTimeout(timer);
      resolve({ login: found[0], origin: found[1] });
    });
    server.stderr.on("data", (data) => {
      errors = (errors + data).slice(-3000);
      process.stderr.write(data);
    });
    server.on("error", (error) => {
      clearTimeout(timer);
      reject(error);
    });
    server.on("exit", (code) => {
      clearTimeout(timer);
      server = null;
      fail(new Error(`The server stopped (code ${code}).\n${errors}`));
    });
  });
}

function fail(error) {
  if (quitting || !window) return; // the user has closed the application
  dialog.showErrorBox("T4 Science", error.message);
  app.quit();
}

/** The address is known a little before the server listens. */
async function load(target) {
  for (let attempt = 0; window; attempt += 1) {
    try {
      return await window.loadURL(target);
    } catch (error) {
      if (!window) return;
      if (attempt >= 40 || error.code !== "ERR_CONNECTION_REFUSED") throw error;
      await new Promise((done) => setTimeout(done, 250));
    }
  }
}

/** The interface keeps the chosen theme in a cookie: the window and its menus follow it. */
async function followTheme() {
  const { cookies } = session.defaultSession;
  const apply = ({ name, value }) => {
    if (name === "t4-theme" && ["system", "light", "dark"].includes(value)) {
      nativeTheme.themeSource = value;
    }
  };
  cookies.on("changed", (_event, cookie, _cause, removed) => removed || apply(cookie));
  (await cookies.get({ name: "t4-theme" })).forEach(apply);
}

/** The interface may copy a text and, for dictation, listen to the microphone. Nothing else. */
function isAllowed(permission, details) {
  if (permission === "clipboard-sanitized-write") return true;
  const wanted = details.mediaTypes ?? [];
  return permission === "media" && wanted.length > 0 && wanted.every((type) => type === "audio");
}

/** Let the interface follow the updates. From the repository, there is nothing to update. */
function offerUpdates() {
  const updates =
    app.isPackaged && autoUpdater.isUpdaterActive()
      ? followUpdates(
          autoUpdater,
          (state) => window?.webContents.send("updates:changed", state),
          () => {
            app.relaunch();
            app.quit();
          },
        )
      : null;
  const answer = (name, action) =>
    ipcMain.handle(`updates:${name}`, (event) => {
      if (!updates || event.senderFrame?.origin !== origin) return null;
      return action(updates);
    });
  answer("state", (it) => it.state());
  answer("check", (it) => it.check());
  answer("download", (it) => it.download());
  answer("install", (it) => it.install());
}

function openWindow() {
  window = new BrowserWindow({
    width: 1500,
    height: 950,
    minWidth: 900,
    minHeight: 600,
    autoHideMenuBar: true,
    title: "T4 Science",
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#15171b" : "#ffffff",
    icon: path.join(__dirname, "resources", "icons", "512x512.png"),
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      preload: path.join(__dirname, "preload.js"),
    },
  });
  const outside = (target) => {
    if (/^https?:/.test(target)) void shell.openExternal(target);
  };
  window.webContents.setWindowOpenHandler(({ url }) => {
    outside(url);
    return { action: "deny" };
  });
  window.webContents.on("will-navigate", (event, url) => {
    if (new URL(url).origin === origin) return;
    event.preventDefault();
    outside(url);
  });
  window.webContents.session.setPermissionRequestHandler((_contents, permission, answer, details) =>
    answer(isAllowed(permission, details)),
  );
  window.on("closed", () => {
    window = null;
  });
}

Menu.setApplicationMenu(
  Menu.buildFromTemplate([
    { role: "fileMenu" },
    { role: "editMenu" },
    {
      label: "View",
      submenu: ["reload", "resetZoom", "zoomIn", "zoomOut", "togglefullscreen", "toggleDevTools"].map(
        (role) => ({ role }),
      ),
    },
  ]),
);

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (!window) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.on("window-all-closed", () => app.quit());
  app.on("will-quit", () => {
    quitting = true;
    server?.kill("SIGTERM");
  });
  app
    .whenReady()
    .then(async () => {
      await followTheme();
      // the page comes from this machine: a kept one could only be that of a former version
      await session.defaultSession.clearCache();
      offerUpdates();
      openWindow();
      // the server takes a few seconds: the window is shown at once
      const [found] = await Promise.all([startServer(), window.loadURL(WAITING)]);
      origin = found.origin;
      await load(found.login);
    })
    .catch(fail);
}

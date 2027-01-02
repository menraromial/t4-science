"use strict";
// Desktop window of T4 Science: starts the local server, shows its interface, stops it at the end.

const { app, BrowserWindow, Menu, dialog, ipcMain, nativeTheme, session, shell } = require("electron");
const { autoUpdater } = require("electron-updater");
const { spawn } = require("node:child_process");
const { readFileSync, writeFileSync } = require("node:fs");
const { connect } = require("node:net");
const path = require("node:path");
const { serverEnvironment } = require("./environment");
const { followUpdates } = require("./updates");

const START_TIMEOUT = 60_000;
const ADDRESS = /(http:\/\/127\.0\.0\.1:\d+)\/api\/login\?token=[\w-]+/;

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

/** File of this application in the folder of the user. */
const inData = (name) => path.join(app.getPath("userData"), name);

/** Start the server and give the address it prints. */
async function startServer() {
  const environment = await serverEnvironment(process.env, inData("terminal-path.json"));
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

/** The address is known a little before the server listens. A page that fails to open would
 * take the place of the drawing: the port is tried first. */
async function listening(address) {
  const { hostname, port } = new URL(address);
  for (const end = Date.now() + START_TIMEOUT; Date.now() < end; ) {
    const open = await new Promise((resolve) => {
      const probe = connect({ host: hostname, port: Number(port) });
      probe.once("error", () => resolve(false));
      probe.once("connect", () => {
        probe.destroy();
        resolve(true);
      });
    });
    if (open) return;
    await new Promise((done) => setTimeout(done, 40));
  }
  throw new Error("The server does not answer.");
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

/** After an update, a page that was kept would be that of the former version. */
async function forgetFormerVersion() {
  const file = inData("last-version");
  let last = "";
  try {
    last = readFileSync(file, "utf8");
  } catch {
    // first start
  }
  if (last === app.getVersion()) return;
  await session.defaultSession.clearCache();
  writeFileSync(file, app.getVersion());
}

/** Drawing shown while the server starts. */
const showSplash = () =>
  window.loadFile(path.join(__dirname, "splash.html"), {
    query: { version: app.getVersion(), language: app.getLocale().slice(0, 2) },
  });

function openWindow() {
  window = new BrowserWindow({
    width: 1500,
    height: 950,
    minWidth: 900,
    minHeight: 600,
    autoHideMenuBar: true,
    title: "T4 Science",
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#0b0c0e" : "#eef0f3",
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
      await forgetFormerVersion();
      offerUpdates();
      openWindow();
      // the server takes a moment: the window is shown at once
      const [found] = await Promise.all([startServer(), showSplash()]);
      origin = found.origin;
      await listening(found.origin);
      await window?.loadURL(found.login);
    })
    .catch(fail);
}

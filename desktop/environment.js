"use strict";
// Environment of the server, when the application is opened from a desktop menu.

const { execFile } = require("node:child_process");
const { readFileSync, statSync, writeFileSync } = require("node:fs");
const path = require("node:path");

const MARK = "__T4_PATH__";
// set by the AppImage launcher for its own libraries: they would break the other programs
const LAUNCHER = ["APPDIR", "APPIMAGE", "ARGV0", "OWD", "LD_LIBRARY_PATH", "GSETTINGS_SCHEMA_DIR"];

/** PATH of a terminal. A desktop menu does not know the folders where agents are installed. */
function terminalPath(shell) {
  return new Promise((resolve) => {
    const command = `printf '%s' "${MARK}\${PATH}${MARK}"`;
    const options = { timeout: 5000, env: { ...process.env, TERM: "dumb" } };
    execFile(shell, ["-ilc", command], options, (_error, output) => {
      resolve(String(output).split(MARK)[1] || "");
    }).stdin.end();
  });
}

// what a shell reads when it opens: a folder is added to the PATH in one of them
const SHELL_FILES = [
  ".zshenv", ".zprofile", ".zshrc", ".zlogin",
  ".profile", ".bash_profile", ".bash_login", ".bashrc",
  ".config/fish/config.fish",
];
const REFRESH_AFTER = 20_000;

/** The shell and the dates of its files: the PATH found before is still good if they are the same. */
function shellState({ SHELL, HOME = "/", ZDOTDIR }) {
  const folders = ZDOTDIR && ZDOTDIR !== HOME ? [HOME, ZDOTDIR] : [HOME];
  const dates = folders.flatMap((folder) =>
    SHELL_FILES.map((file) => statSync(path.join(folder, file), { throwIfNoEntry: false })?.mtimeMs ?? 0),
  );
  return [SHELL, ...dates].join("|");
}

/** PATH of a terminal, which takes up to a few seconds to open: the last one is kept in a file. */
async function knownPath(environment, memory) {
  const state = shellState(environment);
  const ask = async () => {
    const found = await terminalPath(environment.SHELL);
    try {
      if (found && memory) writeFileSync(memory, JSON.stringify({ state, found }));
    } catch {
      // the next start will ask again
    }
    return found;
  };
  try {
    const kept = JSON.parse(readFileSync(memory, "utf8"));
    if (kept.state === state && typeof kept.found === "string") {
      // a file read by these ones can have changed: the next start will know
      setTimeout(ask, REFRESH_AFTER).unref();
      return kept.found;
    }
  } catch {
    // nothing kept yet
  }
  return ask();
}

/** `memory` is the file that keeps the PATH from one start to the next. */
async function serverEnvironment(environment = process.env, memory = "") {
  const kept = { ...environment };
  if (environment.APPDIR) for (const name of LAUNCHER) delete kept[name];
  const found = environment.SHELL ? await knownPath(environment, memory) : "";
  const folders = [...found.split(":"), ...(environment.PATH || "").split(":")];
  const inside = (folder) => environment.APPDIR && folder.startsWith(environment.APPDIR);
  kept.PATH = [...new Set(folders.filter((f) => f && !inside(f)))].join(":");
  kept.PYTHONDONTWRITEBYTECODE = "1";
  delete kept.PYTHONPATH;
  delete kept.PYTHONHOME;
  return kept;
}

module.exports = { serverEnvironment };

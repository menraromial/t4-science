"use strict";
// Environment of the server, when the application is opened from a desktop menu.

const { execFile } = require("node:child_process");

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

async function serverEnvironment(environment = process.env) {
  const kept = { ...environment };
  if (environment.APPDIR) for (const name of LAUNCHER) delete kept[name];
  const found = environment.SHELL ? await terminalPath(environment.SHELL) : "";
  const folders = [...found.split(":"), ...(environment.PATH || "").split(":")];
  const inside = (folder) => environment.APPDIR && folder.startsWith(environment.APPDIR);
  kept.PATH = [...new Set(folders.filter((f) => f && !inside(f)))].join(":");
  kept.PYTHONDONTWRITEBYTECODE = "1";
  delete kept.PYTHONPATH;
  delete kept.PYTHONHOME;
  return kept;
}

module.exports = { serverEnvironment };

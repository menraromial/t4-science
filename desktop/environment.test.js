"use strict";
const assert = require("node:assert");
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const path = require("node:path");
const { test } = require("node:test");
const { serverEnvironment } = require("./environment");

const base = { HOME: "/nonexistent", PATH: "/usr/bin:/bin" };

test("adds the folders known by the login shell, without duplicates", async () => {
  const shell = `${__dirname}/test-shell.sh`;
  const { PATH } = await serverEnvironment({ ...base, SHELL: shell });
  assert.equal(PATH, "/opt/agents/bin:/usr/bin:/bin");
});

test("keeps the current folders when the shell fails", async () => {
  const { PATH } = await serverEnvironment({ ...base, SHELL: "/nonexistent" });
  assert.equal(PATH, "/usr/bin:/bin");
});

test("removes what the AppImage launcher adds", async () => {
  const kept = await serverEnvironment({
    PATH: "/tmp/.mount_x/usr/bin:/usr/bin",
    APPDIR: "/tmp/.mount_x",
    LD_LIBRARY_PATH: "/tmp/.mount_x/usr/lib",
  });
  assert.equal(kept.PATH, "/usr/bin");
  assert.equal(kept.LD_LIBRARY_PATH, undefined);
});

test("keeps the PATH of the terminal until a file of the shell changes", async (context) => {
  const home = mkdtempSync(path.join(tmpdir(), "t4-shell-"));
  context.after(() => rmSync(home, { recursive: true }));
  const memory = path.join(home, "path.json");
  const environment = { HOME: home, PATH: "/usr/bin", SHELL: `${__dirname}/test-shell.sh` };
  const first = await serverEnvironment(environment, memory);
  assert.equal(first.PATH, "/opt/agents/bin:/usr/bin");

  // the shell is not opened again: what is in the file is used
  const { state } = JSON.parse(readFileSync(memory, "utf8"));
  writeFileSync(memory, JSON.stringify({ state, found: "/kept/bin" }));
  assert.equal((await serverEnvironment(environment, memory)).PATH, "/kept/bin:/usr/bin");

  writeFileSync(path.join(home, ".zshrc"), "export PATH=/new:$PATH");
  assert.equal((await serverEnvironment(environment, memory)).PATH, "/opt/agents/bin:/usr/bin");
});

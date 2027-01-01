"use strict";
const assert = require("node:assert");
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

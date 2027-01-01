"use strict";
const assert = require("node:assert");
const { EventEmitter } = require("node:events");
const { test } = require("node:test");
const { followUpdates } = require("./updates");

const files = [
  { url: "t4-science-0.4.0-x86_64.AppImage", size: 300 },
  { url: "t4-science-0.4.0-amd64.deb", size: 200 },
];

function start(t, actions = {}, { file = "/tmp/t4.AppImage", installDeb, reopen } = {}) {
  const updater = Object.assign(new EventEmitter(), {
    autoDownload: true,
    checkForUpdates: async () => ({ isUpdateAvailable: true, updateInfo: { version: "0.4.0", files } }),
    downloadUpdate: async () => {
      updater.emit("download-progress", { percent: 45.7 });
      return [file];
    },
    quitAndInstall: () => assert.fail("installed without a request"),
    ...actions,
  });
  const states = [];
  const updates = followUpdates(updater, (state) => states.push(state), reopen, installDeb);
  t.after(updates.stop);
  return { updater, updates, states };
}
const settled = () => new Promise((done) => setImmediate(done));

test("announces a version and downloads nothing by itself", async (t) => {
  const { updater, updates } = start(t, { downloadUpdate: () => assert.fail("downloaded") });
  await settled();
  assert.equal(updater.autoDownload, false);
  assert.equal(updater.autoInstallOnAppQuit, false);
  const { status, version, size } = updates.state();
  assert.deepEqual([status, version, size], ["available", "0.4.0", 200]);
  updates.install();
  assert.equal(updates.state().status, "available");
});

test("downloads, then installs, each on request", async (t) => {
  let installed = 0;
  const { updates, states } = start(t, { quitAndInstall: () => (installed += 1) });
  await settled();
  await updates.download();
  assert.ok(states.some((s) => s.status === "downloading" && s.percent === 45));
  assert.deepEqual([updates.state().status, installed], ["ready", 0]);
  updates.install();
  assert.equal(installed, 1);
});

test("a failed download can be tried again", async (t) => {
  const { updates } = start(t, { downloadUpdate: () => Promise.reject(new Error("network")) });
  await settled();
  await updates.download();
  assert.deepEqual([updates.state().status, updates.state().failed], ["available", "download"]);
});

test("a refused password leaves the update ready", async (t) => {
  const { updater, updates } = start(t, {
    quitAndInstall: () => updater.emit("error", new Error("not authorised")),
  });
  await settled();
  await updates.download();
  updates.install();
  assert.deepEqual([updates.state().status, updates.state().failed], ["ready", "install"]);
});

test("a deb is installed while the window still answers", async (t) => {
  const steps = [];
  let finish;
  const installDeb = (file) => new Promise((done) => (steps.push(file), (finish = done)));
  const options = { file: "/tmp/t4 1.deb", installDeb, reopen: () => steps.push("reopened") };
  const { updates } = start(t, {}, options);
  await settled();
  await updates.download();
  const installed = updates.install();
  void updates.install(); // a second click does nothing
  assert.deepEqual([updates.state().status, steps], ["installing", ["/tmp/t4 1.deb"]]);
  finish();
  await installed;
  assert.deepEqual(steps, ["/tmp/t4 1.deb", "reopened"]);
});

test("a deb that cannot be installed leaves the update ready", async (t) => {
  const installDeb = () => Promise.reject(new Error("not authorised"));
  const reopen = () => assert.fail("reopened");
  const { updates } = start(t, {}, { file: "/tmp/t4.deb", installDeb, reopen });
  await settled();
  await updates.download();
  await updates.install();
  assert.deepEqual([updates.state().status, updates.state().failed], ["ready", "install"]);
});

test("only a requested check reports a failure", async (t) => {
  const { updates } = start(t, { checkForUpdates: () => Promise.reject(new Error("offline")) });
  await settled();
  assert.deepEqual([updates.state().status, updates.state().failed], ["none", ""]);
  await updates.check();
  assert.deepEqual([updates.state().status, updates.state().failed], ["none", "check"]);
});

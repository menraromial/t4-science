"use strict";
// What the interface can ask the window for. It gets nothing else from Electron.

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("t4desktop", {
  /** Current state, or null when this installation cannot update itself. */
  updates: () => ipcRenderer.invoke("updates:state"),
  onUpdates: (listener) => {
    const receive = (_event, state) => listener(state);
    ipcRenderer.on("updates:changed", receive);
    return () => ipcRenderer.off("updates:changed", receive);
  },
  checkUpdates: () => ipcRenderer.invoke("updates:check"),
  downloadUpdate: () => ipcRenderer.invoke("updates:download"),
  installUpdate: () => ipcRenderer.invoke("updates:install"),
});

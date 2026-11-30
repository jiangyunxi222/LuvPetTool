"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("tool", {
  open: folder => ipcRenderer.invoke("tool:open", folder),
  model: member => ipcRenderer.invoke("tool:model", member),
  option: name => ipcRenderer.invoke("tool:option", name),
  inspect: () => ipcRenderer.invoke("tool:inspect"),
  copyMcpConfig: () => ipcRenderer.invoke("tool:copy-mcp-config"),
  export: (mode, edits, format) => ipcRenderer.invoke("tool:export", mode, edits, format),
});

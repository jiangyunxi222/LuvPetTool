"use strict";

const { app, BrowserWindow, clipboard, dialog, ipcMain, net, protocol } = require("electron");
const { spawn } = require("node:child_process");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const entry = "luvpet-tool://app/index.html";
const files = new Set(["index.html", "style.css", "app.js", "brand.svg"]);
const filters = {
  source: [{ name: "模型与角色包", extensions: ["json", "wpk", "lpk"] }],
  preview: [{ name: "工坊封面", extensions: ["png", "jpg", "jpeg"] }],
  controls: [{ name: "LuvPet 控制配置", extensions: ["json"] }],
};
let window, source;
const options = {};

protocol.registerSchemesAsPrivileged([{ scheme: "luvpet-tool", privileges: { standard: true, secure: true } }]);

function workerCommand() {
  const backend = path.join(process.resourcesPath, "backend", "LuvPetToolWorker.exe");
  return app.isPackaged ? { command: backend, args: [] } : {
    command: process.env.LUVPET_TOOL_PYTHON || "python",
    args: [path.join(app.getAppPath(), "workshop_editor.py")],
  };
}

function worker(request) {
  const { command, args } = workerCommand();
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
    const pieces = [];
    let size = 0, errors = "";
    child.stdout.on("data", chunk => {
      size += chunk.length;
      if (size > 16 * 1024 * 1024) {
        child.kill();
        reject(new Error("制作结果超过大小限制。"));
      } else pieces.push(chunk);
    });
    child.stderr.setEncoding("utf8");
    child.stderr.on("data", chunk => { if (errors.length < 4096) errors += chunk.slice(0, 4096 - errors.length); });
    child.stdin.on("error", () => {});
    child.on("error", reject);
    child.on("close", () => {
      try {
        const result = JSON.parse(Buffer.concat(pieces).toString("utf8"));
        if (result.ok) resolve(result.data);
        else reject(new Error(result.error || "制作失败。"));
      } catch {
        reject(new Error(errors.trim() || "制作进程未返回结果。"));
      }
    });
    child.stdin.end(JSON.stringify(request));
  });
}

function handle(name, request) {
  ipcMain.handle(`tool:${name}`, (event, ...args) => {
    if (event.sender !== window?.webContents || event.senderFrame?.url !== entry) throw new Error("无效的制作窗口。");
    return request(...args);
  });
}

async function openSource(folder) {
  const selection = await dialog.showOpenDialog(window, folder ? { properties: ["openDirectory"] }
    : { properties: ["openFile"], filters: filters.source });
  const pathname = selection.filePaths[0];
  if (selection.canceled || !pathname) return;
  const data = await worker({ operation: "open", source: pathname });
  source = pathname;
  for (const key of Object.keys(options)) delete options[key];
  return { ...data, path: source, name: path.basename(source) };
}

app.whenReady().then(() => {
  protocol.handle("luvpet-tool", request => {
    const url = new URL(request.url);
    const filename = url.pathname.slice(1);
    return url.hostname === "app" && files.has(filename)
      ? net.fetch(pathToFileURL(path.join(__dirname, "..", "ui", filename)).href)
      : new Response(null, { status: 404 });
  });
  handle("open", openSource);
  handle("model", member => worker({ operation: "model", source, member }));
  handle("inspect", () => worker({ operation: "inspect", source }));
  handle("copy-mcp-config", async () => {
    const selection = await dialog.showOpenDialog(window, { title: "选择 MCP 工作区", properties: ["openDirectory"] });
    const workspace = selection.filePaths[0];
    if (selection.canceled || !workspace) return false;
    const { command, args } = workerCommand();
    clipboard.writeText(JSON.stringify({ mcpServers: { "luvpet-tool": {
      command, args: [...args, "--mcp", "--workspace", workspace],
    } } }, null, 2));
    return true;
  });
  handle("option", async name => {
    if (!Object.hasOwn(filters, name) && name !== "layers") return;
    if (name === "source") return;
    const result = await dialog.showOpenDialog(window, name === "layers" ? { properties: ["openDirectory"] }
      : { properties: ["openFile"], filters: filters[name] });
    const pathname = result.filePaths[0];
    if (result.canceled || !pathname) return;
    options[name] = pathname;
    return path.basename(options[name]);
  });
  handle("export", async (mode, edits, format = "wpk") => {
    if (!source || !["base", "extension"].includes(mode)) return;
    if (!["wpk", "lpk"].includes(format) || (mode === "extension" && format !== "wpk")) return;
    const title = path.basename(source).replace(/(?:(?:\.model3?)?\.json|\.[lw]pk)$/i, "");
    const suffix = mode === "extension" ? "-LuvPet" : format === "wpk" ? "-Workshop" : "-Model";
    const result = await dialog.showSaveDialog(window, {
      defaultPath: path.join(path.dirname(source), `${title}${suffix}.${format}`),
      filters: [{ name: format.toUpperCase(), extensions: [format] }], properties: ["showOverwriteConfirmation"],
    });
    if (result.canceled || !result.filePath) return;
    if (path.extname(result.filePath).toLowerCase() !== `.${format}`) throw new Error(`请使用 .${format} 扩展名。`);
    if (mode === "extension" && path.resolve(result.filePath).toLowerCase() === path.resolve(source).toLowerCase()) {
      throw new Error("请为 LuvPetConfig 副本选择另一个输出文件。");
    }
    return worker({ operation: "export", source, output: result.filePath, mode, edits, ...options });
  });
  window = new BrowserWindow({
    title: "LuvPet · 制作工具", width: 1160, height: 820, minWidth: 760, minHeight: 560,
    backgroundColor: "#f7f6f9", autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, "preload.cjs"), contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  window.removeMenu();
  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  window.webContents.on("will-navigate", event => event.preventDefault());
  window.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  return window.loadURL(entry);
});
app.on("window-all-closed", () => app.quit());

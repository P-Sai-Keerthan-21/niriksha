/** Electron main process: one window, one sidecar, one narrow bridge between them. */

import path from "node:path";

import {
  app, BrowserWindow, dialog, ipcMain, Menu, protocol, session,
  type IpcMainInvokeEvent, type OpenDialogOptions, type Session,
} from "electron";

import { CHANNEL } from "../shared/ipc";
import { hasDatabase, profileFolder, sidecarCommand } from "./command";
import { Gateway } from "./gateway";
import { isPageUrl, ORIGIN, SCHEME, servePage } from "./page";
import { loadPreferences, savePreferences } from "./preferences";
import { Sidecar } from "./sidecar";

const FORBIDDEN_SWITCHES = [
  "remote-debugging-port", "remote-debugging-pipe", "inspect", "inspect-brk", "load-extension",
  "disable-web-security", "no-sandbox", "js-flags", "proxy-server", "host-rules",
];

const debugged = !__DEV_BUILD__ && FORBIDDEN_SWITCHES.some((name) => app.commandLine.hasSwitch(name));

// Before the lock, which belongs to this folder: so tests can run side by side.
const testProfile = __DEV_BUILD__ ? process.env.TN_DEV_USER_DATA : undefined;
app.setPath("userData", testProfile ?? profileFolder(app.getPath("appData")));

if (debugged || !app.requestSingleInstanceLock()) {
  app.exit(debugged ? 5 : 0);
} else {
  run();
}

function run(): void {
  app.enableSandbox();
  // Day before month, and a 24-hour clock, in date and time fields.
  app.commandLine.appendSwitch("lang", "en-GB");
  // No request may leave this computer, not even one that Chromium makes by itself.
  app.commandLine.appendSwitch("disable-background-networking");
  app.commandLine.appendSwitch("disable-component-update");
  app.commandLine.appendSwitch("disable-domain-reliability");
  app.commandLine.appendSwitch("host-resolver-rules", "MAP * ~NOTFOUND");
  protocol.registerSchemesAsPrivileged([
    { scheme: SCHEME, privileges: { standard: true, secure: true } },
  ]);

  let window: BrowserWindow | null = null;
  const gateway = new Gateway();
  const sidecar = new Sidecar(
    sidecarCommand(app.isPackaged, process.resourcesPath, app.getAppPath()),
    hasDatabase,
    (state, endpoint) => {
      if (endpoint) gateway.connect(endpoint);
      else gateway.disconnect();
      if (window && !window.isDestroyed()) window.webContents.send(CHANNEL.engineChanged, state);
    },
  );

  const fromPage = (event: IpcMainInvokeEvent): boolean =>
    window !== null && event.sender === window.webContents &&
    event.senderFrame === window.webContents.mainFrame && isPageUrl(event.senderFrame.url);
  const handle = (channel: string, answer: (input: unknown) => unknown): void => {
    ipcMain.handle(channel, (event, input: unknown) => {
      if (!fromPage(event)) throw new Error("refused");
      return answer(input);
    });
  };
  handle(CHANNEL.request, (input) => gateway.handle(input));
  handle(CHANNEL.engine, () => sidecar.state);
  handle(CHANNEL.restart, () => sidecar.restart());
  const preferences = path.join(app.getPath("userData"), "preferences.json");
  handle(CHANNEL.loadPreferences, () => loadPreferences(preferences));
  handle(CHANNEL.savePreferences, (input) => savePreferences(preferences, input));
  const choose = async (title: unknown, options: OpenDialogOptions): Promise<string | null> => {
    if (!window) return null;
    const chosen = await dialog.showOpenDialog(window, {
      ...options, title: typeof title === "string" ? title.slice(0, 200) : undefined,
    });
    return chosen.canceled ? null : (chosen.filePaths[0] ?? null);
  };
  handle(CHANNEL.chooseFolder, (title) =>
    choose(title, { properties: ["openDirectory", "dontAddToRecent"] }));
  handle(CHANNEL.chooseTemplate, (title) =>
    choose(title, {
      properties: ["openFile", "dontAddToRecent"],
      filters: [{ name: "Word, Text (.docx, .txt)", extensions: ["docx", "txt"] }],
    }));

  app.on("second-instance", () => {
    if (!window) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.on("web-contents-created", (_event, contents) => {
    contents.on("will-navigate", (event) => event.preventDefault());
    contents.on("will-redirect", (event) => event.preventDefault());
    contents.on("will-frame-navigate", (event) => event.preventDefault());
    contents.on("will-attach-webview", (event) => event.preventDefault());
    contents.setWindowOpenHandler(() => ({ action: "deny" }));
  });

  let stopped = false;
  app.on("before-quit", (event) => {
    if (stopped) return;
    event.preventDefault();
    window?.hide();
    gateway.disconnect();
    void sidecar.stop().finally(() => {
      stopped = true;
      app.quit();
    });
  });
  app.on("window-all-closed", () => app.quit());

  void app.whenReady().then(() => {
    const root = path.join(__dirname, "..", "renderer");
    const own = session.fromPartition("tn-investigation"); // in memory: nothing is kept on disk
    protect(own);
    own.protocol.handle(SCHEME, (request) => servePage(root, request));
    if (!__DEV_BUILD__) Menu.setApplicationMenu(null);
    window = createWindow(own);
    window.on("closed", () => {
      window = null;
    });
    void window.loadURL(`${ORIGIN}/`);
    sidecar.start();
  });
}

function protect(own: Session): void {
  own.webRequest.onBeforeRequest((details, done) => {
    const devtools = __DEV_BUILD__ && details.url.startsWith("devtools://");
    done({ cancel: !isPageUrl(details.url) && !devtools });
  });
  own.setPermissionRequestHandler((_contents, _permission, answer) => answer(false));
  own.setPermissionCheckHandler(() => false);
  own.setDevicePermissionHandler(() => false);
  own.on("will-download", (event) => event.preventDefault());
  own.setSpellCheckerEnabled(false); // it would download dictionaries
}

function createWindow(own: Session): BrowserWindow {
  const window = new BrowserWindow({
    width: 1440, height: 900, minWidth: 800, minHeight: 460, // 1280x720 at 150%
    show: false,
    autoHideMenuBar: true, backgroundColor: "#f4f6f6", title: "NIRIKSHA — Cybercrime Investigation",
    webPreferences: {
      preload: path.join(__dirname, "..", "preload", "preload.cjs"),
      session: own, contextIsolation: true, sandbox: true, nodeIntegration: false,
      webSecurity: true, webviewTag: false, spellcheck: false, devTools: __DEV_BUILD__,
      navigateOnDragDrop: false,
    },
  });
  window.once("ready-to-show", () => {
    if (!(__DEV_BUILD__ && process.env.TN_DEV_USER_DATA)) window.maximize();
    window.show();
  });
  return window;
}

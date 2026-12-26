import { contextBridge, ipcRenderer, type IpcRendererEvent } from "electron";

import { CHANNEL, type AppBridge, type EngineState } from "../shared/ipc";

const bridge: AppBridge = {
  request: ({ method, path, body }) => ipcRenderer.invoke(CHANNEL.request, { method, path, body }),
  chooseFolder: (title) => ipcRenderer.invoke(CHANNEL.chooseFolder, title),
  chooseTemplate: (title) => ipcRenderer.invoke(CHANNEL.chooseTemplate, title),
  loadPreferences: () => ipcRenderer.invoke(CHANNEL.loadPreferences),
  savePreferences: (preferences) => ipcRenderer.invoke(CHANNEL.savePreferences, preferences),
  engine: () => ipcRenderer.invoke(CHANNEL.engine),
  restart: () => ipcRenderer.invoke(CHANNEL.restart),
  onEngineChanged: (listener) => {
    const pass = (_event: IpcRendererEvent, state: EngineState): void => listener(state);
    ipcRenderer.on(CHANNEL.engineChanged, pass);
    return () => ipcRenderer.removeListener(CHANNEL.engineChanged, pass);
  },
};

contextBridge.exposeInMainWorld("app", bridge);

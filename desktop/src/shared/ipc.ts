/** What the page and the main process say to each other. Nothing else crosses the bridge. */

import type { Method } from "./routes";

export const CHANNEL = {
  request: "app:request",
  chooseFolder: "app:choose-folder",
  chooseTemplate: "app:choose-template",
  engine: "app:engine",
  restart: "app:restart",
  engineChanged: "app:engine-changed",
  loadPreferences: "app:load-preferences",
  savePreferences: "app:save-preferences",
} as const;

export interface AppRequest {
  method: Method;
  path: string;
  body?: unknown;
}

/** ``code`` is null if the backend gave none, such as for an unknown route. */
export type AppResponse =
  | { ok: true; status: number; data: unknown }
  | { ok: false; status: number; code: string | null; detail: string };

export type EngineState =
  | { state: "starting" }
  | { state: "ready" }
  | { state: "stopped"; reason: EngineProblem }
  /** No database, or an older one. ``commands`` create or update it, and add an administrator. */
  | { state: "stopped"; reason: "NOT_SET_UP"; commands: string[] };

export type EngineProblem =
  | "NOT_FOUND" // the program is missing
  | "BLOCKED" // Windows refused to start it
  | "NOT_CLEAN" // 1
  | "NO_PIPE" // 2
  | "STARTUP_FAILED" // 3, and anything unknown before it was ready
  | "ALREADY_RUNNING" // 4
  | "TIMED_OUT"
  | "BAD_ANSWER"
  | "CRASHED"; // stopped after it was ready

/** The only things kept outside the database. Never anything about a case or a user. */
export interface Preferences {
  language: "en" | "ta";
  theme: "light" | "dark";
}

export interface AppBridge {
  request(request: AppRequest): Promise<AppResponse>;
  /** The chosen path, or null if the dialog was cancelled. */
  chooseFolder(title: string): Promise<string | null>;
  /** A Word or text file that the officer wants to use as a template, or null. */
  chooseTemplate(title: string): Promise<string | null>;
  loadPreferences(): Promise<Preferences>;
  savePreferences(preferences: Preferences): Promise<void>;
  engine(): Promise<EngineState>;
  restart(): Promise<void>;
  /** Returns a function that stops listening. */
  onEngineChanged(listener: (state: EngineState) => void): () => void;
}

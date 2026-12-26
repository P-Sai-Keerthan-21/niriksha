import { createContext, useContext } from "react";

import type { Preferences } from "../../shared/ipc";
import type { RecordType, SessionState, Uuid } from "../../shared/types";
import type { Dict } from "../i18n/en";
import type { Services } from "../lib/services";
import type { CasePage, Route } from "./route";

/** What is needed to read one original line. */
export interface SourceRef {
  record_type: RecordType;
  record_id: Uuid;
  case_id: Uuid;
}

export interface AppState {
  t: Dict;
  language: Preferences["language"];
  theme: Preferences["theme"];
  setPreferences: (change: Partial<Preferences>) => void;
}

/** A short message. ``open`` leads to the place where the rest stands. */
export interface ToastOptions {
  tone?: "ok" | "warn";
  open?: Route;
}

export interface ShellState {
  session: SessionState;
  route: Route;
  go: (route: Route) => void;
  openSource: (records: SourceRef[], at?: number) => void;
  toast: (text: string, options?: ToastOptions) => void;
  /** Values that survive a change of screen, until logout. Never written to disk. */
  kept: Map<string, unknown>;
}

export const AppContext = createContext<AppState | null>(null);
export const ShellContext = createContext<ShellState | null>(null);
/** Apart from the shell, because it changes every few seconds. */
export const ServicesContext = createContext<Services | null>(null);
/** The open case, for links to its pages. */
export const CaseContext = createContext<Uuid | null>(null);

function needed<T>(value: T | null): T {
  if (value === null) throw new Error("used outside of its provider");
  return value;
}

export const useApp = (): AppState => needed(useContext(AppContext));
export const useShell = (): ShellState => needed(useContext(ShellContext));
export const useServices = (): Services => needed(useContext(ServicesContext));

export function useCase(): { caseId: Uuid; goTo: (at: CasePage) => void } {
  const caseId = needed(useContext(CaseContext));
  const { go } = useShell();
  return { caseId, goTo: (at) => go({ screen: "case", caseId, at }) };
}

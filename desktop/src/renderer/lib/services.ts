/** The state of the engine, the database and the AI engine, only ever from an answer. */

import type { AssistantStatus } from "../../shared/types";
import { ApiError } from "./api";

export type Light = "checking" | "ok" | "starting" | "off" | "error";
interface Seen<T> { data?: T | undefined; error?: unknown }

export interface Services {
  engine: Light;
  database: Light;
  /** null: not shown to this user. */
  ai: Light | null;
  assistant: AssistantStatus | undefined;
  assistantError: unknown;
}

/** The engine answered if any answer came; the database only if the check passed. */
export function engineAndDatabase(seen: Seen<unknown>): [Light, Light] {
  if (seen.data !== undefined) return ["ok", "ok"];
  if (seen.error === undefined) return ["checking", "checking"];
  const answered = seen.error instanceof ApiError && seen.error.status > 0;
  return answered ? ["ok", "error"] : ["error", "checking"];
}

export function assistantLight(state: string | undefined): Light {
  if (state === undefined) return "checking";
  return state === "READY" || state === "NOT_LOADED" ? "ok" : state === "LOADING" ? "starting" : "off";
}

export function servicesOf(health: Seen<unknown>, assistant: Seen<AssistantStatus>, investigator: boolean): Services {
  const [engine, database] = engineAndDatabase(health);
  const unread = assistant.data === undefined && assistant.error !== undefined;
  return {
    engine, database, ai: investigator ? (unread ? "off" : assistantLight(assistant.data?.state)) : null,
    assistant: assistant.data, assistantError: assistant.error,
  };
}

export const EVERY = 6000;
/** Loading takes seconds, so its end is looked for more often. */
export const whileLoading = (last: AssistantStatus | undefined): number => (last?.state === "LOADING" ? 2000 : EVERY);

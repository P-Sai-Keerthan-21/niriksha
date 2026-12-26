/** Calls the backend through the bridge. The page never sees a token or a port. */

import type { AppBridge } from "../../shared/ipc";
import type { Method } from "../../shared/routes";

declare global {
  interface Window {
    app: AppBridge;
  }
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly detail: string;

  constructor(status: number, code: string | null, detail: string) {
    super(code ?? `status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }

  /** The running backend does not have this route yet. Its own refusals always have a code. */
  get isMissingRoute(): boolean {
    return this.code === null && (this.status === 404 || this.status === 405);
  }
}

type SessionProblem = "session_locked" | "not_logged_in" | "password_change_required";
const PROBLEMS: readonly string[] = ["session_locked", "not_logged_in", "password_change_required"];

let onSessionProblem: (problem: SessionProblem) => void = () => undefined;

/** One listener: the application, which then shows the lock or login screen. */
export function listenForSessionProblems(listener: (problem: SessionProblem) => void): () => void {
  onSessionProblem = listener;
  return () => {
    onSessionProblem = () => undefined;
  };
}

export async function call<T>(method: Method, path: string, body?: unknown): Promise<T> {
  let response;
  try {
    response = await window.app.request({ method, path, body });
  } catch {
    throw new ApiError(0, "engine_unavailable", "");
  }
  if (response.ok) return response.data as T;
  const error = new ApiError(response.status, response.code, response.detail);
  if (error.code && PROBLEMS.includes(error.code)) onSessionProblem(error.code as SessionProblem);
  throw error;
}

export const get = <T>(path: string): Promise<T> => call<T>("GET", path);
export const post = <T = null>(path: string, body?: unknown): Promise<T> => call<T>("POST", path, body);
export const patch = <T>(path: string, body: unknown): Promise<T> => call<T>("PATCH", path, body);

/** "?limit=50&offset=0". Empty values are left out. */
export function query(values: Record<string, string | number | boolean | undefined>): string {
  const given = Object.entries(values).filter(([, value]) => value !== undefined && value !== "");
  if (given.length === 0) return "";
  return `?${new URLSearchParams(given.map(([key, value]) => [key, String(value)])).toString()}`;
}

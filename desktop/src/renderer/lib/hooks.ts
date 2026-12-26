import { useCallback, useContext, useEffect, useState } from "react";

import { ShellContext } from "../app/context";
import type { Method } from "../../shared/routes";
import { ApiError, call } from "./api";

export interface Query<T> {
  data: T | undefined;
  error: unknown;
  loading: boolean;
  reload: () => void;
}

interface Settled<T> {
  key: string;
  round: number;
  data?: T;
  error?: unknown;
}

/**
 * Loads when the request changes. An answer to an earlier request is dropped.
 * ``path`` null: nothing is loaded yet. ``keep``: the earlier data stays until the new is there.
 */
export function useQuery<T>(
  method: Method, path: string | null, body?: unknown, keep = false,
): Query<T> {
  const key = path === null ? null : JSON.stringify([method, path, body]);
  const [round, setRound] = useState(0);
  const [settled, setSettled] = useState<Settled<T> | null>(null);

  useEffect(() => {
    if (key === null) return undefined;
    let wanted = true;
    const [own, target, sent] = JSON.parse(key) as [Method, string, unknown];
    call<T>(own, target, sent ?? undefined).then(
      (data) => { if (wanted) setSettled({ key, round, data }); },
      (error: unknown) => { if (wanted) setSettled({ key, round, error }); },
    );
    return () => { wanted = false; };
  }, [key, round]);

  const current = settled !== null && settled.key === key;
  return {
    data: current || keep ? settled?.data : undefined,
    error: current ? settled.error : undefined,
    loading: key !== null && !(current && settled.round === round),
    reload: useCallback(() => setRound((value) => value + 1), []),
  };
}

/** An answer older than this says nothing about now. */
export const FORGET_AFTER = 15_000;

/**
 * Asks again and again while ``path`` is not null. Only for requests that the engine does not
 * count as activity of the officer. Keeps the last answer until the next one, but forgets it when
 * the next one does not come. Rests while the window is hidden.
 * ``every``: milliseconds, or a function outside of the component that chooses them.
 */
export function usePolling<T>(
  path: string | null, every: number | ((last: T | undefined) => number),
): { data?: T; error?: unknown } {
  const [seen, setSeen] = useState<{ path: string; data?: T; error?: unknown } | null>(null);
  useEffect(() => {
    if (path === null) return undefined;
    let wanted = true;
    let asking = false;
    let refused = false;
    let answeredAt = Date.now();
    let next: ReturnType<typeof setTimeout>;
    let late: ReturnType<typeof setTimeout>;
    const ask = async (): Promise<void> => {
      asking = true;
      late = setTimeout(() => setSeen(null), FORGET_AFTER);
      let answer: { path: string; data?: T; error?: unknown };
      try {
        answer = { path, data: await call<T>("GET", path) };
      } catch (error) {
        answer = { path, error };
      }
      clearTimeout(late);
      asking = false;
      if (!wanted) return;
      answeredAt = Date.now();
      setSeen(answer);
      // Refused: asking again would only fill the log.
      refused = answer.error instanceof ApiError && [403, 404].includes(answer.error.status);
      if (refused || document.hidden) return;
      next = setTimeout(() => void ask(), typeof every === "number" ? every : every(answer.data));
    };
    const change = (): void => {
      clearTimeout(next);
      if (document.hidden || refused || asking) return;
      if (Date.now() - answeredAt > FORGET_AFTER) setSeen(null);
      void ask();
    };
    document.addEventListener("visibilitychange", change);
    void ask();
    return () => {
      wanted = false;
      clearTimeout(next);
      clearTimeout(late);
      document.removeEventListener("visibilitychange", change);
    };
  }, [path, every]);
  return seen !== null && seen.path === path ? seen : {};
}

export interface Action {
  busy: boolean;
  error: unknown;
  /** True if it worked. A second click while busy does nothing. */
  run: (work: () => Promise<void>) => Promise<boolean>;
  clear: () => void;
}

export function useAction(): Action {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(undefined);
  return {
    busy, error,
    run: async (work) => {
      if (busy) return false;
      setBusy(true);
      setError(undefined);
      try {
        await work();
        return true;
      } catch (problem) {
        setError(problem);
        return false;
      } finally {
        setBusy(false);
      }
    },
    clear: () => setError(undefined),
  };
}

/** Like useState, but the value is still there when the officer comes back to the screen. */
/** ``given`` comes first: another screen opened this one for it. */
export function useKept<T>(name: string, initial: T, given?: T): [T, (value: T) => void] {
  const kept = useContext(ShellContext)?.kept;
  const [value, setValue] = useState<T>(() =>
    given !== undefined ? given : kept?.has(name) ? kept.get(name) as T : initial);
  return [value, (next) => {
    kept?.set(name, next);
    setValue(next);
  }];
}

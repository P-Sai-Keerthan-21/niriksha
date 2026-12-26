/**
 * Imports run one after the other, also while another screen is open. Reading a file can take
 * minutes, so the queue lives outside of the screens. The backend keeps the results.
 */

import { useSyncExternalStore } from "react";

import type { ImportSummary, Uuid } from "../../shared/types";
import { ApiError, post } from "./api";

export interface ImportJob {
  caseId: Uuid;
  evidenceId: Uuid;
  name: string;
  /** replace: an earlier version is imported, and the officer has to decide. */
  state: "waiting" | "running" | "replace" | "failed" | "done";
  replace: boolean;
  startedAt: number;
  summary?: ImportSummary;
  error?: unknown;
}

let jobs: readonly ImportJob[] = [];
let running = false;
let generation = 0;
const listeners = new Set<() => void>();

function set(next: readonly ImportJob[]): void {
  jobs = next;
  listeners.forEach((listener) => listener());
}

function change(evidenceId: Uuid, values: Partial<ImportJob>): void {
  set(jobs.map((job) => (job.evidenceId === evidenceId ? { ...job, ...values } : job)));
}

export function useAllImports(): readonly ImportJob[] {
  return useSyncExternalStore((listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }, () => jobs);
}

export function useImports(caseId: Uuid): ImportJob[] {
  return useAllImports().filter((job) => job.caseId === caseId);
}

/** What became of these files. ``open``: failed, or a question is waiting. */
export function outcomeOf(all: readonly ImportJob[], ids: ReadonlySet<Uuid>): { done: number; open: number } {
  const own = all.filter((job) => ids.has(job.evidenceId));
  const done = own.filter((job) => job.state === "done" && job.summary?.status !== "FAILED").length;
  return { done, open: own.length - done };
}

/** At logout. A request that is already running finishes in the backend. */
export function forgetImports(): void {
  generation += 1;
  running = false;
  set([]);
}

export function dismissImport(evidenceId: Uuid): void {
  set(jobs.filter((job) => job.evidenceId !== evidenceId || job.state === "running"));
}

export function startImports(
  caseId: Uuid, files: { id: Uuid; original_filename: string }[], replace = false,
): void {
  const busy = new Set(jobs.filter((job) => job.state === "waiting" || job.state === "running")
    .map((job) => job.evidenceId));
  const added = files.filter((file) => !busy.has(file.id));
  const ids = new Set(added.map((file) => file.id));
  set([...jobs.filter((job) => !ids.has(job.evidenceId)), ...added.map((file): ImportJob => ({
    caseId, evidenceId: file.id, name: file.original_filename, state: "waiting", replace, startedAt: 0,
  }))]);
  if (!running) void work(generation);
}

export function resumeImports(): void {
  if (!running) void work(generation);
}

async function work(own: number): Promise<void> {
  running = true;
  for (;;) {
    const job = jobs.find((one) => one.state === "waiting");
    if (!job) break;
    change(job.evidenceId, { state: "running", startedAt: Date.now() });
    let result: Partial<ImportJob>;
    try {
      const summary = await post<ImportSummary>(
        `/cases/${job.caseId}/evidence/${job.evidenceId}/import`, { replace_earlier_version: job.replace });
      result = { state: "done", summary };
    } catch (error) {
      result = error instanceof ApiError && error.code === "earlier_version_imported"
        ? { state: "replace" } : { state: "failed", error };
    }
    if (own !== generation) return;
    if (result.error instanceof ApiError && result.error.code === "session_locked") {
      // Locked while files were waiting: continue after the password.
      change(job.evidenceId, { state: "waiting" });
      break;
    }
    change(job.evidenceId, result);
  }
  running = false;
}

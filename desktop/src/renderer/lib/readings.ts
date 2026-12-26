/** Scans whose text is being read. Reading goes on after its window is closed, so it is kept here. */

import { useSyncExternalStore } from "react";

import type { Evidence, OcrView, Uuid } from "../../shared/types";
import { post } from "./api";

export interface Reading {
  caseId: Uuid;
  evidenceId: Uuid;
}

let readings: readonly Reading[] = [];
const listeners = new Set<() => void>();

function set(next: readonly Reading[]): void {
  readings = next;
  listeners.forEach((listener) => listener());
}

export function useReadings(): readonly Reading[] {
  return useSyncExternalStore((listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }, () => readings);
}

export async function readScan(caseId: Uuid, one: Evidence): Promise<OcrView> {
  const own: Reading = { caseId, evidenceId: one.id };
  set([...readings, own]);
  try {
    return await post<OcrView>(`/cases/${caseId}/evidence/${one.id}/ocr`);
  } finally {
    set(readings.filter((reading) => reading !== own));
  }
}

/** The evidence files of a case: which can be imported, and which wait for the officer. */

import type { Evidence } from "../../shared/types";

type State = Pick<Evidence, "processing_status"> & { category: string | null };

export const IMPORTABLE: readonly (string | null)[] = ["CDR", "IPDR", "CAF", "BANK_STATEMENT"];

export const canImport = (one: State): boolean =>
  one.processing_status === "CONFIRMED" && IMPORTABLE.includes(one.category);

export const needsAttention = (one: State): boolean =>
  ["REGISTERED", "NEEDS_OCR", "FAILED"].includes(one.processing_status) || canImport(one);

/** Every word has to occur in the name, the folder or the SHA-256. */
export function matchesFile(one: Evidence, text: string): boolean {
  const all = `${one.original_filename}\n${one.relative_path}\n${one.sha256}`.toLowerCase();
  return text.toLowerCase().split(/\s+/).every((word) => all.includes(word));
}

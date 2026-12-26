/** What stands behind an answer, counted from what the engine sent. Null: nothing was searched. */

import type { AssistantAnswer } from "../../shared/types";

export interface Basis {
  results: number;
  /** Names of the files with records in the results. */
  files: string[];
  /** Not every line or source was sent, so there can be more files. */
  moreFiles: boolean;
  statements: number;
  supported: number;
}

export function basisOf({ answer, result, records }: AssistantAnswer): Basis | null {
  if (records) {
    if (records.for_asker) return null;
    const { lines, total } = records;
    return {
      results: total, files: names(lines.flatMap((one) => one.sources)), statements: 0, supported: 0,
      moreFiles: total > lines.length || lines.some((one) => one.source_count > one.sources.length),
    };
  }
  if (!result) return null;
  const claims = answer?.claims ?? [];
  return {
    results: result.result_count, files: names(result.evidence_sources), moreFiles: false,
    statements: claims.length, supported: claims.filter((one) => one.status === "VERIFIED").length,
  };
}

function names(sources: { evidence_id: string; original_filename: string }[]): string[] {
  return [...new Map(sources.map((one) => [one.evidence_id, one.original_filename])).values()];
}

// What a screen says in numbers has to come from the answer of the engine.
import { describe, expect, it } from "vitest";

import { basisOf } from "../../src/renderer/lib/basis";
import { matchesFile, needsAttention } from "../../src/renderer/lib/files";
import type { AssistantAnswer, Evidence } from "../../src/shared/types";

const answer = (values: object): AssistantAnswer => ({ answer: null, result: null, records: null, ...values }) as unknown as AssistantAnswer;
const source = (name: string) => ({ evidence_id: name, original_filename: name });

describe("the basis of an answer", () => {
  it("counts results, files and fully supported statements of a search", () => {
    expect(basisOf(answer({
      answer: {
        claims: [{ status: "VERIFIED" }, { status: "VERIFIED" }, { status: "PARTIALLY_SUPPORTED" }],
        queries: [{ evidence_sources: [source("a")] }],
      },
      result: { result_count: 6, evidence_sources: [source("a"), source("b")] },
    }))).toEqual({ results: 6, files: ["a", "b"], moreFiles: false, statements: 3, supported: 2 });
  });
  it("counts the lines that other records gave, and their files once", () => {
    const line = (...files: string[]) => ({ sources: files.map(source), source_count: files.length });
    expect(basisOf(answer({ records: { total: 3, for_asker: false, lines: [line("a", "b"), line("a"), line()] } })))
      .toEqual({ results: 3, files: ["a", "b"], moreFiles: false, statements: 0, supported: 0 });
    const cut = { ...line("a"), source_count: 40 };
    expect(basisOf(answer({ records: { total: 1, for_asker: false, lines: [cut] } }))?.moreFiles).toBe(true);
  });
  it("states nothing when nothing was searched, or when the lines are hidden from this officer", () => {
    expect(basisOf(answer({}))).toBeNull();
    expect(basisOf(answer({ records: { total: 9, for_asker: true, lines: [] } }))).toBeNull();
  });
});

const file = (values: Partial<Evidence>): Evidence => ({
  original_filename: "cdr_march.csv", relative_path: "Operator A\\cdr_march.csv", sha256: "9f86d081884c7d65", category: "CDR", processing_status: "PROCESSED", ...values,
}) as Evidence;

describe("the search in the files", () => {
  it("finds name, folder and SHA-256, in any order of the words", () => {
    for (const text of ["", "MARCH", "march operator", "9F86D0", "  "]) expect(matchesFile(file({}), text), text).toBe(true);
    for (const text of ["april", "march april"]) expect(matchesFile(file({}), text), text).toBe(false);
  });
});

describe("what needs attention", () => {
  it("is what an officer can still do something about", () => {
    const states = ["REGISTERED", "CONFIRMED", "NEEDS_OCR", "FAILED", "PROCESSED", "PROCESSING", "UNSUPPORTED"];
    expect(states.filter((processing_status) => needsAttention(file({ processing_status })))).toEqual(states.slice(0, 4));
    expect(needsAttention(file({ processing_status: "CONFIRMED", category: "OTHER" }))).toBe(false);
  });
});

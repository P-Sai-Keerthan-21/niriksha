// @vitest-environment node
// The test sidecar is only worth something if it answers like the real one, so every answer
// and every request here is checked against docs/api/openapi-current.json.
import { spawn, type ChildProcess } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { Gateway } from "../../src/main/gateway";
import { readReadyLine } from "../../src/main/sidecar";
import type { AppResponse } from "../../src/shared/ipc";
import type { Method } from "../../src/shared/routes";

interface Schema {
  $ref?: string;
  anyOf?: Schema[];
  type?: string;
  enum?: unknown[];
  items?: Schema;
  properties?: Record<string, Schema>;
  required?: string[];
  additionalProperties?: boolean | Schema;
}
interface Operation {
  requestBody?: { content: Record<string, { schema: Schema }> };
  responses: Record<string, { content?: Record<string, { schema: Schema }> }>;
}
const api = JSON.parse(readFileSync(path.resolve(import.meta.dirname, "../../../docs/api/openapi-current.json"), "utf8")) as {
  paths: Record<string, Record<string, Operation>>; components: { schemas: Record<string, Schema> };
};

/** The first difference, or null. Knows only what this document uses. */
function differs(schema: Schema, value: unknown, at = "$"): string | null {
  if (schema.$ref) return differs(api.components.schemas[schema.$ref.split("/").at(-1) ?? ""] ?? {}, value, at);
  if (schema.anyOf) {
    const all = schema.anyOf.map((one) => differs(one, value, at));
    return all.includes(null) ? null : (all[0] ?? null);
  }
  if (schema.enum && !schema.enum.includes(value)) return `${at}: ${JSON.stringify(value)} is not in the list`;
  switch (schema.type) {
    case "null": return value === null ? null : `${at}: not null`;
    case "string": return typeof value === "string" ? null : `${at}: no text (${JSON.stringify(value)})`;
    case "integer": return Number.isInteger(value) ? null : `${at}: no whole number (${JSON.stringify(value)})`;
    case "number": return typeof value === "number" ? null : `${at}: no number`;
    case "boolean": return typeof value === "boolean" ? null : `${at}: not true or false`;
    case "array":
      if (!Array.isArray(value)) return `${at}: no list`;
      return value.map((one, index) => differs(schema.items ?? {}, one, `${at}[${index}]`)).find((one) => one !== null) ?? null;
    case "object": {
      if (typeof value !== "object" || value === null || Array.isArray(value)) return `${at}: no object`;
      const given = value as Record<string, unknown>;
      const { properties, additionalProperties: more } = schema;
      for (const name of schema.required ?? []) if (!(name in given)) return `${at}.${name}: missing`;
      for (const [name, part] of Object.entries(given)) {
        const known = properties?.[name] ?? (typeof more === "object" ? more : undefined);
        if (!known && properties && more !== true) return `${at}.${name}: unknown`;
        const problem = known && differs(known, part, `${at}.${name}`);
        if (problem) return problem;
      }
      return null;
    }
    default: return null;
  }
}

function operation(method: string, target: string): Operation {
  const name = target.split("?")[0] ?? "";
  const found = Object.entries(api.paths)
    .filter(([own]) => new RegExp(`^${own.replace(/\{\w+\}/g, "[0-9a-f-]{36}")}$`).test(name))
    .map(([, methods]) => methods[method.toLowerCase()]).find((one) => one !== undefined);
  if (!found) throw new Error(`the backend has no ${method} ${target}`);
  return found;
}

let child: ChildProcess;
const gateway = new Gateway();

async function send(method: Method, target: string, body?: unknown): Promise<unknown> {
  const { requestBody, responses } = operation(method, target);
  const wanted = requestBody?.content["application/json"]?.schema;
  if (wanted) expect(differs(wanted, body), `request ${method} ${target}`).toBeNull();
  const answer: AppResponse = await gateway.handle({ method, path: target, body });
  if (!answer.ok) throw new Error(`${method} ${target}: ${answer.status} ${answer.code} ${answer.detail}`);
  const own = responses[String(answer.status)];
  expect(own, `status ${answer.status} of ${method} ${target}`).toBeDefined();
  const schema = own?.content?.["application/json"]?.schema;
  // The session token stays in the gateway, so the login has another shape here.
  if (schema && target !== "/auth/login") expect(differs(schema, answer.data), `${method} ${target}`).toBeNull();
  return answer.data;
}
const logIn = (username: string) => send("POST", "/auth/login", { username, password: "synthetic test password" });
const refusal = async (method: Method, target: string, body?: unknown) => {
  const answer = await gateway.handle({ method, path: target, body });
  return answer.ok ? null : [answer.status, answer.code];
};

beforeAll(async () => {
  const started = spawn(process.execPath, [path.resolve(import.meta.dirname, "../mock-sidecar.mjs")], { stdio: ["pipe", "pipe", "inherit"] });
  child = started;
  const line = await new Promise<string>((done) => started.stdout.once("data", (part: Buffer) => done(part.toString())));
  const endpoint = readReadyLine(line);
  if (!endpoint) throw new Error("no ready line");
  gateway.connect(endpoint);
});
afterAll(() => {
  child.stdin?.end();
});

describe("the test sidecar answers like the backend", () => {
  it("for an investigator", async () => {
    await logIn("kavitha.test");
    for (const target of ["/health", "/auth/session", "/overview", "/system/status", "/assistant/status", "/investigators"]) await send("GET", target);
    const cases = await send("GET", "/cases") as { id: string }[];
    const base = `/cases/${cases[0]?.id}`;
    for (const target of [
      "", "/history?limit=5&offset=0", "/assignments", "/evidence", "/imports", "/queries/import-quality", "/links", "/guidance", "/summary",
      "/legal", "/document-templates", "/documents", "/conversations?archived=false",
    ]) await send("GET", `${base}${target}`);
    const number = "+919000000101";
    await send("POST", `${base}/queries/number-summary`, { number });
    await send("POST", `${base}/queries/contacts?limit=50&offset=0`, { number });
    await send("POST", `${base}/queries/calls?limit=50&offset=0`, { number, daily_from: "22:00", daily_to: "05:00" });
    await send("POST", `${base}/queries/days?limit=50&offset=0&busiest_first=true`, {});
    await send("POST", `${base}/queries/shared-numbers?limit=50&offset=0`, {});
    await send("POST", `${base}/transactions`, { side: "DEBIT", limit: 50, offset: 0 });
    await send("POST", `${base}/profile`, { number });
    const { leads } = await send("POST", `${base}/indicators`, {
      types: ["NIGHT_ACTIVITY", "RAPID_CREDIT_DEBIT", "SHARED_IP"], rules: { min_night_calls: 3 },
    }) as { leads: { records: { record_type: string; record_id: string }[] }[] };
    const { events } = await send("POST", `${base}/timeline`, { kinds: ["CALL", "SMS", "SESSION", "PAYMENT"], limit: 100, offset: 0 }) as {
      events: { source: { record_type: string; record_id: string } }[];
    };
    for (const source of [...events.slice(0, 30).map((one) => one.source), ...leads.flatMap((one) => one.records)]) {
      await send("POST", `${base}/sources`, { record_type: source.record_type, record_ids: [source.record_id] });
    }

    const files = await send("GET", `${base}/evidence`) as { id: string; processing_status: string }[];
    const scan = `${base}/evidence/${files.find((one) => one.processing_status === "NEEDS_OCR")?.id}/ocr`;
    await send("GET", `${base}/activity`);
    await send("GET", scan);
    const read = await send("POST", scan) as { finished: boolean };
    await send("GET", `${scan}/picture?page=1`);
    await send("POST", `${scan}/stop`);
    const reviewed = await send("POST", `${scan}/review?page=1`, { corrections: [{ piece: 0, text: "SYNTHETIC" }] }) as { finished: boolean };
    expect([read.finished, reviewed.finished]).toEqual([false, true]);
    expect(await refusal("POST", `${scan}/review?page=1`, { corrections: [] })).toEqual([409, "conflict"]);
    expect(await refusal("POST", scan)).toEqual([409, "conflict"]);

    const conversation = await send("POST", `${base}/conversations`, {}) as { id: string };
    const outcomes: string[] = [];
    for (const question of [
      "Who called 90000 00101 most often?", "Only on 4 March", "Who is guilty?", "How much money left the bank account?", "What is the next step?",
      "Which numbers occur in more than one file?", "How complete are the imported call records?", "On which day were there the most calls?", "blah",
      "Show payments of at least Rs 50,000", "Summarise the case", "Generate notice to Airtel",
    ]) {
      const message = await send("POST", `${base}/conversations/${conversation.id}/questions`, { question, selected_record_ids: [], language: null }) as { response: { outcome: string } };
      expect(differs({ $ref: "#/components/schemas/AssistantAnswer" }, message.response), question).toBeNull();
      outcomes.push(message.response.outcome);
    }
    expect(outcomes).toEqual(["PARTLY_ANSWERED", "ANSWERED", "REFUSED", "REFUSED", "ANSWERED", "ANSWERED", "ANSWERED", "ANSWERED", "NOT_UNDERSTOOD", "ANSWERED", "ANSWERED", "OPENS_VIEW"]);
    await send("GET", `${base}/conversations/${conversation.id}/messages`);
    await send("PATCH", `${base}/conversations/${conversation.id}`, { archived: true });

    const document = await send("POST", `${base}/documents`, { template: "CASE_REPORT", language: "en", fields: {} }) as { id: string };
    await send("GET", `${base}/documents/${document.id}/preview`);
    await send("POST", `${base}/documents/${document.id}/review`);
    expect(await refusal("POST", `${base}/documents`, { template: "LETTER_BANK", language: "en", fields: {} })).toEqual([422, "missing_fields"]);
    expect(await refusal("GET", "/admin/users")).toEqual([403, "not_permitted"]);
  });

  it("for an administrator, who sees no case", async () => {
    await logIn("admin.test");
    for (const target of ["/admin/users", "/admin/audit?limit=50&offset=0", "/admin/audit/verify"]) await send("GET", target);
    await send("GET", "/admin/settings/assistant-model");
    await send("POST", "/admin/settings/assistant-model", { model_id: "large" });
    expect(await refusal("POST", "/admin/settings/assistant-model", { model_id: "absent" })).toEqual([409, "conflict"]);
    await send("POST", "/admin/settings/ocr-confidence", { percent: 90 });
    expect(await refusal("POST", "/admin/settings/ocr-confidence", { percent: 10 })).toEqual([409, "conflict"]);
    await send("POST", "/admin/audit/export");
    await send("POST", "/admin/anonymised-export");
    expect(await refusal("GET", "/cases")).toEqual([403, "not_permitted"]);
  });
});

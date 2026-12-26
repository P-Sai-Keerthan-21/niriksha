import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { matchRequest, ROUTES } from "../../src/shared/routes";

const ID = "0a1b2c3d-0000-4000-8000-00000000000a";

describe("the list of allowed requests", () => {
  it.each([
    ["GET", "/cases"],
    ["GET", `/cases/${ID}`],
    ["PATCH", `/cases/${ID}`],
    ["POST", `/cases/${ID}/queries/calls?limit=50&offset=0`],
    ["POST", `/cases/${ID}/queries/days?busiest_first=true&limit=50`],
    ["GET", `/cases/${ID}/conversations?archived=false`],
    ["GET", `/cases/${ID}/legal`],
    ["POST", `/cases/${ID}/documents/open-folder`],
    ["GET", "/admin/audit?limit=50&offset=0&action=LOGIN&outcome=DENIED"],
  ])("lets %s %s through", (method, target) => {
    expect(matchRequest(method, target)).toMatchObject({ method, path: target });
  });

  it.each([
    ["DELETE", `/cases/${ID}`],
    ["PUT", "/cases"],
    ["get", "/cases"],
    ["GET", "/openapi.json"],
    ["GET", "http://example.org/cases"],
    ["GET", "//example.org/cases"],
    ["GET", "/cases/../admin/users"],
    ["GET", `/cases/${ID}/../../admin/users`],
    ["GET", `/cases/${ID.toUpperCase()}`],
    ["GET", "/cases/1"],
    ["GET", "/cases\r\nX-Sidecar-Token: x"],
    ["GET", "/cases?limit=5"],
    ["GET", "/cases#x"],
    ["GET", `/cases/${ID}/history?limit=50&limit=60`],
    ["GET", `/cases/${ID}/history?limit=-1`],
    ["GET", `/cases/${ID}/history?limit=1 HTTP/1.1`],
    ["GET", `/cases/${ID}/history?__proto__=1`],
    ["GET", "/admin/audit?action=login"],
    ["GET", "/admin/audit?action=LOGIN%0AX"],
    ["GET", "/admin/audit?limit=1?offset=2"],
    ["GET", `/admin/audit?action=${"A".repeat(1200)}`],
    ["DELETE", `/cases/${ID}/documents/open-folder`],
    [undefined, "/cases"],
    ["GET", null],
    ["GET", ["/cases"]],
  ])("refuses %s %s", (method, target) => {
    expect(matchRequest(method, target)).toBeNull();
  });

  it("covers every route of the backend that a screen needs", () => {
    const file = path.resolve(import.meta.dirname, "../../../docs/api/openapi-current.json");
    const { paths } = JSON.parse(readFileSync(file, "utf8")) as { paths: Record<string, object> };
    // Replaced by POST /sources, and a check that only the assistant uses.
    const unused = ["/cases/{}/queries/record-sources", "/cases/{}/answers/verify"];
    const known = new Set(ROUTES.map((one) => `${one.method} ${one.path.replace(/\{id\}/g, "{}")}`));
    const missing = Object.entries(paths).flatMap(([name, methods]) => {
      const plain = name.replace(/\{\w+\}/g, "{}");
      return unused.includes(plain) ? []
        : Object.keys(methods).map((method) => `${method.toUpperCase()} ${plain}`)
          .filter((route) => !known.has(route));
    });
    expect(missing).toEqual([]);
  });
});

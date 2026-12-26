// @vitest-environment node
import http from "node:http";
import type { AddressInfo } from "node:net";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EngineState } from "../../src/shared/ipc";
import { hasDatabase, sidecarCommand } from "../../src/main/command";
import { Gateway } from "../../src/main/gateway";
import { CONTENT_POLICY, fileOf, isPageUrl } from "../../src/main/page";
import { readPreferences } from "../../src/main/preferences";
import { problemOfExit, readReadyLine, Sidecar } from "../../src/main/sidecar";

const TOKEN = "t".repeat(43);

describe("the ready line", () => {
  const good = { event: "ready", host: "127.0.0.1", port: 5000, token: TOKEN };
  it("is read", () => {
    expect(readReadyLine(JSON.stringify(good))).toEqual({ port: 5000, token: TOKEN });
  });
  it.each([
    "", "null", "ready", JSON.stringify({ ...good, host: "0.0.0.0" }), JSON.stringify({ ...good, port: 0 }),
    JSON.stringify({ ...good, port: "5000" }), JSON.stringify({ ...good, token: "a\r\nb".repeat(9) }),
    JSON.stringify({ ...good, event: "x" }),
  ])("is refused: %s", (line) => expect(readReadyLine(line)).toBeNull());

  it("each exit code has its own explanation", () => {
    expect([1, 2, 3, 4, 5, 77, null].map((code) => problemOfExit(code, false))).toEqual([
      "NOT_CLEAN", "NO_PIPE", "STARTUP_FAILED", "ALREADY_RUNNING", "NOT_SET_UP", "STARTUP_FAILED", "STARTUP_FAILED"]);
    expect(problemOfExit(3, true)).toBe("CRASHED");
  });
});

describe("a program that Windows refuses to start", () => {
  it("is explained instead of leaving the window waiting", () => {
    const states: EngineState[] = [];
    // spawn() throws at once for this name, as it does when Smart App Control blocks a file.
    const sidecar = new Sidecar({ program: "blocked\0.exe", args: [], cwd: ".", setup: [] }, () => true, (state) => states.push(state));
    sidecar.start();
    expect(states.at(-1)).toEqual({ state: "stopped", reason: "BLOCKED" });
  });
});

describe("the sidecar command", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("ignores the test switch in a build that can be packaged", () => {
    vi.stubGlobal("__DEV_BUILD__", false);
    vi.stubEnv("TN_DEV_SIDECAR", "C:/evil.mjs");
    const packaged = sidecarCommand(true, "C:/app/resources", "C:/app");
    expect(packaged.program).toBe(path.join("C:/app/resources", "backend", "tn-sidecar.exe"));
    expect(sidecarCommand(false, "", "C:/work/desktop").args).toEqual(["-m", "app.server"]);
    vi.unstubAllEnvs();
  });
});

describe("the page", () => {
  it("serves only its own files", () => {
    const root = path.resolve("dist/renderer");
    expect(fileOf(root, "app://tn-investigation/")?.file).toBe(path.join(root, "index.html"));
    for (const url of [
      "app://other/index.html", "file:///c:/x.html", "app://tn-investigation/%2e%2e%2fmain%2fmain.cjs",
      "app://tn-investigation/..%5c..%5cx.js", "app://tn-investigation/a.exe", "app://tn-investigation/%00.js",
    ]) expect(fileOf(root, url)).toBeNull();
  });
  it("trusts one origin", () => {
    expect(isPageUrl("app://tn-investigation/index.html")).toBe(true);
    expect(isPageUrl("app://tn-investigation.example.org/")).toBe(false);
  });
  it("has a policy without exceptions", () => {
    expect(CONTENT_POLICY).not.toMatch(/unsafe|https?:|data:|\*/);
  });
  it("reads only known preferences", () => {
    expect(readPreferences({ language: "xx", theme: "dark", more: 1 })).toEqual({ language: "en", theme: "dark" });
  });
});

describe("the gateway", () => {
  let server: http.Server;
  let seen: { headers: http.IncomingHttpHeaders; body: string; url?: string }[];
  let answer: { status: number; body: string };
  const gateway = new Gateway();

  beforeEach(async () => {
    seen = [];
    answer = { status: 200, body: "[]" };
    server = http.createServer((request, response) => {
      let body = "";
      request.on("data", (part: Buffer) => { body += part.toString(); });
      request.on("end", () => {
        seen.push({ headers: request.headers, body, url: request.url });
        response.writeHead(answer.status).end(answer.body);
      });
    });
    await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
    gateway.connect({ port: (server.address() as AddressInfo).port, token: TOKEN });
  });
  afterEach(() => server.close());

  const logIn = () => {
    answer.body = JSON.stringify({ session_token: "SECRET", session: { username: "a" } });
    return gateway.handle({ method: "POST", path: "/auth/login", body: { username: "a", password: "b" } });
  };

  it("adds both tokens and never hands them to the page", async () => {
    const login = await logIn();
    expect(login).toEqual({ ok: true, status: 200, data: { username: "a" } });
    expect(JSON.stringify(login)).not.toContain("SECRET");
    await gateway.handle({ method: "GET", path: "/cases" });
    expect(seen[0]?.headers.authorization).toBeUndefined();
    expect(seen[1]?.headers).toMatchObject({ "x-sidecar-token": TOKEN, authorization: "Bearer SECRET" });
  });

  it("sends nothing that is not on the list", async () => {
    expect(await gateway.handle({ method: "GET", path: "/openapi.json" })).toMatchObject({
      ok: false, code: "request_not_allowed" });
    expect(await gateway.handle(null)).toMatchObject({ code: "request_not_allowed" });
    expect(seen).toHaveLength(0);
  });

  it("ignores headers from the page", async () => {
    await gateway.handle({ method: "GET", path: "/cases", headers: { "X-Sidecar-Token": "x" } });
    expect(seen[0]?.headers["x-sidecar-token"]).toBe(TOKEN);
  });

  it("forgets the session at logout", async () => {
    await logIn();
    answer = { status: 204, body: "" };
    await gateway.handle({ method: "POST", path: "/auth/logout" });
    await gateway.handle({ method: "GET", path: "/cases" });
    expect(seen.at(-1)?.headers.authorization).toBeUndefined();
  });

  it("passes on refusals with their code", async () => {
    answer = { status: 423, body: JSON.stringify({ code: "session_locked", detail: "locked" }) };
    expect(await gateway.handle({ method: "GET", path: "/cases" })).toEqual({
      ok: false, status: 423, code: "session_locked", detail: "locked" });
    answer = { status: 200, body: "<html>" };
    expect(await gateway.handle({ method: "GET", path: "/cases" })).toMatchObject({ code: "bad_answer" });
  });

  it("says so if the engine is gone", async () => {
    gateway.disconnect();
    expect(await gateway.handle({ method: "GET", path: "/cases" })).toMatchObject({ code: "engine_unavailable" });
  });
});

describe("a computer without a database", () => {
  it("is recognised, and gets commands that PowerShell takes as they are", () => {
    expect(hasDatabase("C:/surely/not/there")).toBe(false);
    const program = "C:\\It's $here\\resources";
    const { setup } = sidecarCommand(true, program, "");
    expect(setup).toHaveLength(2);
    expect(setup[0]).toMatch(/^& 'C:.It''s \$here.resources.backend.tn-sidecar\.exe' --admin first-run$/);
    expect(setup[1]).toMatch(/ --admin create-admin$/);
  });
});

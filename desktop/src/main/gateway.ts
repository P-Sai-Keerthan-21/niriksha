/**
 * Passes the page's requests to the sidecar.
 *
 * The launch token and the session token stay in this object. The page never sees
 * either, and neither they nor any request body is written to a log.
 */

import http from "node:http";

import type { AppRequest, AppResponse } from "../shared/ipc";
import { matchRequest } from "../shared/routes";

export interface Endpoint {
  port: number;
  token: string;
}

const HOST = "127.0.0.1";
const MAX_BODY = 1024 * 1024;
const MAX_ANSWER = 64 * 1024 * 1024;

const refused = (status: number, code: string, detail: string): AppResponse => ({
  ok: false, status, code, detail,
});

interface RawAnswer {
  status: number;
  text: string;
}

export class Gateway {
  #endpoint: Endpoint | null = null;
  #session: string | null = null;

  connect(endpoint: Endpoint): void {
    this.#endpoint = endpoint;
    this.#session = null;
  }

  disconnect(): void {
    this.#endpoint = null;
    this.#session = null;
  }

  async handle(input: unknown): Promise<AppResponse> {
    const request = (typeof input === "object" && input !== null ? input : {}) as Partial<AppRequest>;
    const allowed = matchRequest(request.method, request.path);
    if (!allowed) return refused(0, "request_not_allowed", "this request is not on the list");
    const endpoint = this.#endpoint;
    if (!endpoint) return refused(0, "engine_unavailable", "the local engine is not running");

    let body: string | undefined;
    if (allowed.method !== "GET" && request.body !== undefined) {
      body = JSON.stringify(request.body);
      if (body === undefined || Buffer.byteLength(body) > MAX_BODY) {
        return refused(0, "request_not_allowed", "the request is too large");
      }
    }
    const headers: Record<string, string> = { "X-Sidecar-Token": endpoint.token };
    if (this.#session) headers.Authorization = `Bearer ${this.#session}`;
    if (body !== undefined) headers["Content-Type"] = "application/json";

    let answer: RawAnswer;
    try {
      answer = await send(endpoint.port, allowed.method, allowed.path, headers, body,
        allowed.limitSeconds * 1000);
    } catch (error) {
      return error instanceof TimedOut
        ? refused(0, "engine_timeout", "the local engine took too long")
        : refused(0, "engine_unavailable", "the local engine did not answer");
    }
    return this.#read(allowed.path, answer);
  }

  #read(path: string, answer: RawAnswer): AppResponse {
    let data: unknown = null;
    if (answer.text) {
      try {
        data = JSON.parse(answer.text);
      } catch {
        return refused(answer.status, "bad_answer", "the local engine gave an unreadable answer");
      }
    }
    if (answer.status >= 200 && answer.status < 300) {
      if (path === "/auth/login") return this.#logIn(answer.status, data);
      if (path === "/auth/logout") this.#session = null;
      return { ok: true, status: answer.status, data };
    }
    const problem = (typeof data === "object" && data !== null ? data : {}) as {
      code?: unknown;
      detail?: unknown;
    };
    const code = typeof problem.code === "string" ? problem.code : null;
    if (code === "not_logged_in") this.#session = null;
    return {
      ok: false, status: answer.status, code,
      detail: typeof problem.detail === "string" ? problem.detail : "",
    };
  }

  /** Keeps the session token here and passes on the rest. */
  #logIn(status: number, data: unknown): AppResponse {
    const login = data as { session_token?: unknown; session?: unknown } | null;
    if (typeof login?.session_token !== "string" || !login.session) {
      return refused(status, "bad_answer", "the local engine gave an unreadable answer");
    }
    this.#session = login.session_token;
    return { ok: true, status, data: login.session };
  }
}

class TimedOut extends Error {}

function send(
  port: number, method: string, path: string, headers: Record<string, string>,
  body: string | undefined, limit: number,
): Promise<RawAnswer> {
  return new Promise((resolve, reject) => {
    const request = http.request(
      {
        host: HOST, port, method, path, agent: false,
        headers: body === undefined
          ? headers
          : { ...headers, "Content-Length": String(Buffer.byteLength(body)) },
      },
      (response) => {
        const chunks: Buffer[] = [];
        let size = 0;
        response.on("data", (chunk: Buffer) => {
          size += chunk.length;
          if (size > MAX_ANSWER) request.destroy(new Error("answer too large"));
          else chunks.push(chunk);
        });
        response.on("end", () => {
          clearTimeout(timer);
          resolve({ status: response.statusCode ?? 0, text: Buffer.concat(chunks).toString("utf8") });
        });
        response.on("error", reject);
      },
    );
    const timer = setTimeout(() => request.destroy(new TimedOut()), limit);
    request.on("error", (error) => {
      clearTimeout(timer);
      reject(error);
    });
    request.end(body);
  });
}

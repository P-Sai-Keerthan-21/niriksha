/**
 * Starts and stops the Python sidecar. See backend/app/server.py for the protocol:
 * one JSON line on stdout when ready, stdin stays open, closing it asks for a
 * graceful shutdown.
 */

import { spawn, type ChildProcess, type ChildProcessWithoutNullStreams } from "node:child_process";

import type { EngineProblem, EngineState } from "../shared/ipc";
import type { Endpoint } from "./gateway";

export interface Command {
  program: string;
  args: string[];
  cwd: string;
  /** Typed once by the owner on a new computer. */
  setup: string[];
}

const READY_LIMIT = 120_000; // a first start of PostgreSQL can be slow
const STOP_LIMIT = 45_000; // the sidecar drains requests, then stops PostgreSQL
const MAX_LINE = 4096;

type Ending = EngineProblem | "NOT_SET_UP";

const EXIT_PROBLEMS: Record<number, Ending> = {
  1: "NOT_CLEAN", 2: "NO_PIPE", 3: "STARTUP_FAILED", 4: "ALREADY_RUNNING", 5: "NOT_SET_UP",
};

export function problemOfExit(code: number | null, wasReady: boolean): Ending {
  if (wasReady && code !== 1) return "CRASHED";
  return (code !== null && EXIT_PROBLEMS[code]) || "STARTUP_FAILED";
}

/** The endpoint if ``line`` is a proper ready message, otherwise null. */
export function readReadyLine(line: string): Endpoint | null {
  try {
    const message = JSON.parse(line) as Record<string, unknown>;
    const { event, host, port, token } = message;
    if (event !== "ready" || host !== "127.0.0.1") return null;
    if (typeof port !== "number" || !Number.isInteger(port) || port < 1 || port > 65535) return null;
    if (typeof token !== "string" || !/^[\w-]{20,200}$/.test(token)) return null;
    return { port, token };
  } catch {
    return null;
  }
}

export class Sidecar {
  #child: ChildProcess | null = null;
  #exited: Promise<void> = Promise.resolve();
  #state: EngineState = { state: "starting" };
  #stopping = false;
  readonly #command: Command;
  readonly #hasDatabase: () => boolean;
  readonly #onChange: (state: EngineState, endpoint: Endpoint | null) => void;

  constructor(
    command: Command, hasDatabase: () => boolean,
    onChange: (state: EngineState, endpoint: Endpoint | null) => void,
  ) {
    this.#command = command;
    this.#hasDatabase = hasDatabase;
    this.#onChange = onChange;
  }

  get state(): EngineState {
    return this.#state;
  }

  start(): void {
    if (this.#child) return;
    this.#stopping = false;
    this.#set({ state: "starting" }, null);
    const { program, args, cwd } = this.#command;
    let child: ChildProcessWithoutNullStreams;
    try {
      child = spawn(program, args, {
        cwd, stdio: ["pipe", "pipe", "pipe"], windowsHide: true, shell: false,
      });
    } catch { // Windows refuses the file, for example Smart App Control an unsigned one
      this.#set({ state: "stopped", reason: "BLOCKED" }, null);
      return;
    }
    this.#child = child;
    let ready = false;
    let settled = false;
    let line = "";

    const fail = (reason: Ending): void => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      this.#set(reason === "NOT_SET_UP" || (reason === "STARTUP_FAILED" && !this.#hasDatabase())
        ? { state: "stopped", reason: "NOT_SET_UP", commands: this.#command.setup }
        : { state: "stopped", reason }, null);
    };
    // Closing stdin, not kill(): that would leave PostgreSQL running.
    const timer = setTimeout(() => {
      fail("TIMED_OUT");
      child.stdin.end();
    }, READY_LIMIT);

    child.stdin.on("error", () => undefined); // the process ended first
    // Drained so that the pipe cannot fill up. Shown in development only.
    child.stderr.on("data", (chunk: Buffer) => {
      if (__DEV_BUILD__) process.stderr.write(chunk);
    });
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => {
      if (ready || settled) return;
      line += chunk;
      const end = line.indexOf("\n");
      if (end < 0 && line.length < MAX_LINE) return;
      const endpoint = end < 0 ? null : readReadyLine(line.slice(0, end));
      line = "";
      if (!endpoint) {
        fail("BAD_ANSWER");
        child.stdin.end();
        return;
      }
      ready = true;
      clearTimeout(timer);
      this.#set({ state: "ready" }, endpoint);
    });
    this.#exited = new Promise((resolve) => {
      child.on("error", () => {
        if (child.pid === undefined) {
          this.#child = null;
          fail("NOT_FOUND");
          resolve();
        }
      });
      child.on("exit", (code) => {
        this.#child = null;
        if (this.#stopping) {
          settled = true;
          clearTimeout(timer);
        } else {
          fail(problemOfExit(code, ready));
        }
        resolve();
      });
    });
  }

  /** Closes stdin and waits. True if the process ended in time. */
  async stop(limit = STOP_LIMIT): Promise<boolean> {
    const child = this.#child;
    if (!child) return true;
    this.#stopping = true;
    child.stdin?.end();
    let timer: NodeJS.Timeout | undefined;
    const late = new Promise<boolean>((resolve) => {
      timer = setTimeout(() => resolve(false), limit);
    });
    const ended = await Promise.race([this.#exited.then(() => true), late]);
    clearTimeout(timer);
    return ended;
  }

  async restart(): Promise<void> {
    this.#set({ state: "starting" }, null);
    if (await this.stop()) this.start();
    else this.#set({ state: "stopped", reason: "ALREADY_RUNNING" }, null);
  }

  #set(state: EngineState, endpoint: Endpoint | null): void {
    this.#state = state;
    this.#onChange(state, endpoint);
  }
}

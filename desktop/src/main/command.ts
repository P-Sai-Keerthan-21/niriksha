/** Which program is the sidecar: the packaged one, or the one in the source tree. */

import { existsSync } from "node:fs";
import path from "node:path";

import type { Command } from "./sidecar";

/** The first name of the product. The database with the cases lies there: never rename it. */
const DATA_FOLDER = "TN Investigation";

/** For PowerShell, where single quotes keep every character of a path. */
const setup = (program: string, args: string): string[] =>
  ["first-run", "create-admin"].map((one) => `& '${program.replaceAll("'", "''")}' ${args} ${one}`);

/**
 * Language, theme and the lock against a second window. The folder keeps the first name of the
 * product: Electron would take the new one, lose the settings, and allow two windows at once.
 */
export const profileFolder = (appData: string): string => path.join(appData, DATA_FOLDER);

/** The folder and the file that backend/app/db/paths.py asks for. */
export const hasDatabase = (localAppData = process.env.LOCALAPPDATA): boolean =>
  !localAppData || existsSync(path.join(localAppData, DATA_FOLDER, "pgdata", "PG_VERSION"));

export function sidecarCommand(packaged: boolean, resources: string, appPath: string): Command {
  if (__DEV_BUILD__ && process.env.TN_DEV_SIDECAR) {
    // Test builds only. In every other build this branch is removed by the compiler.
    const script = path.resolve(process.env.TN_DEV_SIDECAR);
    return {
      program: process.env.TN_DEV_NODE ?? "node", args: [script], cwd: path.dirname(script),
      setup: setup("tn-sidecar.exe", "--admin"),
    };
  }
  if (packaged) {
    // backend/ and pgsql/ must be neighbours: the sidecar looks for PostgreSQL beside its folder.
    const cwd = path.join(resources, "backend");
    const program = path.join(cwd, "tn-sidecar.exe");
    return { program, args: [], cwd, setup: setup(program, "--admin") };
  }
  const backend = path.resolve(appPath, "..", "backend");
  const program = path.join(backend, ".venv", "Scripts", "python.exe");
  const [first = "", second = ""] = setup(program, "-m app.db.admin");
  return {
    program, args: ["-m", "app.server"], cwd: backend,
    setup: [`cd '${backend.replaceAll("'", "''")}'`, first, second],
  };
}

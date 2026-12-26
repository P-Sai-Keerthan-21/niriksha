// Starts the application. "--mock": test build with the synthetic sidecar, no backend needed.
import { spawn } from "node:child_process";
import path from "node:path";

import electron from "electron";

const root = path.resolve(import.meta.dirname, "..");
const mock = process.argv.includes("--mock");
const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE;
if (mock) env.TN_DEV_SIDECAR = path.join(root, "tests", "mock-sidecar.mjs");
const main = path.join(root, mock ? "dist-dev" : "dist", "main", "main.cjs");
// The folder, not the file: app.getAppPath() must be desktop/.
const child = spawn(electron, mock ? [main] : [root], { cwd: root, env, stdio: "inherit" });
child.on("exit", (code) => process.exit(code ?? 0));

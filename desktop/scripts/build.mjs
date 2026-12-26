// Builds the main process, the preload script and the page. "--dev" builds the test version.
import { spawnSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const dev = process.argv.includes("--dev");
const vite = path.join(root, "node_modules", "vite", "bin", "vite.js");

for (const mode of ["main", "preload", "production"]) {
  const done = spawnSync(process.execPath, [vite, "build", "--mode", mode, "--logLevel", "warn"], {
    cwd: root, stdio: "inherit",
    env: { ...process.env, NODE_ENV: "production", TN_TARGET: dev ? "dev" : "release" },
  });
  if (done.status !== 0) process.exit(done.status ?? 1);
}

// The test sidecar and its switches must not exist in anything that can be packaged.
if (!dev) {
  const folder = path.join(root, "dist");
  for (const name of readdirSync(folder, { recursive: true })) {
    if (!/\.(?:cjs|js|html|css)$/.test(name)) continue;
    const text = readFileSync(path.join(folder, name), "utf8");
    if (/TN_DEV_|mock-sidecar|\+?919000000\d{3}/.test(text)) {
      console.error(`${name} contains test code or test data`);
      process.exit(1);
    }
    if (/\b(?:src|href)\s*=\s*["'](?:https?:)?\/\//.test(text) || /url\(\s*["']?https?:/.test(text)) {
      console.error(`${name} loads something from the network`);
      process.exit(1);
    }
  }
}
console.log(dev ? "Built dist-dev (tests only)." : "Built dist.");

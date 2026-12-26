/// <reference types="vitest/config" />
import path from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

/**
 * Three small bundles from one file: ``--mode main``, ``--mode preload`` and the page.
 * TN_TARGET=dev builds into dist-dev, with developer tools and the test sidecar switch.
 * Only dist is ever packaged.
 */
export default defineConfig(({ mode }) => {
  const dev = process.env.TN_TARGET === "dev";
  const out = path.resolve(import.meta.dirname, dev ? "dist-dev" : "dist");
  const define = { __DEV_BUILD__: JSON.stringify(dev) };

  if (mode === "main" || mode === "preload") {
    return {
      define,
      publicDir: false,
      ssr: { noExternal: true, external: ["electron"] },
      build: {
        ssr: `src/${mode}/${mode}.ts`,
        outDir: path.join(out, mode),
        emptyOutDir: true,
        target: "node24",
        minify: false,
        rolldownOptions: { output: { format: "cjs", entryFileNames: `${mode}.cjs` } },
      },
    };
  }
  return {
    root: "src/renderer",
    base: "/",
    define,
    plugins: [react(), tailwindcss()],
    build: {
      outDir: path.join(out, "renderer"),
      emptyOutDir: true,
      target: "chrome150",
      assetsInlineLimit: 0, // the content policy allows no data: URLs
      modulePreload: { polyfill: false },
      chunkSizeWarningLimit: 1200,
    },
    test: {
      root: import.meta.dirname,
      include: ["tests/unit/**/*.test.{ts,tsx}"],
      environment: "jsdom",
      setupFiles: ["tests/unit/setup.ts"],
      restoreMocks: true,
    },
  };
});

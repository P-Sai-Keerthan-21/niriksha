/** Language and theme, in a small file. Anything unexpected in it is ignored. */

import { readFile, writeFile } from "node:fs/promises";

import type { Preferences } from "../shared/ipc";

export function readPreferences(input: unknown): Preferences {
  const given = (typeof input === "object" && input !== null ? input : {}) as Partial<Preferences>;
  return {
    language: given.language === "ta" ? "ta" : "en",
    theme: given.theme === "dark" ? "dark" : "light",
  };
}

export async function loadPreferences(file: string): Promise<Preferences> {
  try {
    return readPreferences(JSON.parse(await readFile(file, "utf8")));
  } catch {
    return readPreferences(null);
  }
}

export async function savePreferences(file: string, input: unknown): Promise<void> {
  await writeFile(file, JSON.stringify(readPreferences(input)), "utf8");
}

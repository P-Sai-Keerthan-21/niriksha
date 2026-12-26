import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { profileFolder } from "../../src/main/command";
import { ORIGIN } from "../../src/main/page";
import { en } from "../../src/renderer/i18n/en";
import { ta } from "../../src/renderer/i18n/ta";

const root = path.resolve(import.meta.dirname, "..", "..");
const read = (name: string): string => readFileSync(path.join(root, name), "utf8");

const texts = (tree: object): string[] => Object.values(tree).flatMap((value: unknown) =>
  typeof value === "string" ? [value] : typeof value === "object" && value !== null ? texts(value) : []);

describe("the product identity", () => {
  it("is the same in the window, the package and the program", () => {
    const pack = JSON.parse(read("package.json")) as { name: string; productName: string };
    expect([pack.name, pack.productName]).toEqual(["niriksha-desktop", "NIRIKSHA"]);
    const builder = read("electron-builder.yml");
    expect(builder).toMatch(/^appId: in\.niriksha\.desktop$/m);
    expect(builder).toMatch(/^productName: NIRIKSHA$/m);
    expect(read("src/renderer/index.html")).toContain("<title>NIRIKSHA — Cybercrime Investigation</title>");
  });
  it("is written the same way in both languages, and is still called a prototype", () => {
    for (const t of [en, ta]) {
      expect(t.app.name).toBe("NIRIKSHA");
      expect(t.app.tagline).toBe("AI-Powered Cybercrime Investigation System");
      expect(t.status.assistant).toBe("NIRIKSHA AI Engine");
    }
    expect(en.app.force).toContain("not an official product");
    expect(texts(en).filter((text) => /\bassistant\b/i.test(text))).toEqual([]);
    expect(texts(ta).filter((text) => text.includes("உதவியாளர"))).toEqual([]);
  });
  it("does not move the settings of the program or its address", () => {
    expect(profileFolder("C:\\Users\\x\\AppData\\Roaming")).toBe(path.join("C:\\Users\\x\\AppData\\Roaming", "TN Investigation"));
    expect(ORIGIN).toBe("app://tn-investigation");
  });
});

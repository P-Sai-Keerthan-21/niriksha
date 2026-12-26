import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(path.join(import.meta.dirname, "../../src/renderer/styles.css"), "utf8");

/** In the order of the file: light, dark, and the frame (menu and status bar) that is the same in both. */
const themes = [...css.matchAll(/--page: #[\s\S]*?\}/g)].map(([block]) =>
  Object.fromEntries([...block.matchAll(/--([\w-]+): (#[\da-f]{6})/g)].map((one) => [one[1], one[2]])) as Record<string, string>);

const light = (hex: string): number => {
  const [red = 0, green = 0, blue = 0] = [1, 3, 5].map((at) => {
    const part = parseInt(hex.slice(at, at + 2), 16) / 255;
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
};

const ratio = (one: string, two: string): number => {
  const [low = 0, high = 0] = [light(one), light(two)].sort((a, b) => a - b);
  return (high + 0.05) / (low + 0.05);
};

const TEXT = [
  ...["ink", "muted", "accent"].flatMap((text) => ["page", "surface", "sunken", "accent-soft"].map((back) => [text, back])),
  ["on-accent", "accent"], ["on-accent", "accent-strong"], ["ok", "ok-soft"], ["warn", "warn-soft"], ["bad", "bad-soft"],
  ["warn", "accent-soft"], ["accent-strong", "accent-soft"], ["bad", "surface"], ["ink", "ok-soft"], ["ink", "warn-soft"], ["ink", "bad-soft"],
] as [string, string][];

describe("contrast (WCAG AA)", () => {
  it("finds a light theme, a dark theme and the frame", () => expect(themes).toHaveLength(3));
  it.each([["light", 0], ["dark", 1], ["frame", 2]] as const)("is enough in the %s theme", (_name, index) => {
    const theme = themes[index] ?? {};
    const of = (one: string, two: string): number => ratio(theme[one] ?? "", theme[two] ?? "");
    expect(TEXT.filter(([text, back]) => !(of(text, back) >= 4.5))).toEqual([]);
    expect(["page", "surface"].filter((back) => !(of("edge", back) >= 3))).toEqual([]);
  });
});

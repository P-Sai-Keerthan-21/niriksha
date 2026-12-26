/** Keys for moving around. None of them changes a case. */

export type Shortcut = { to: "general" | "case"; at: number } | { to: "lock" };

interface Keys { code: string; altKey: boolean; ctrlKey: boolean; shiftKey: boolean; metaKey: boolean }

/** By the place of the key, so it works with a Tamil keyboard layout. AltGr is Ctrl and Alt: not ours. */
export function shortcutOf(event: Keys): Shortcut | null {
  if (event.shiftKey || event.metaKey || event.altKey === event.ctrlKey) return null;
  if (event.ctrlKey && event.code === "KeyL") return { to: "lock" };
  const digit = /^Digit([1-9])$/.exec(event.code)?.[1];
  return digit ? { to: event.altKey ? "case" : "general", at: Number(digit) - 1 } : null;
}

export const generalKeys = (at: number): string => `Ctrl+${at + 1}`;
export const caseKeys = (at: number): string => `Alt+${at + 1}`;
export const LOCK_KEYS = "Ctrl+L";

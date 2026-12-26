import { plainDigits } from "./search";

/** "5,000.50" becomes 500050 paise. Empty: null. Not an amount: undefined. Integers only. */
export function parseRupees(text: string): number | null | undefined {
  const plain = plainDigits(text).replace(/[\s,₹]/g, "");
  if (!plain) return null;
  const found = /^(\d{1,12})(?:\.(\d{1,2}))?$/.exec(plain);
  return found ? Number(found[1]) * 100 + Number((found[2] ?? "").padEnd(2, "0")) : undefined;
}

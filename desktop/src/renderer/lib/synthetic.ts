/** Invented cases for tests and demonstrations carry this in their crime number. */
export const isSynthetic = (crimeNumber: string): boolean => /^SYN[\s-]/i.test(crimeNumber.trim());

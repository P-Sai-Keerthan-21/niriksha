/** Turns refusals and codes of the backend into plain words in the chosen language. */

import type { Dict } from "../i18n/en";
import { ApiError } from "./api";

type ConflictKey = keyof Dict["conflicts"];

/**
 * Many refusals share the code "conflict" (or "evidence_unavailable", "weak_password"); only
 * their English sentence tells them apart. Unknown sentences get the general text of the code.
 */
const DETAILS: [RegExp, ConflictKey][] = [
  [/^this folder holds the program's own files/, "ownFolder"],
  [/^choose a file on this computer/, "networkFile"],
  [/^this template is already stored/, "templateStored"],
  [/^this document is already reviewed/, "alreadyReviewed"],
  [/^no document has been created/, "noDocumentYet"],
  [/^there are no records to export/, "noRecords"],
  [/^the export was stopped/, "exportStopped"],
  [/could not be saved/, "notSaved"],
  [/^case is already/, "sameStatus"],
  [/^choose a folder on this computer/, "networkFolder"],
  [/^evidence folder must be an existing/, "folderMissing"],
  [/already has an evidence folder/, "folderSet"],
  [/^the case owner already has access/, "ownerHasAccess"],
  [/^cases can only be assigned/, "notInvestigator"],
  [/^this investigator is already assigned/, "alreadyAssigned"],
  [/^this investigator is not assigned/, "notAssigned"],
  [/^the folder is already being scanned/, "scanning"],
  [/cannot be confirmed$/, "cannotConfirm"],
  [/^the category cannot change/, "categoryFixed"],
  [/^a file with status .* cannot be imported$/, "cannotImport"],
  [/can be imported yet$/, "typeNotImportable"],
  [/^a file with exactly this content/, "sameContent"],
  [/^this file is being imported/, "fileBusy"],
  [/^choose the evidence folder for this case first/, "folderFirst"],
  [/^another operation, such as an import/, "recordBusy"],
  [/^use 3 to 64 letters/, "username"],
  [/^enter the user's name/, "displayName"],
  [/^this username is already in use/, "usernameTaken"],
  [/^you cannot deactivate your own/, "ownAccount"],
  [/^change your own password instead/, "ownPassword"],
  [/^no such user/, "noSuchUser"],
  [/^choose between 1 and 480 minutes/, "idleMinutes"],
  [/^the folder holds more than/, "tooManyFiles"],
  [/^the case folder is not available/, "folderGone"],
  [/^evidence file is missing/, "fileGone"],
  [/^evidence file is not inside/, "fileOutside"],
  [/^use 12 to 128 characters/, "passwordLength"],
  [/^do not include your username/, "passwordUsername"],
  [/^this password is too easy/, "passwordEasy"],
  [/^the new password must be different/, "passwordSame"],
  [/^this file does not wait for text|^this file is not a scan/, "notWaiting"],
  [/^text is being recognised in another/, "otherScan"],
  [/^choose between 50 and 100 percent/, "percent"],
  [/^this page was already compared/, "pageCompared"],
  [/^choose a model from the list/, "modelUnknown"],
  [/^this model is not downloaded/, "modelMissing"],
];

/** The text for a code, or undefined. Safe for codes such as "constructor". */
export function lookup(texts: Record<string, string>, code: string | null | undefined): string | undefined {
  return code && Object.hasOwn(texts, code) ? texts[code] : undefined;
}

export function describeError(error: unknown, t: Dict): string {
  if (!(error instanceof ApiError)) return t.unknownError;
  if (error.isMissingRoute) return t.states.unavailable;
  const detail = DETAILS.find(([pattern]) => pattern.test(error.detail));
  if (detail) return t.conflicts[detail[1]];
  // A file that cannot be read names its reason, in small letters.
  return lookup(t.errors, error.code) ?? lookup(t.imports.failures, error.code?.toUpperCase()) ?? t.unknownError;
}

/** Text for a code of a file, a line or an answer. Falls back to the backend's own sentence. */
export function describeCode(
  texts: Record<string, string>, code: string | null | undefined, t: Dict, own?: string,
): string {
  return lookup(texts, code) ?? (own || t.unknownCode(code ?? "-"));
}

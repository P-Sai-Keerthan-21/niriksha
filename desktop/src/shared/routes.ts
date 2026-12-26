/**
 * The only requests the page may make. The main process refuses everything else,
 * so a fault in the page cannot reach an unknown route.
 */

export type Method = "GET" | "POST" | "PATCH";

type QueryRule = "count" | "flag" | "code";

interface RouteRule {
  method: Method;
  path: string;
  query?: Record<string, QueryRule>;
  /** Seconds before the main process gives up. */
  limit?: number;
}

const PAGE = { limit: "count", offset: "count" } as const;
const QUICK = 70; // the backend stops a statement after 60 seconds
const QUESTION = 240;
const FILES = 60 * 60; // reading and hashing large files

const CASE = "/cases/{id}";
const EVIDENCE = `${CASE}/evidence/{id}`;

export const ROUTES: readonly RouteRule[] = [
  { method: "GET", path: "/health" },
  { method: "POST", path: "/auth/login" },
  { method: "GET", path: "/auth/session" },
  { method: "POST", path: "/auth/lock" },
  { method: "POST", path: "/auth/unlock" },
  { method: "POST", path: "/auth/logout" },
  { method: "POST", path: "/auth/password" },

  { method: "GET", path: "/admin/users" },
  { method: "POST", path: "/admin/users" },
  { method: "POST", path: "/admin/users/{id}/active" },
  { method: "POST", path: "/admin/users/{id}/password" },
  { method: "POST", path: "/admin/settings/idle-lock" },
  { method: "POST", path: "/admin/settings/ocr-confidence" },
  { method: "GET", path: "/admin/settings/assistant-model" },
  { method: "POST", path: "/admin/settings/assistant-model" },
  { method: "GET", path: "/admin/audit", query: { ...PAGE, action: "code", outcome: "code" } },
  { method: "POST", path: "/admin/audit/export", limit: FILES },
  { method: "GET", path: "/admin/audit/verify", limit: FILES },

  { method: "POST", path: "/admin/anonymised-export", limit: FILES },

  { method: "GET", path: "/investigators" },
  { method: "GET", path: "/overview" },
  { method: "GET", path: "/system/status" },
  { method: "POST", path: "/document-templates" },

  { method: "GET", path: "/cases" },
  { method: "POST", path: "/cases" },
  { method: "GET", path: CASE },
  { method: "PATCH", path: CASE },
  { method: "POST", path: `${CASE}/status` },
  { method: "GET", path: `${CASE}/history`, query: PAGE },
  { method: "GET", path: `${CASE}/assignments` },
  { method: "POST", path: `${CASE}/assignments` },
  { method: "POST", path: `${CASE}/assignments/{id}/revoke` },

  { method: "GET", path: `${CASE}/activity` },
  { method: "POST", path: `${CASE}/folder`, limit: FILES },
  { method: "POST", path: `${CASE}/scan`, limit: FILES },
  { method: "GET", path: `${CASE}/evidence` },
  { method: "POST", path: `${CASE}/evidence/confirm` },
  { method: "POST", path: `${EVIDENCE}/category` },
  { method: "POST", path: `${EVIDENCE}/verify`, limit: FILES },
  { method: "POST", path: `${EVIDENCE}/import`, limit: FILES },
  { method: "POST", path: `${EVIDENCE}/ocr`, limit: FILES },
  { method: "GET", path: `${EVIDENCE}/ocr` },
  { method: "POST", path: `${EVIDENCE}/ocr/stop` },
  { method: "GET", path: `${EVIDENCE}/ocr/picture`, query: { page: "count" } },
  { method: "POST", path: `${EVIDENCE}/ocr/review`, query: { page: "count" } },
  { method: "GET", path: `${CASE}/imports` },
  { method: "GET", path: `${CASE}/imports/{id}` },
  { method: "GET", path: `${CASE}/imports/{id}/rejects`, query: PAGE },
  { method: "GET", path: `${CASE}/imports/{id}/calls`, query: PAGE },

  { method: "POST", path: `${CASE}/queries/number-summary` },
  { method: "POST", path: `${CASE}/queries/contacts`, query: PAGE },
  { method: "POST", path: `${CASE}/queries/calls`, query: PAGE },
  { method: "POST", path: `${CASE}/queries/days`, query: { ...PAGE, busiest_first: "flag" } },
  { method: "POST", path: `${CASE}/queries/shared-numbers`, query: PAGE },
  { method: "GET", path: `${CASE}/queries/import-quality` },
  { method: "POST", path: `${CASE}/sources` },

  { method: "GET", path: "/assistant/status" },
  { method: "POST", path: "/assistant/prepare" },
  { method: "POST", path: `${CASE}/assistant/questions`, limit: QUESTION },
  { method: "POST", path: `${CASE}/assistant/cancel` },
  { method: "GET", path: `${CASE}/conversations`, query: { archived: "flag" } },
  { method: "POST", path: `${CASE}/conversations` },
  { method: "PATCH", path: `${CASE}/conversations/{id}` },
  { method: "GET", path: `${CASE}/conversations/{id}/messages` },
  { method: "POST", path: `${CASE}/conversations/{id}/questions`, limit: QUESTION },
  { method: "POST", path: `${CASE}/feedback` },

  { method: "POST", path: `${CASE}/profile` },
  { method: "GET", path: `${CASE}/links` },
  { method: "POST", path: `${CASE}/indicators` },
  { method: "POST", path: `${CASE}/timeline` },
  { method: "POST", path: `${CASE}/transactions` },
  { method: "GET", path: `${CASE}/guidance` },
  { method: "GET", path: `${CASE}/summary` },

  { method: "GET", path: `${CASE}/document-templates` },
  { method: "GET", path: `${CASE}/documents` },
  { method: "POST", path: `${CASE}/documents`, limit: QUESTION },
  { method: "GET", path: `${CASE}/documents/{id}/preview` },
  { method: "POST", path: `${CASE}/documents/{id}/review` },
  { method: "POST", path: `${CASE}/documents/open-folder` },
  { method: "GET", path: `${CASE}/legal` },
];

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const COMPILED = ROUTES.map((rule) => ({
  ...rule,
  pattern: new RegExp(`^${rule.path.split("{id}").join(UUID)}$`),
}));

const VALUES: Record<QueryRule, RegExp> = {
  count: /^\d{1,8}$/,
  flag: /^(?:true|false)$/,
  code: /^[A-Z][A-Z0-9_]{0,49}$/,
};

export interface AllowedRequest {
  method: Method;
  path: string;
  limitSeconds: number;
}

/** The request if it is on the list, otherwise null. */
export function matchRequest(method: unknown, path: unknown): AllowedRequest | null {
  if (typeof method !== "string" || typeof path !== "string" || path.length > 1000) return null;
  const [name = "", query, ...rest] = path.split("?");
  if (rest.length > 0) return null;
  const rule = COMPILED.find((one) => one.method === method && one.pattern.test(name));
  if (!rule || !queryAllowed(query, rule.query ?? {})) return null;
  return { method: rule.method, path, limitSeconds: rule.limit ?? QUICK };
}

function queryAllowed(query: string | undefined, rules: Record<string, QueryRule>): boolean {
  if (query === undefined) return true;
  // Only characters that URLSearchParams writes, so nothing can end the request line early.
  if (!/^[A-Za-z0-9_.*=&%+-]+$/.test(query)) return false;
  const seen = new Set<string>();
  for (const [name, value] of new URLSearchParams(query)) {
    const rule = Object.hasOwn(rules, name) ? rules[name] : undefined;
    if (!rule || seen.has(name) || !VALUES[rule].test(value)) return false;
    seen.add(name);
  }
  return true;
}

/** Serves the built page from ``app://tn-investigation`` and nothing else. */

import { readFile } from "node:fs/promises";
import path from "node:path";

export const SCHEME = "app";
/** The backend accepts this origin only. See APP_ORIGIN in backend/app/security.py. */
export const ORIGIN = "app://tn-investigation";
const HOST = "tn-investigation";

/** The page loads its own files and reaches nothing by itself: requests go over the bridge. */
export const CONTENT_POLICY = [
  "default-src 'none'", "script-src 'self'", "style-src 'self'", "font-src 'self'",
  "img-src 'self'", "connect-src 'none'", "object-src 'none'", "base-uri 'none'",
  "form-action 'none'", "frame-ancestors 'none'",
].join("; ");

const TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".woff": "font/woff",
  ".svg": "image/svg+xml", ".png": "image/png",
};

export function isPageUrl(url: string): boolean {
  return url === ORIGIN || url.startsWith(`${ORIGIN}/`);
}

/** The file for a URL of the page, or null if it is not one of ours. */
export function fileOf(root: string, url: string): { file: string; type: string } | null {
  let parsed: URL;
  let name: string;
  try {
    parsed = new URL(url);
    name = decodeURIComponent(parsed.pathname);
  } catch {
    return null;
  }
  if (parsed.protocol !== `${SCHEME}:` || parsed.host !== HOST || name.includes("\0")) return null;
  const file = path.resolve(root, `.${name === "/" ? "/index.html" : name}`);
  const inside = path.relative(root, file);
  const type = TYPES[path.extname(file)];
  if (!inside || inside.startsWith("..") || path.isAbsolute(inside) || !type) return null;
  return { file, type };
}

export async function servePage(root: string, request: Request): Promise<Response> {
  const found = request.method === "GET" ? fileOf(root, request.url) : null;
  if (!found) return new Response(null, { status: 404 });
  try {
    return new Response(new Uint8Array(await readFile(found.file)), {
      headers: {
        "Content-Type": found.type,
        "Content-Security-Policy": CONTENT_POLICY,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return new Response(null, { status: 404 });
  }
}

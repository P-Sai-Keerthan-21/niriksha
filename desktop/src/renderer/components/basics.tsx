/** Buttons, labels, messages and headings. */

import {
  CircleAlert, CircleCheck, CircleHelp, CircleX, Info, LoaderCircle, Search, TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

import { useApp } from "../app/context";
import { ApiError } from "../lib/api";
import { describeError } from "../lib/errors";
import type { Query } from "../lib/hooks";

type Look = "primary" | "plain" | "quiet" | "danger" | "link";

const LOOKS: Record<Look, string> = {
  primary: "bg-accent text-on-accent font-semibold hover:bg-accent-strong border border-transparent",
  plain: "bg-surface text-ink border border-edge hover:bg-sunken",
  quiet: "text-ink border border-transparent hover:bg-sunken",
  danger: "bg-bad text-surface font-semibold border border-transparent hover:opacity-90",
  link: "text-accent underline underline-offset-3 decoration-1 hover:text-accent-strong hover:decoration-2",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: Look;
  icon?: LucideIcon;
  busy?: boolean;
  small?: boolean;
}

export function Button({
  look = "plain", icon: Icon, busy = false, small = false, className = "", children, disabled, ...rest
}: ButtonProps) {
  const size = look === "link" ? "py-0.5 text-left" : `rounded-md ${children ? "px-3" : "px-1.5"} ${
    small ? "min-h-8 text-sm" : "min-h-9"}`;
  const Shown = busy ? LoaderCircle : Icon;
  return (
    <button
      type="button" disabled={disabled || busy} aria-busy={busy || undefined}
      className={`reacts inline-flex shrink-0 items-center justify-center gap-2 disabled:cursor-not-allowed
        disabled:opacity-55 ${size} ${LOOKS[look]} ${className}`}
      {...rest}
    >
      {Shown && <Shown size={16} aria-hidden className={`shrink-0 ${busy ? "animate-spin" : ""}`} />}
      {children}
    </button>
  );
}

export type Tone = "ok" | "warn" | "bad" | "info" | "neutral";

const BADGES: Record<Tone, string> = {
  ok: "bg-ok-soft text-ok", warn: "bg-warn-soft text-warn", bad: "bg-bad-soft text-bad",
  info: "bg-accent-soft text-accent-strong", neutral: "bg-sunken text-ink",
};
const TONE_ICONS: Record<Tone, LucideIcon> = {
  ok: CircleCheck, warn: TriangleAlert, bad: CircleX, info: Info, neutral: CircleHelp,
};

/** Always with an icon and a word, never a colour alone. */
export function Badge({ tone, icon, children }: { tone: Tone; icon?: LucideIcon; children: ReactNode }) {
  const Icon = icon ?? TONE_ICONS[tone];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-sm ${BADGES[tone]}`}>
      <Icon size={14} aria-hidden className="shrink-0" />
      {children}
    </span>
  );
}

export function Notice({ tone, title, children, action }: {
  tone: Exclude<Tone, "neutral">; title?: string; children?: ReactNode; action?: ReactNode;
}) {
  const Icon = tone === "bad" ? CircleAlert : TONE_ICONS[tone];
  return (
    <div
      role={tone === "bad" ? "alert" : "status"}
      className={`flex animate-appear items-start gap-2.5 rounded-md px-3 py-2.5 ${BADGES[tone]}`}
    >
      <Icon size={18} aria-hidden className="mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1 text-ink">
        {title && <p className="font-semibold">{title}</p>}
        {children}
      </div>
      {action}
    </div>
  );
}

export function ErrorNotice({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useApp();
  if (error === undefined || error === null) return null;
  if (error instanceof ApiError && error.isMissingRoute) return <Unavailable />;
  return (
    <Notice
      tone="bad"
      action={onRetry && <Button small onClick={onRetry}>{t.common.retry}</Button>}
    >
      {describeError(error, t)}
    </Notice>
  );
}

export function Unavailable() {
  const { t } = useApp();
  return (
    <Notice tone="info" title={t.states.unavailableTitle}>{t.states.unavailableHint}</Notice>
  );
}

export function Loading({ text }: { text?: string }) {
  const { t } = useApp();
  return (
    <p role="status" className="flex items-center gap-2.5 py-6 text-muted">
      <LoaderCircle size={18} aria-hidden className="animate-spin" />
      {text ?? t.states.loading}
    </p>
  );
}

export function Empty({ title, children, icon: Icon = Search, action }: {
  title: string; children?: ReactNode; icon?: LucideIcon; action?: ReactNode;
}) {
  return (
    <div className="flex animate-appear items-start gap-3.5 rounded-md border border-dashed border-edge px-5 py-6">
      <Icon size={22} aria-hidden className="mt-0.5 shrink-0 text-muted" />
      <div className="flex max-w-prose flex-col items-start gap-1">
        <p className="font-semibold">{title}</p>
        {children && <div className="text-muted">{children}</div>}
        {action && <div className="mt-2">{action}</div>}
      </div>
    </div>
  );
}

/** Loading, an error with a way to try again, or the data. */
export function Loaded<T>({ of, children }: { of: Query<T>; children: (data: T) => ReactNode }) {
  if (of.error !== undefined) return <ErrorNotice error={of.error} onRetry={of.reload} />;
  if (of.data === undefined) return of.loading ? <Loading /> : null;
  return (
    <div aria-busy={of.loading} className={`transition-opacity duration-150 ${of.loading ? "opacity-60" : ""}`}>
      {children(of.data)}
    </div>
  );
}

export function PageTitle({ children, hint, actions }: {
  children: ReactNode; hint?: ReactNode; actions?: ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold">{children}</h1>
        {hint && <p className="max-w-[75ch] text-muted">{hint}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({ title, hint, actions, children, flush = false }: {
  title?: ReactNode; hint?: ReactNode; actions?: ReactNode; children: ReactNode; flush?: boolean;
}) {
  return (
    <section className="rounded-md border border-line bg-surface">
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 pt-3 pb-2">
          <div>
            <h2 className="text-lg font-semibold">{title}</h2>
            {hint && <p className="text-sm text-muted">{hint}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? "" : `px-4 pb-4 ${title || actions ? "" : "pt-4"}`}>{children}</div>
    </section>
  );
}

/** Names and values side by side. Entries without a value are left out. */
export function Facts({ items, narrow = false }: {
  items: [string, ReactNode][]; narrow?: boolean;
}) {
  const shown = items.filter(([, value]) => value !== null && value !== undefined && value !== "");
  return (
    <dl className={`grid items-baseline gap-x-5 gap-y-1.5 ${narrow
      ? "grid-cols-[minmax(6rem,2fr)_3fr]" : "grid-cols-[fit-content(50%)_minmax(0,1fr)]"}`}
    >
      {shown.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-muted">{name}</dt>
          <dd className="min-w-0 break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Closed at first. The browser's own element, so it works with the keyboard. */
export function More({ label, children, open }: { label: ReactNode; children: ReactNode; open?: boolean }) {
  return (
    <details open={open} className="group">
      <summary className="inline-flex items-center gap-1.5 rounded py-1 text-accent hover:text-accent-strong">
        <span aria-hidden className="inline-block w-3 text-center transition-transform group-open:rotate-90">
          {"\u203a"}
        </span>
        <span className="underline decoration-1 underline-offset-3">{label}</span>
      </summary>
      <div className="pt-2">{children}</div>
    </details>
  );
}

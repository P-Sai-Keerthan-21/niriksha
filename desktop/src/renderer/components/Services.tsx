/** Backend, database and AI engine: the same words and signs in the bar, on the dashboard and in the settings. */

import { CircleCheck, CircleDashed, CircleX, LoaderCircle, TriangleAlert, type LucideIcon } from "lucide-react";
import { useMemo, type ReactNode } from "react";

import { ServicesContext, useApp, useServices } from "../app/context";
import type { Dict } from "../i18n/en";
import { describeCode, lookup } from "../lib/errors";
import { usePolling } from "../lib/hooks";
import { EVERY, servicesOf, whileLoading, type Light, type Services } from "../lib/services";
import type { AssistantStatus, SessionState } from "../../shared/types";
import { Badge } from "./basics";

const LOOK: Record<Light, [LucideIcon, string]> = {
  checking: [CircleDashed, "text-muted"], ok: [CircleCheck, "text-ok"], starting: [LoaderCircle, "text-accent animate-spin"],
  off: [TriangleAlert, "text-warn"], error: [CircleX, "text-bad"],
};

/** The only place that asks. These requests do not keep the session awake. */
export function ServicesProvider({ session, children }: { session: SessionState; children: ReactNode }) {
  const investigator = session.role === "IO";
  const health = usePolling<object>(session.locked ? null : "/health", EVERY);
  const assistant = usePolling<AssistantStatus>(investigator && !session.locked ? "/assistant/status" : null, whileLoading);
  const services = useMemo(() => servicesOf(health, assistant, investigator), [health, assistant, investigator]);
  return <ServicesContext value={services}>{children}</ServicesContext>;
}

/** Short words for the state of the AI engine. The settings show the full reason. */
export function aiText({ assistant, assistantError }: Services, t: Dict): string {
  if (!assistant) return assistantError === undefined ? t.status.states.checking : t.status.unknown;
  return lookup(t.status.assistantStates, assistant.state) ?? describeCode(t.assistantStates, assistant.state, t);
}

export function LightIcon({ light, size = 14 }: { light: Light; size?: number }) {
  const [Icon, look] = LOOK[light];
  return <Icon size={size} aria-hidden className={`shrink-0 ${look}`} />;
}

export function Item({ name, light, children }: { name: string; light: Light; children: ReactNode }) {
  return (
    <span className="flex items-center gap-1.5">
      <LightIcon light={light} />
      <span className="text-muted">{name}</span>
      <span>{children}</span>
    </span>
  );
}

/** One line for each service. */
export function ServiceList() {
  const { t } = useApp();
  const services = useServices();
  const { engine, database, ai, assistant } = services;
  const line = (name: string, light: Light, text: string, more?: ReactNode): ReactNode => (
    <li className="flex items-start gap-2.5 py-2 first:pt-0 last:pb-0">
      <span className="mt-1"><LightIcon light={light} size={16} /></span>
      <div className="min-w-0">
        <p><span className="text-muted">{name}: </span>{text}</p>
        {more}
      </div>
    </li>
  );
  return (
    <ul className="divide-y divide-line">
      {line(t.status.program, engine, t.status.states[engine])}
      {line(t.status.database, database, t.status.states[database])}
      {ai !== null && line(t.status.assistant, ai, aiText(services, t), assistant?.model && (
        <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <span>{assistant.model.display_name}</span>
          <span className="flex items-center gap-1.5">
            <span className="text-muted">{t.settings.comparison}:</span>
            <Badge tone={assistant.model.evaluated ? "ok" : "warn"}>{assistant.model.evaluated ? t.settings.evaluated : t.settings.notEvaluated}</Badge>
          </span>
        </p>
      ))}
    </ul>
  );
}

/** What works right now, and what is running. */

import { LoaderCircle } from "lucide-react";

import { aiText, Item } from "../components/Services";
import { useAllImports } from "../lib/imports";
import { useReadings } from "../lib/readings";
import { useApp, useServices, useShell } from "./context";

export function StatusBar() {
  const { t } = useApp();
  const { go } = useShell();
  const services = useServices();
  const { engine, database, ai, assistant } = services;
  const jobs = useAllImports();
  const waiting = jobs.filter((job) => job.state === "waiting").length;
  const importing = jobs.find((job) => job.state === "running");
  const [reading] = useReadings();
  const running = importing ?? reading;
  return (
    <footer
      aria-label={t.status.label}
      className="frame flex min-h-8 flex-wrap items-center gap-x-5 gap-y-0.5 border-t border-line bg-surface px-5 py-1 text-sm"
    >
      <Item name={t.status.program} light={engine}>{t.status.states[engine]}</Item>
      <Item name={t.status.database} light={database}>{t.status.states[database]}</Item>
      {ai !== null && (
        <Item name={t.status.assistant} light={ai}>
          {aiText(services, t)}
          {assistant?.model && assistant.state !== "MODEL_MISSING" && <span className="text-muted max-xl:hidden"> ({assistant.model.name})</span>}
        </Item>
      )}
      {running && (
        <button
          type="button" onClick={() => go({ screen: "case", caseId: running.caseId, at: { page: "evidence" } })}
          className="reacts ml-auto flex items-center gap-1.5 rounded text-accent underline underline-offset-3"
        >
          <LoaderCircle size={14} aria-hidden className="animate-spin" />{importing ? t.status.imports(waiting) : t.status.reading}
        </button>
      )}
    </footer>
  );
}

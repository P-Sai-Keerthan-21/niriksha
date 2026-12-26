import type { ReactNode } from "react";

import { useApp, useServices, useShell } from "../app/context";
import { Badge, Button, ErrorNotice, Facts, Loaded, Loading, PageTitle, Panel } from "../components/basics";
import { SelectField } from "../components/form";
import { ModelList } from "../components/ModelList";
import { ServiceList } from "../components/Services";
import { describeCode } from "../lib/errors";
import { formatBytes } from "../lib/format";
import { post } from "../lib/api";
import { useAction, useQuery } from "../lib/hooks";
import type { SystemStatus } from "../../shared/types";
import { PasswordForm } from "./Login";

export function SettingsScreen() {
  const { t, language, theme, setPreferences } = useApp();
  const { session } = useShell();
  const system = useQuery<SystemStatus>("GET", "/system/status");
  return (
    <div className="pb-6">
      <PageTitle>{t.settings.title}</PageTitle>
      <div className="grid items-start gap-4 @4xl:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-4">
          <Panel title={t.status.label} hint={t.status.live}><ServiceList /></Panel>
          <Panel title={t.settings.system}>
            <Loaded of={system}>
              {(data) => (
                <Facts
                  items={[
                    [t.settings.version, data.app_version],
                    [t.dashboard.database, data.database.state === "READY"
                      ? <Badge key="d" tone="ok">{t.settings.working}</Badge> : <Badge key="d" tone="bad">{data.database.state}</Badge>],
                    [t.settings.databaseVersion, `PostgreSQL ${data.database.version}`],
                    [t.settings.schemaVersion, data.database.schema_version],
                    [t.settings.used, formatBytes(data.storage.database_bytes)], [t.settings.free, formatBytes(data.storage.data_free_bytes)],
                    [t.settings.recognition, <span key="o" className="break-all">{data.ocr.engine}</span>],
                    [t.settings.recognitionLimit, `${data.ocr.min_confidence}%`],
                    [t.settings.encryption, (
                      <span key="e" className="flex flex-col items-start gap-1">
                        <Badge tone={data.disk_encryption === "ON" ? "ok" : "warn"}>{t.settings.encryptions[data.disk_encryption]}</Badge>
                        {data.disk_encryption === "OFF" && <span className="text-sm text-muted">{t.settings.encryptionHint}</span>}
                      </span>
                    )],
                    [t.settings.network, t.settings.networkText],
                  ]}
                />
              )}
            </Loaded>
          </Panel>
          <Panel title={t.dashboard.assistant} hint={t.settings.assistantHint}>
            {session.role === "ADMIN" ? <p className="text-muted">{t.settings.investigatorsOnly}</p> : <AssistantInfo />}
          </Panel>
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <Panel title={t.settings.display}>
            <div className="flex flex-wrap gap-4">
              <SelectField className="w-44" label={t.settings.language} value={language} onChange={(value) => setPreferences({ language: value })} options={[["en", "English"], ["ta", "தமிழ்"]]} />
              <SelectField className="w-44" label={t.settings.theme} value={theme} onChange={(value) => setPreferences({ theme: value })} options={[["light", t.settings.light], ["dark", t.settings.dark]]} />
            </div>
            <p className="mt-2 text-sm text-muted">{t.settings.caseDataNote}</p>
          </Panel>
          <Panel title={t.settings.password}><PasswordForm onDone={() => undefined} /></Panel>
        </div>
      </div>
    </div>
  );
}

function AssistantInfo() {
  const { t } = useApp();
  const { session } = useShell();
  const { assistant, assistantError } = useServices();
  const action = useAction();
  if (session.locked) return null; // behind the lock nothing is asked
  if (assistant === undefined) return assistantError === undefined ? <Loading /> : <ErrorNotice error={assistantError} />;
  const { state, model, models } = assistant;
  return (
    <div className="flex flex-col gap-4">
        <Facts
          items={[
            [t.evidence.status, <Badge key="s" tone={["READY", "NOT_LOADED", "LOADING"].includes(state) ? "ok" : "warn"}>{describeCode(t.assistantStates, state, t)}</Badge>],
            ...(model ? [
              [t.dashboard.model, `${model.display_name} (${model.name})`],
              [t.settings.comparison, model.evaluated
                ? <Badge key="e" tone="ok">{t.settings.evaluated}</Badge> : <Badge key="e" tone="warn">{t.settings.notEvaluated}</Badge>],
              [t.settings.modelDigest, <span key="h" className="font-mono text-sm break-all">{model.digest}</span>],
              [t.settings.promptVersion, model.prompt_version], [t.settings.configVersion, model.config_version],
            ] as [string, ReactNode][] : []),
          ]}
        />
        <ErrorNotice error={action.error} />
        {model && !["READY", "LOADING"].includes(state) && (
          <div>
            <Button busy={action.busy} onClick={() => void action.run(async () => { await post("/assistant/prepare"); })}>{t.settings.load}</Button>
            <p className="mt-1 text-sm text-muted">{t.settings.loadHint}</p>
          </div>
        )}
        <div>
          <h3 className="font-semibold">{t.settings.models}</h3>
          <p className="text-sm text-muted">{t.settings.modelsHint}</p>
          <ModelList models={models} />
        </div>
    </div>
  );
}

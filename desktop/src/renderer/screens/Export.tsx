import { Download } from "lucide-react";
import { useState } from "react";

import { useApp } from "../app/context";
import { Button, ErrorNotice, Facts, Notice, PageTitle, Panel } from "../components/basics";
import { post } from "../lib/api";
import { describeCode } from "../lib/errors";
import { fieldName } from "../lib/fields";
import { formatCount } from "../lib/format";
import { useAction } from "../lib/hooks";
import type { AnonymisedExport } from "../../shared/types";

export function ExportScreen() {
  const { t } = useApp();
  const [made, setMade] = useState<AnonymisedExport | null>(null);
  const action = useAction();
  const kind = (value: unknown): string =>
    typeof value === "string" ? describeCode(t.evidence.categories, value, t, value) : "";
  return (
    <div className="pb-6">
      <PageTitle hint={t.export.intro}>{t.export.title}</PageTitle>
      <div className="flex flex-col items-start gap-4">
        <Notice tone="info">{t.export.what}</Notice>
        <Button
          look="primary" icon={Download} busy={action.busy}
          onClick={() => void action.run(async () => {
            setMade(null);
            setMade(await post<AnonymisedExport>("/admin/anonymised-export"));
          })}
        >
          {t.export.submit}
        </Button>
        <ErrorNotice error={action.error} />
        {made && (
          <div className="flex w-full flex-col gap-4">
            <Notice tone="warn" title={t.export.check}>{t.export.checkHint}</Notice>
            <Panel title={t.export.file}>
              <Facts
                items={[
                  [t.audit.exportPath, <span key="p" className="break-all">{made.path}</span>],
                  [t.source.sha, <span key="h" className="font-mono text-sm break-all">{made.sha256}</span>],
                  ...Object.entries(made.records).map(([name, count]) => [kind(name), formatCount(count)] as [string, string]),
                ]}
              />
            </Panel>
            <Panel title={t.export.sample} hint={t.export.sampleHint}>
              <ul className="flex flex-col gap-4">
                {made.sample.map((record, index) => (
                  <li key={index} className="border-t border-line pt-3 text-sm first:border-0 first:pt-0">
                    <p className="mb-1.5 font-semibold">{kind(record.type)}</p>
                    <div className="grid gap-x-8 gap-y-1 @3xl:grid-cols-2">
                      {Object.entries(record).filter(([name, value]) => name !== "type" && value !== null).map(([name, value]) => (
                        <p key={name} className="flex gap-3">
                          <span className="w-44 shrink-0 text-muted">{fieldName(name, t)}</span>
                          {/* Exactly as in the file, so that the check is a real one. */}
                          <span className="min-w-0 break-all">{typeof value === "string" ? value : JSON.stringify(value)}</span>
                        </p>
                      ))}
                    </div>
                  </li>
                ))}
              </ul>
            </Panel>
          </div>
        )}
      </div>
    </div>
  );
}

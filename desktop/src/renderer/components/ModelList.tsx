/** The models that the program knows. Whether one is downloaded is checked by the engine. */

import type { ReactNode } from "react";

import { useApp } from "../app/context";
import type { ModelChoice } from "../../shared/types";
import { Badge } from "./basics";

export function ModelList({ models, action }: { models: ModelChoice[]; action?: (one: ModelChoice) => ReactNode }) {
  const { t } = useApp();
  return (
    <ul aria-label={t.settings.models} className="flex flex-col divide-y divide-line">
      {models.map((one) => (
        <li key={one.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-2.5">
          <div className="min-w-0">
            <p className="font-semibold">{one.display_name}</p>
            <p className="font-mono text-sm break-all text-muted">{one.tag}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {one.selected && <Badge tone="ok">{t.settings.inUse}</Badge>}
            <Badge tone={one.installed ? "neutral" : "warn"}>{one.installed ? t.settings.downloaded : t.settings.notDownloaded}</Badge>
            {!one.selected && action?.(one)}
          </div>
        </li>
      ))}
    </ul>
  );
}

import { FlaskConical, FolderClosed, FolderOpen } from "lucide-react";

import { useApp } from "../app/context";
import { describeCode } from "../lib/errors";
import { isSynthetic } from "../lib/synthetic";
import { Badge } from "./basics";

export function CaseStatus({ status }: { status: string }) {
  const { t } = useApp();
  const closed = status === "CLOSED";
  return (
    <Badge tone={closed ? "neutral" : "info"} icon={closed ? FolderClosed : FolderOpen}>
      {describeCode(t.cases.statuses, status, t, status)}
    </Badge>
  );
}

/** So that nobody takes an invented case for a real one, or the other way round. */
export function SyntheticMark({ crimeNumber }: { crimeNumber: string }) {
  const { t } = useApp();
  return isSynthetic(crimeNumber) ? <Badge tone="warn" icon={FlaskConical}>{t.cases.synthetic}</Badge> : null;
}

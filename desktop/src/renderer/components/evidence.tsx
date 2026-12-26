/** Numbers, original lines and limits of the evidence, the same everywhere. */

import { FileText, ScanText } from "lucide-react";

import { useApp, useCase, useShell, type SourceRef } from "../app/context";
import { describeCode } from "../lib/errors";
import { formatCount, phoneParts } from "../lib/format";
import type { Limitation, Reference } from "../../shared/types";
import { Button, More } from "./basics";

/** Copied, it is the exact number: the gaps are space, not characters. */
export function PhoneText({ value }: { value: string }) {
  return (
    <span className="whitespace-nowrap">
      {phoneParts(value).map((part, index) => (
        <span key={index} className={index > 0 ? "ml-1" : undefined}>{part}</span>
      ))}
    </span>
  );
}

/** A number that opens its profile. Service names such as "AD-BANK" stay text. */
export function Phone({ value }: { value: string }) {
  const { t } = useApp();
  const { goTo } = useCase();
  if (!/^\+?\d{3,15}$/.test(value)) return <span>{value}</span>;
  return (
    <Button look="link" title={t.numbers.submit} onClick={() => goTo({ page: "numbers", number: value })}>
      <PhoneText value={value} />
    </Button>
  );
}

type Line = SourceRef & Pick<Reference, "original_filename" | "source_row"> & {
  source_place?: string | null;
  ocr_confidence?: number | null;
};

const SHOWN = 3;

/** One chip per original line. All lines can be read one after the other in the panel. */
export function Sources({ lines, total, short = false }: {
  lines: Line[]; total?: number; short?: boolean;
}) {
  const { t } = useApp();
  const { openSource } = useShell();
  const rest = lines.length - SHOWN;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      {lines.slice(0, SHOWN).map((line, index) => {
        const scan = typeof line.ocr_confidence === "number";
        const chip = t.source.chip(line.original_filename, line.source_row);
        const label = scan ? `${chip}, ${t.ocr.fromScan(line.ocr_confidence ?? 0)}` : chip;
        const Icon = scan ? ScanText : FileText;
        return (
          <button
            key={line.record_id} type="button" title={t.source.open(label)} aria-label={t.source.open(label)}
            onClick={() => openSource(lines, index)}
            className="inline-flex min-h-7 max-w-96 items-center gap-1.5 rounded border border-line bg-surface
              px-2 text-left text-sm text-accent hover:border-accent hover:bg-accent-soft"
          >
            <Icon size={14} aria-hidden className="shrink-0" />
            {!short && <span className="min-w-0 break-words">{line.original_filename}</span>}
            <span className="whitespace-nowrap">
              {line.source_place && !short ? `${line.source_place}, ` : ""}{t.source.line(line.source_row)}
            </span>
          </button>
        );
      })}
      {rest > 0 && (
        <Button look="link" className="text-sm" onClick={() => openSource(lines, SHOWN)}>
          {t.common.more(rest)}
        </Button>
      )}
      {total !== undefined && total > lines.length && (
        <span className="text-sm text-muted">{t.leads.shown(lines.length, total)}</span>
      )}
    </span>
  );
}

export function limitationText(limit: Limitation, t: ReturnType<typeof useApp>["t"]): string {
  const text = describeCode(t.limitations, limit.code, t, limit.text);
  return limit.count ? `${text} (${formatCount(limit.count)})` : text;
}

export function Limitations({ items, open = true }: { items: Limitation[]; open?: boolean }) {
  const { t } = useApp();
  if (items.length === 0) return null;
  const list = (
    <ul className="list-disc space-y-1 pl-5 text-sm text-muted marker:text-edge">
      {items.map((one) => <li key={one.code} className="max-w-[80ch]">{limitationText(one, t)}</li>)}
    </ul>
  );
  if (!open) return <More label={`${t.search.limitations} (${items.length})`}>{list}</More>;
  return (
    <div>
      <h3 className="mb-1 text-sm font-semibold">{t.search.limitations}</h3>
      {list}
    </div>
  );
}

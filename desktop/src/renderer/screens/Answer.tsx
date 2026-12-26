/** One question and its answer: what was searched, what was checked, and where it stands. */

import { ArrowRight, CircleCheck, CircleHelp, CircleX, Search, TriangleAlert, UserRound, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { useApp, useCase } from "../app/context";
import type { SearchTab } from "../app/route";
import { Badge, Button, ErrorNotice, More, Notice, type Tone } from "../components/basics";
import { Limitations, Sources } from "../components/evidence";
import { Form, TextField } from "../components/form";
import { ResultTable, type Selection } from "../components/ResultTable";
import { en } from "../i18n/en";
import { ta } from "../i18n/ta";
import { post } from "../lib/api";
import { basisOf } from "../lib/basis";
import { describeCode, lookup } from "../lib/errors";
import { formatCount, formatMoment, readableDates } from "../lib/format";
import { useAction } from "../lib/hooks";
import { describeSearch, fromFilter, fromUnderstood, narrowed, type SearchForm } from "../lib/search";
import { readStatement } from "../lib/statement";
import { nameOfView, pageOfView } from "../lib/views";
import type {
  AssistantAnswer, CheckedClaim, ClaimStatus, Message, Rating, Reason, RecordAnswer, Uuid,
} from "../../shared/types";

const STATUS: Record<ClaimStatus, [Tone, LucideIcon]> = {
  VERIFIED: ["ok", CircleCheck], NOT_VERIFIABLE: ["neutral", CircleHelp],
  PARTIALLY_SUPPORTED: ["warn", TriangleAlert], UNSUPPORTED: ["bad", CircleX], INVALID_CITATION: ["bad", CircleX],
};
const FIRST_CLAIMS = 5;
const FIRST_LINES = 8;

export function MessageView({ message, last, selection, onAskAgain }: {
  message: Message; last: boolean; selection?: Selection | undefined; onAskAgain: (question: string) => void;
}) {
  const { t } = useApp();
  const { goTo } = useCase();
  const { response } = message;
  const { understood, answer, result } = response;
  const claims = answer?.claims ?? [];
  const form = understood ? fromUnderstood(understood, result?.filter) : null;
  const limitations = [...(answer?.missing_evidence ?? []), ...(answer?.limitations ?? result?.limitations ?? [])]
    .filter((one, index, all) => all.findIndex((other) => other.code === one.code) === index);
  const answered = response.outcome === "ANSWERED" || response.outcome === "PARTLY_ANSWERED";
  const { records, document } = response;
  const view = document ? t.ask.fillIn : nameOfView(response, t);
  return (
    <article className="overflow-hidden rounded-md border border-line bg-surface">
      <header className="flex items-start gap-3 border-b border-line bg-sunken px-4 py-2.5">
        <UserRound size={18} aria-hidden className="mt-1 shrink-0 text-muted" />
        <div className="min-w-0">
          <h2 className="font-semibold break-words whitespace-pre-wrap">{message.question}</h2>
          <p className="text-sm text-muted">{t.ask.askedBy(message.asked_by_name, formatMoment(message.asked_at, t))}</p>
        </div>
      </header>
      <div className="flex flex-col gap-4 px-4 py-3">
        {form && understood && <Understood answer={response} form={form} />}
        {message.evidence_replaced && <Notice tone="warn">{t.ask.replaced}</Notice>}
        {response.outcome === "PARTLY_ANSWERED" && <p className="font-semibold">{t.ask.outcomes.PARTLY_ANSWERED}</p>}
        {!answered && (
          <Declined
            answer={response} canAskAgain={last} onAskAgain={() => onAskAgain(message.question)}
            onForms={() => goTo({ page: "search" })}
          />
        )}
        {records && (records.lines.length > 0 || records.for_asker) && <Records answer={response} records={records} language={message.language} />}
        {view && response.opens && (
          <div className="flex flex-col items-start gap-1.5">
            {document && <p className="text-sm text-muted">{t.ask.fillInHint}</p>}
            <Button
              look={answered ? "plain" : "primary"} icon={ArrowRight}
              onClick={() => { if (response.opens) goTo(pageOfView(response.opens, response)); }}
            >
              {view}
            </Button>
          </div>
        )}
        {answered && claims.length > 0 && (
          <Claims claims={claims} form={form} caseId={response.case_id} language={message.language} />
        )}
        {response.notices.length > 0 && (
          <ul className="text-sm text-muted">
            {response.notices.map((one) => <li key={one.code}>{describeCode(t.answers, one.code, t, one.text)}</li>)}
          </ul>
        )}
        {result && result.results.length > 0 && (
          <More label={t.ask.table} open={claims.length === 0}>
            <div className="rounded-md border border-line">
              <ResultTable
                result={result} selection={selection}
                onShowCalls={(filter) => goTo({ page: "search", tab: "CALLS", form: fromFilter(filter) })}
              />
            </div>
            {result.has_more && understood && form && (
              <p className="mt-2 text-sm">
                <Button look="link" onClick={() => goTo({ page: "search", tab: tabOf(understood.tool), form })}>{t.ask.allInForm}</Button>
              </p>
            )}
          </More>
        )}
        <Limitations items={limitations} open={!answered} />
        <Feedback messageId={message.id} />
        <p className="text-sm text-muted">
          {answered && <>{t.ask.aid} </>}
          {t.ask.timing((Object.values(response.timing_ms).reduce((sum, one) => sum + one, 0) / 1000).toFixed(1))}
        </p>
      </div>
    </article>
  );
}

const FIRST_FILES = 3;

/** What the answer stands on, counted from what the engine sent. */
function BasisFacts({ answer }: { answer: AssistantAnswer }) {
  const { t } = useApp();
  const basis = basisOf(answer);
  if (!basis) return null;
  const { results, files, moreFiles, statements, supported } = basis;
  const rest = files.length - FIRST_FILES;
  const names = [...files.slice(0, FIRST_FILES), ...(rest > 0 ? [t.common.more(rest)] : []), ...(moreFiles ? [t.ask.basis.otherFiles] : [])];
  const facts: [string, string | false][] = [
    [t.ask.basis.results, formatCount(results)],
    [t.ask.basis.files, files.length > 0 && names.join(", ")],
    [t.ask.basis.statements, statements > 0 && t.ask.basis.supported(supported, statements)],
  ];
  return (
    <dl aria-label={t.ask.basis.title} className="mt-1.5 flex flex-wrap gap-x-6 gap-y-0.5 text-sm">
      {facts.map(([name, value]) => value && (
        <div key={name} className="flex min-w-0 flex-wrap gap-x-1.5">
          <dt className="text-muted">{name}:</dt><dd className="min-w-0 break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** From the other imported records: every line is written by the program and names its sources. */
function Records({ answer, records, language }: { answer: AssistantAnswer; records: RecordAnswer; language: "en" | "ta" }) {
  const { t } = useApp();
  const tamil = language === "ta";
  const [all, setAll] = useState(false);
  const shown = all ? records.lines : records.lines.slice(0, FIRST_LINES);
  const advisory = tamil ? records.advisory_ta : records.advisory_en;
  return (
    <div className="flex flex-col gap-3">
      <section aria-label={t.ask.searched} className="rounded-md bg-accent-soft px-3 py-2.5">
        <h3 className="flex items-center gap-1.5 text-sm text-accent-strong"><Search size={14} aria-hidden />{t.ask.searched}</h3>
        <p lang={language} className="font-semibold break-words">{readableDates(tamil ? records.searched_ta : records.searched_en, t)}</p>
        <BasisFacts answer={answer} />
      </section>
      {records.for_asker && <Notice tone="info">{t.ask.forAsker}</Notice>}
      {advisory && <Notice tone="warn"><span lang={language}>{advisory}</span></Notice>}
      <div>
        <ul className="divide-y divide-line border-y border-line">
          {shown.map((line, index) => (
            <li key={index} className="flex flex-col items-start gap-1.5 py-2.5">
              <p lang={language} className="max-w-[80ch] break-words whitespace-pre-line">{readableDates(tamil ? line.text_ta : line.text_en, t)}</p>
              {line.sources.length > 0 && <Sources lines={line.sources} total={line.source_count} />}
            </li>
          ))}
        </ul>
        {records.lines.length > FIRST_LINES && (
          <Button small look="quiet" className="mt-1" onClick={() => setAll(!all)}>
            {all ? t.common.fewer : t.common.more(records.lines.length - FIRST_LINES)}
          </Button>
        )}
        {records.total > records.lines.length && (
          <p className="mt-1 text-sm text-muted">{t.ask.foundOf(records.lines.length, records.total)}</p>
        )}
      </div>
    </div>
  );
}

/** Original lines have no form of their own: the calls come closest. */
const tabOf = (tool: string): SearchTab => (tool === "RECORD_SOURCES" ? "CALLS" : tool as SearchTab);

function Understood({ answer, form }: { answer: AssistantAnswer; form: SearchForm }) {
  const { t } = useApp();
  const { goTo } = useCase();
  const { understood, result } = answer;
  if (!understood) return null;
  const parts = (names: string[] | undefined): string =>
    (names ?? []).map((name) => lookup(t.ask.parts, name) ?? name).join(", ");
  const unchecked = parts(understood.unchecked);
  const carried = parts(understood.carried);
  const file = result?.evidence_sources.find((one) => one.evidence_id === form.evidenceId)?.original_filename;
  return (
    <section aria-label={t.ask.understood} className="rounded-md bg-accent-soft px-3 py-2.5">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-72">
          <h3 className="flex items-center gap-1.5 text-sm text-accent-strong"><Search size={14} aria-hidden />{t.ask.understood}</h3>
          <p className="font-semibold break-words">{describeSearch(t, understood.tool, form, file)}</p>
          {carried && <p className="mt-1 text-sm">{t.ask.carried(carried)}</p>}
          <BasisFacts answer={answer} />
        </div>
        {understood.tool !== "RECORD_SOURCES" && (
          <Button small onClick={() => goTo({ page: "search", tab: tabOf(understood.tool), form })}>{t.ask.correct}</Button>
        )}
      </div>
      {unchecked && (
        <p className="mt-2 flex items-start gap-2 text-sm font-semibold text-warn">
          <TriangleAlert size={16} aria-hidden className="mt-0.5 shrink-0" />{t.ask.unchecked(unchecked)}
        </p>
      )}
    </section>
  );
}

/** A refusal, a question back, or a pointer to another screen. None of them is an error. */
function Declined({ answer, canAskAgain, onAskAgain, onForms }: {
  answer: AssistantAnswer; canAskAgain: boolean; onAskAgain: () => void; onForms: () => void;
}) {
  const { t } = useApp();
  const { refusal, outcome, opens } = answer;
  const text = outcome === "OPENS_VIEW" ? t.ask.opensHint
    : refusal ? (lookup(t.answers, refusal.code) ?? t.notUnderstood) : t.notUnderstood;
  return (
    <div className="flex items-start gap-3">
      <CircleHelp size={20} aria-hidden className="mt-0.5 shrink-0 text-accent" />
      <div className="flex flex-col items-start gap-1">
        <p className="font-semibold">{describeCode(t.ask.outcomes, outcome, t)}</p>
        <p className="max-w-[75ch]">{text}</p>
        {outcome !== "OPENS_VIEW" && (
          <div className="mt-2 flex flex-wrap gap-2">
            {canAskAgain && <Button small onClick={onAskAgain}>{t.ask.askAgain}</Button>}
            {!opens && <Button small onClick={onForms}>{t.ask.useForms}</Button>}
          </div>
        )}
      </div>
    </div>
  );
}

function Claims({ claims, form, caseId, language }: {
  claims: CheckedClaim[]; form: SearchForm | null; caseId: Uuid; language: "en" | "ta";
}) {
  const { t } = useApp();
  const [all, setAll] = useState(false);
  const shown = all ? claims : claims.slice(0, FIRST_CLAIMS);
  return (
    <div>
      <ul className="divide-y divide-line border-y border-line">
        {shown.map((claim, index) => <Claim key={index} claim={claim} form={form} caseId={caseId} language={language} />)}
      </ul>
      {claims.length > FIRST_CLAIMS && (
        <Button small look="quiet" className="mt-1" onClick={() => setAll(!all)}>
          {all ? t.common.fewer : t.common.more(claims.length - FIRST_CLAIMS)}
        </Button>
      )}
    </div>
  );
}

function Claim({ claim, form, caseId, language }: {
  claim: CheckedClaim; form: SearchForm | null; caseId: Uuid; language: "en" | "ta";
}) {
  const { t } = useApp();
  const { label, value, full } = readStatement(claim, language, t);
  const [tone, icon] = STATUS[claim.status];
  const part = form ? narrowed(language === "ta" ? ta : en, claim.supporting_filter, form, value) : [];
  const lines = claim.citations.flatMap(({ source }) =>
    (source ? [{ ...source, record_type: "CDR" as const, case_id: caseId }] : []));
  const problems = claim.citations.flatMap((one) => one.problems);
  return (
    <li className="py-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p lang={language} className="min-w-0 flex-1 basis-72 break-words">
          {label && <span className="text-muted">{label.charAt(0).toUpperCase() + label.slice(1)}{part.length > 0 && ` ${part.join(", ")}`}: </span>}
          <strong className={label ? "text-lg" : "font-normal"}>{value}</strong>
        </p>
        <Badge tone={tone} icon={icon}>{describeCode(t.ask.statuses, claim.status, t)}</Badge>
      </div>
      {claim.status !== "VERIFIED" && <Reasons items={claim.explanation} />}
      {lines.length > 0 && <div className="mt-1.5"><Sources lines={lines} /></div>}
      <div className="text-sm">
        <More label={t.ask.exact}>
          <p lang={language} className="max-w-[80ch] break-words">{full}</p>
          <Reasons items={[...claim.explanation, ...problems]} />
        </More>
      </div>
    </li>
  );
}

function Reasons({ items }: { items: Reason[] }) {
  const { t } = useApp();
  const unique = items.filter((one, index) => items.findIndex((other) => other.code === one.code) === index);
  return (
    <ul className="mt-1 text-sm text-muted">
      {unique.map((one) => <li key={one.code}>{describeCode(t.answers, one.code, t, one.text)}</li>)}
    </ul>
  );
}

const RATINGS: Rating[] = ["HELPFUL", "INCORRECT", "INCOMPLETE", "NEEDS_REVIEW"];

function Feedback({ messageId }: { messageId: Uuid }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [rating, setRating] = useState<Rating | null>(null);
  const [comment, setComment] = useState("");
  const [saved, setSaved] = useState(false);
  const action = useAction();
  const send = (value: Rating, text: string): void => void action.run(async () => {
    await post(`/cases/${caseId}/feedback`, { message_id: messageId, rating: value, ...(text.trim() && { comment: text.trim() }) });
    setSaved(true);
  });
  if (saved) return <p role="status" className="text-sm">{t.ask.thanks}</p>;
  return (
    <div className="flex flex-col gap-2">
      <div role="group" aria-label={t.ask.feedback} className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-muted">{t.ask.feedback}</span>
        {RATINGS.map((one) => (
          <Button
            key={one} small aria-pressed={rating === one} className={rating === one ? "border-accent bg-accent-soft" : ""}
            onClick={() => {
              setRating(one);
              if (one === "HELPFUL") send(one, "");
            }}
          >
            {t.ask.ratings[one]}
          </Button>
        ))}
      </div>
      {rating && rating !== "HELPFUL" && (
        <Form onSubmit={() => send(rating, comment)} className="flex flex-wrap items-end gap-2">
          <TextField className="max-w-lg min-w-64 flex-1" label={t.ask.comment} value={comment} onChange={setComment} maxLength={1000} />
          <Button type="submit" busy={action.busy}>{t.ask.sendFeedback}</Button>
        </Form>
      )}
      <ErrorNotice error={action.error} />
    </div>
  );
}

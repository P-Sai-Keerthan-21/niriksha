/** The investigation workspace: a question, the search it became, and checked statements. */

import { Archive, ArchiveRestore, MessagesSquare, Pencil, Plus, Send, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useApp, useCase, useServices } from "../app/context";
import { Badge, Button, Empty, ErrorNotice, Loaded, Notice } from "../components/basics";
import { Dialog } from "../components/Dialog";
import { Form, SelectField, TextField } from "../components/form";
import { StepList, useActivity } from "../components/Progress";
import { ApiError, patch, post } from "../lib/api";
import { describeCode } from "../lib/errors";
import { formatMoment } from "../lib/format";
import { useAction, useKept, useQuery } from "../lib/hooks";
import type { Conversation, Message, Uuid } from "../../shared/types";
import { MessageView } from "./Answer";
import { Elapsed } from "./Evidence";

const USABLE = ["READY", "NOT_LOADED", "LOADING"];
/** The backend stores this title until the first question replaces it. */
const UNTITLED = "New conversation";

interface Pending {
  /** null: a new conversation that the engine has not created yet. */
  conversation: Uuid | null;
  question: string;
  since: number;
}

export function Ask() {
  const { t } = useApp();
  const { caseId, goTo } = useCase();
  const [chosen, setChosen] = useKept<Uuid | null>(`${caseId}-conversation`, null);
  const [archived, setArchived] = useState(false);
  const [listOpen, setListOpen] = useState(false);
  const list = useQuery<Conversation[]>("GET", `/cases/${caseId}/conversations?archived=${archived}`);
  const messages = useQuery<Message[]>("GET", chosen && `/cases/${caseId}/conversations/${chosen}/messages`);
  const { assistant } = useServices();
  const state = assistant?.state;
  const [question, setQuestion] = useKept(`${caseId}-question`, "");
  const [language, setLanguage] = useKept<"" | "en" | "ta">(`${caseId}-answer-language`, "");
  const [selected, setSelected] = useState<ReadonlySet<Uuid>>(new Set());
  const [pending, setPending] = useState<Pending | null>(null);
  const action = useAction();
  const typed = useRef(question);
  useEffect(() => { typed.current = question; }, [question]);
  const box = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);

  // Loading the model takes a while, so it starts when this screen opens.
  useEffect(() => void post("/assistant/prepare").catch(() => undefined), []);
  const count = messages.data?.length ?? 0;
  useEffect(() => {
    if (count > 0 || pending) end.current?.scrollIntoView({ block: "nearest" });
  }, [count, pending]);

  const ask = (text: string): void => {
    const plain = text.trim();
    if (!plain || pending) return;
    const since = Date.now();
    setPending({ conversation: chosen, question: plain, since });
    setQuestion("");
    void action.run(async () => {
      let id = chosen;
      if (!id) {
        id = (await post<Conversation>(`/cases/${caseId}/conversations`, {})).id;
        setChosen(id);
        setPending({ conversation: id, question: plain, since });
        list.reload();
      }
      await post<Message>(`/cases/${caseId}/conversations/${id}/questions`, {
        question: plain, selected_record_ids: [...selected].slice(0, 20), language: language || null,
      });
      setSelected(new Set());
    }).then((worked) => {
      setPending(null);
      if (!worked && !typed.current.trim()) setQuestion(plain);
      messages.reload();
      list.reload();
    });
  };
  const open = (id: Uuid | null): void => {
    setChosen(id);
    setSelected(new Set());
    setListOpen(false);
    action.clear();
    if (!id) box.current?.focus();
  };

  const waitingHere = pending !== null && pending.conversation === chosen;
  const usable = !state || USABLE.includes(state);
  // Questions about payments, leads and so on are answered without the model.
  const canAsk = state !== "NOT_CONFIGURED";
  const failed = action.error;
  const aiFailed = failed instanceof ApiError && failed.code?.startsWith("ai_") === true;
  const own = list.data?.find((one) => one.id === chosen);
  return (
    <div className="grid gap-5 pb-2 @5xl:grid-cols-[15rem_minmax(0,1fr)]">
      <h1 className="sr-only">{t.ask.title}</h1>
      <div className="flex items-center gap-2 @5xl:hidden">
        <Button icon={MessagesSquare} aria-expanded={listOpen} onClick={() => setListOpen(!listOpen)}>{t.ask.conversations}</Button>
        <Button icon={Plus} onClick={() => open(null)}>{t.ask.newConversation}</Button>
      </div>
      <aside aria-label={t.ask.conversations} className={`${listOpen ? "" : "hidden"} @5xl:block`}>
        <Button icon={Plus} className="mb-3 w-full max-@5xl:hidden" onClick={() => open(null)}>{t.ask.newConversation}</Button>
        <Loaded of={list}>
          {(data) => data.length === 0
            ? <p className="px-2 text-sm text-muted">{archived ? t.ask.noArchived : t.ask.noConversations}</p>
            : (
              <ul className="flex flex-col gap-0.5">
                {data.map((one) => (
                  <li key={one.id}>
                    <button
                      type="button" onClick={() => open(one.id)} aria-current={one.id === chosen ? "true" : undefined}
                      className={`reacts w-full rounded-md px-2.5 py-1.5 text-left text-sm ${one.id === chosen
                        ? "bg-accent-soft text-accent-strong" : "hover:bg-sunken"}`}
                    >
                      <span className="line-clamp-2">{titleOf(one, t.ask.newConversation)}</span>
                      <span className="text-muted">{pending?.conversation === one.id ? t.ask.inProgress
                        : `${t.ask.messages(one.message_count)}, ${formatMoment(one.last_message_at ?? one.created_at, t)}`}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </Loaded>
        <Button look="link" className="mt-3 px-2.5 text-sm" onClick={() => setArchived(!archived)}>
          {archived ? t.ask.active : t.ask.archived}
        </Button>
      </aside>

      <div className="flex min-w-0 flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <p className="min-w-0 text-lg font-semibold">{own ? titleOf(own, t.ask.newConversation) : t.ask.newConversation}</p>
          {own && <Manage key={own.id} one={own} onChanged={(gone) => { list.reload(); if (gone) open(null); }} />}
        </div>
        {!usable && (
          <Notice
            tone="warn" title={t.ask.unavailable}
            action={<Button small onClick={() => goTo({ page: "search" })}>{t.ask.useForms}</Button>}
          >
            <p>{describeCode(t.assistantStates, state, t)}. {state === "NOT_CONFIGURED" ? t.ask.unavailableHint : t.ask.withoutModel}</p>
          </Notice>
        )}
        {chosen ? (
          <Loaded of={messages}>
            {(data) => (
              <ol className="flex flex-col gap-6">
                {data.map((message, index) => (
                  <li key={message.id}>
                    <MessageView
                      message={message} last={index === data.length - 1 && !waitingHere}
                      selection={index === data.length - 1 && !pending ? { ids: selected, onChange: setSelected } : undefined}
                      onAskAgain={(text) => { setQuestion(text); box.current?.focus(); }}
                    />
                  </li>
                ))}
              </ol>
            )}
          </Loaded>
        ) : !waitingHere && <Welcome usable={canAsk && !pending} onAsk={ask} />}
        {waitingHere && <Working pending={pending} loading={state === "NOT_LOADED" || state === "LOADING"} />}
        {failed !== undefined && (failed instanceof ApiError && failed.code === "ai_cancelled" ? <Notice tone="info">{t.ask.stopped}</Notice> : (
          <div className="flex flex-col items-start gap-2">
            <ErrorNotice error={failed} />
            {aiFailed && <Button onClick={() => goTo({ page: "search" })}>{t.ask.useForms}</Button>}
          </div>
        ))}
        <div ref={end} />
        <div className="sticky -bottom-4 -mx-1 border-t border-line bg-page px-1 pt-3 pb-3">
          {selected.size > 0 && (
            <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
              <span>{t.ask.selected(selected.size)}</span>
              <Button small onClick={() => ask(t.ask.askLines)}>{t.ask.askLinesShort}</Button>
              <Button small look="quiet" onClick={() => setSelected(new Set())}>{t.ask.clearSelection}</Button>
            </div>
          )}
          <Form onSubmit={() => ask(question)} label={t.ask.title} className="flex flex-wrap items-end gap-3">
            <div className="min-w-64 flex-1">
              <label htmlFor="question" className="text-sm font-semibold">{t.ask.label}</label>
              <textarea
                id="question" ref={box} rows={1} value={question} maxLength={1000} spellCheck={false}
                placeholder={t.ask.placeholder} aria-describedby="question-hint" className="control mt-1 block field-sizing-content max-h-40 resize-none"
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
                  event.preventDefault();
                  ask(question);
                }}
              />
            </div>
            <SelectField
              className="w-60" label={t.ask.language} value={language} onChange={setLanguage}
              options={[["", t.ask.sameLanguage], ["en", t.ask.english], ["ta", t.ask.tamil]]}
            />
            <Button look="primary" type="submit" icon={Send} busy={pending !== null} disabled={!question.trim() || !canAsk}>{t.ask.submit}</Button>
          </Form>
          <p id="question-hint" className="mt-1 text-sm text-muted"><span className="short:hidden">{t.ask.enterHint}</span> {assistant?.model && usable && t.ask.answersWith(assistant.model.display_name)} {canAsk && usable && !assistant?.model?.evaluated && t.ask.notEvaluated}</p>
        </div>
      </div>
    </div>
  );
}

const titleOf = (one: Conversation, untitled: string): string =>
  one.title === UNTITLED ? untitled : one.title;

function Welcome({ usable, onAsk }: { usable: boolean; onAsk: (question: string) => void }) {
  const { t } = useApp();
  return (
    <div className="flex flex-col gap-4">
      <Empty title={t.ask.welcome} icon={MessagesSquare}>{t.ask.welcomeHint}</Empty>
      <div>
        <h2 className="mb-2 font-semibold">{t.ask.suggestions}</h2>
        <ul className="flex flex-wrap items-start gap-2">
          {t.ask.suggested.map((one) => (
            <li key={one}><Button disabled={!usable} className="text-left" onClick={() => onAsk(one)}>{one}</Button></li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Working({ pending, loading }: { pending: Pending; loading: boolean }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const activity = useActivity(caseId, "QUESTION", true);
  const stop = useAction();
  const [stopped, setStopped] = useState(false);
  /** Whether the engine has begun with the question. Before that it has nothing to stop. */
  const begun = useRef(false);
  const shown = useRef(true);
  useEffect(() => { begun.current = activity !== undefined; }, [activity]);
  useEffect(() => {
    shown.current = true;
    return () => { shown.current = false; };
  }, []);
  /** The wish is shown at once, and sent as soon as the engine can follow it. */
  const wishStop = (): void => {
    setStopped(true);
    void stop.run(async () => {
      while (!begun.current && shown.current) await new Promise((wake) => { setTimeout(wake, 100); });
      if (shown.current) await post(`/cases/${caseId}/assistant/cancel`);
    }).then((worked) => { if (!worked) setStopped(false); });
  };
  return (
    <div className="animate-appear rounded-md border border-line bg-surface px-4 py-3">
      <p className="font-semibold break-words">{pending.question}</p>
      <div className="flex flex-wrap items-center gap-x-4 py-1.5 text-muted">
        <p role="status">{stopped ? t.ask.stopping : t.ask.working}</p><Elapsed since={pending.since} />
        <Button
          small icon={Square} className="ml-auto" busy={stopped} onClick={wishStop}
        >
          {t.ask.stop}
        </Button>
      </div>
      <ErrorNotice error={stop.error} />
      <StepList activity={activity} />
      {loading && <p className="mt-2 text-sm">{t.ask.slowHint}</p>}
    </div>
  );
}

function Manage({ one, onChanged }: { one: Conversation; onChanged: (gone: boolean) => void }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [renaming, setRenaming] = useState(false);
  const [title, setTitle] = useState(one.title === UNTITLED ? "" : one.title);
  const action = useAction();
  const change = (values: object, gone: boolean): void => void action.run(async () => {
    await patch(`/cases/${caseId}/conversations/${one.id}`, values);
    setRenaming(false);
    onChanged(gone);
  });
  const rename = (): void => { if (title.trim()) change({ title: title.trim() }, false); };
  return (
    <div className="flex flex-wrap items-center gap-2">
      {one.archived_at && <Badge tone="neutral" icon={Archive}>{t.ask.isArchived}</Badge>}
      <Button small look="quiet" icon={Pencil} onClick={() => setRenaming(true)}>{t.ask.rename}</Button>
      <Button
        small look="quiet" icon={one.archived_at ? ArchiveRestore : Archive} busy={action.busy}
        onClick={() => change({ archived: !one.archived_at }, true)}
      >
        {one.archived_at ? t.ask.restore : t.ask.archive}
      </Button>
      {!renaming && <ErrorNotice error={action.error} />}
      {renaming && (
        <Dialog
          title={t.ask.renameTitle} onClose={() => setRenaming(false)}
          footer={(
            <>
              <Button onClick={() => setRenaming(false)}>{t.common.cancel}</Button>
              <Button look="primary" busy={action.busy} disabled={!title.trim()} onClick={rename}>{t.common.save}</Button>
            </>
          )}
        >
          <Form onSubmit={rename} className="flex flex-col gap-3">
            <ErrorNotice error={action.error} />
            <TextField label={t.ask.name} value={title} onChange={setTitle} maxLength={120} autoFocus />
          </Form>
        </Dialog>
      )}
    </div>
  );
}

/** Text of a scanned file: start it, watch it, and compare doubtful parts with the picture. */

import { ChevronLeft, ChevronRight, Play, Square, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useApp, useCase } from "../app/context";
import { Badge, Button, ErrorNotice, Loaded, Notice } from "../components/basics";
import { Confirm, Dialog, useDiscard } from "../components/Dialog";
import { CheckField } from "../components/form";
import { useActivity, WorkProgress } from "../components/Progress";
import { post } from "../lib/api";
import { useAction, useQuery } from "../lib/hooks";
import { readScan, useReadings } from "../lib/readings";
import type { Evidence, OcrPage, OcrPiece, OcrView, Uuid } from "../../shared/types";

type Edits = Readonly<Record<number, Readonly<Record<number, string>>>>;
const without = <T,>(all: Readonly<Record<number, T>>, key: number): Record<number, T> =>
  Object.fromEntries(Object.entries(all).filter(([own]) => Number(own) !== key));
const isOpen = (page: OcrPage): boolean => page.needs_review && !page.reviewed_at;

export function RecogniseDialog({ one, onClose, onFinished }: {
  one: Evidence; onClose: () => void; onFinished: () => void;
}) {
  const { t } = useApp();
  const { caseId } = useCase();
  const path = `/cases/${caseId}/evidence/${one.id}/ocr`;
  const [stopping, setStopping] = useState(false);
  const [answered, setAnswered] = useState<OcrView | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  // Kept here, by page and piece, so that turning a page or reading on loses nothing.
  const [edits, setEdits] = useState<Edits>({});
  const view = useQuery<OcrView>("GET", path, undefined, true);
  const data = answered ?? view.data;
  const action = useAction();
  const started = useReadings().some((own) => own.evidenceId === one.id);
  const activity = useActivity(caseId, "OCR", started || data?.finished === false, one.id);
  const running = started || action.busy || activity !== undefined;
  const was = useRef(running);
  const reload = view.reload;
  useEffect(() => {
    if (was.current && !running) {
      setAnswered(null);
      reload();
    }
    was.current = running;
  }, [running, reload]);
  const [close, question] = useDiscard(Object.values(edits).some((own) => Object.keys(own).length > 0), onClose);

  const run = (): void => {
    setStopping(false);
    void action.run(async () => {
      const next = await readScan(caseId, one);
      setAnswered(next);
      if (next.finished) onFinished();
    });
  };
  const saved = (page: number, next: OcrView): void => {
    setAnswered(next);
    setEdits((all) => without(all, page));
    const open = next.pages.find((other) => other.page > page && isOpen(other)) ?? next.pages.find(isOpen);
    setChosen(open?.page ?? page);
    if (next.finished) onFinished();
  };

  const settled = data?.pages.filter((page) => page.status === "READ" || page.reviewed_at).length ?? 0;
  const unread = data !== undefined && (data.page_count === null || settled < data.page_count);
  const onlyFailed = data !== undefined && data.pages.length === data.page_count;
  const page = data && (data.pages.find((other) => other.page === chosen) ?? data.pages.find(isOpen) ?? data.pages[0]);
  return (
    <Dialog
      size="full" title={t.ocr.title(one.original_filename)} onClose={close}
      footer={running ? (
        <Button
          icon={Square} busy={stopping}
          onClick={() => { setStopping(true); void post(`${path}/stop`).catch(() => setStopping(false)); }}
        >
          {stopping ? t.ocr.stopping : t.ocr.stop}
        </Button>
      ) : data?.finished && <Button look="primary" autoFocus onClick={close}>{t.common.close}</Button>}
    >
      {question}
      <div className="flex flex-col gap-4">
        <ErrorNotice error={action.error} />
        {running && <WorkProgress activity={activity} />}
        <Loaded of={{ ...view, data, error: data ? undefined : view.error }}>
          {(shown) => (
            <div className="flex flex-col gap-4">
              {shown.finished && <Notice tone="ok" title={t.ocr.finished}>{t.ocr.nextStep}</Notice>}
              {!running && unread && (
                <Notice
                  tone="info" title={shown.page_count === null ? t.ocr.before : t.ocr.partly(settled, shown.page_count)}
                  action={(
                    <Button look={onlyFailed ? "plain" : "primary"} autoFocus={shown.page_count === null} icon={Play} onClick={run}>
                      {shown.page_count === null ? t.ocr.start : onlyFailed ? t.ocr.again2 : t.ocr.goOn}
                    </Button>
                  )}
                >
                  <p>{t.ocr.beforeHint}</p>
                  <p className="mt-1">{t.ocr.languages}</p>
                </Notice>
              )}
              {page && (
                <OnePage
                  key={page.page} page={page} data={shown} evidenceId={one.id} edits={edits[page.page] ?? {}}
                  onEdit={(own) => setEdits({ ...edits, [page.page]: own })}
                  onMove={setChosen} onSaved={(next) => saved(page.page, next)}
                />
              )}
            </div>
          )}
        </Loaded>
      </div>
    </Dialog>
  );
}

function OnePage({ page, data, evidenceId, edits, onEdit, onMove, onSaved }: {
  page: OcrPage; data: OcrView; evidenceId: Uuid; edits: Readonly<Record<number, string>>;
  onEdit: (edits: Readonly<Record<number, string>>) => void; onMove: (page: number) => void; onSaved: (view: OcrView) => void;
}) {
  const { t } = useApp();
  const at = data.pages.indexOf(page);
  const before = data.pages[at - 1];
  const after = data.pages[at + 1];
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="font-semibold">{t.ocr.page(page.page, data.page_count ?? data.pages.length)}</h3>
        <PageState page={page} />
        {Object.keys(edits).length > 0 && <Badge tone="warn">{t.ocr.unsaved}</Badge>}
        <span className="ml-auto flex gap-1">
          <Button small icon={ChevronLeft} disabled={!before} onClick={() => before && onMove(before.page)}>{t.common.previous}</Button>
          <Button small icon={ChevronRight} disabled={!after} onClick={() => after && onMove(after.page)}>{t.common.next}</Button>
        </span>
      </div>
      <PageReview page={page} evidenceId={evidenceId} editable={data.editable} edits={edits} onEdit={onEdit} onSaved={onSaved} />
    </div>
  );
}

function PageState({ page }: { page: OcrPage }) {
  const { t } = useApp();
  if (page.status === "FAILED") return page.reviewed_at ? <Badge tone="warn">{t.ocr.leftOut}</Badge> : <Badge tone="bad">{t.ocr.failed}</Badge>;
  return (
    <>
      <Badge tone="neutral">{t.ocr.confidence(page.confidence ?? 0)}</Badge>
      {page.reviewed_at ? <Badge tone="ok">{t.ocr.reviewed(page.reviewed_by_name ?? "")}</Badge>
        : page.needs_review ? <Badge tone="warn">{t.ocr.toReview}</Badge> : <Badge tone="ok">{t.ocr.clear}</Badge>}
    </>
  );
}

export function PagePicture({ evidenceId, page, caseId }: { evidenceId: Uuid; page: number; caseId: Uuid }) {
  const { t } = useApp();
  const picture = useQuery<{ png_base64: string }>("GET", `/cases/${caseId}/evidence/${evidenceId}/ocr/picture?page=${page}`);
  return (
    <Loaded of={picture}>
      {({ png_base64 }) => <Drawn png={png_base64} label={t.ocr.pictureOf(page)} />}
    </Loaded>
  );
}

/** Drawn, not loaded: so the policy of the page needs no exception for pictures from evidence. */
function Drawn({ png, label }: { png: string; label: string }) {
  const { t } = useApp();
  const own = useRef<HTMLCanvasElement>(null);
  const [broken, setBroken] = useState(false);
  useEffect(() => {
    let wanted = true;
    const bytes = Uint8Array.from(atob(png), (letter) => letter.charCodeAt(0));
    createImageBitmap(new Blob([bytes], { type: "image/png" })).then((picture) => {
      const canvas = own.current;
      if (wanted && canvas) {
        canvas.width = picture.width;
        canvas.height = picture.height;
        canvas.getContext("2d")?.drawImage(picture, 0, 0);
      }
      picture.close();
    }, () => { if (wanted) setBroken(true); });
    return () => { wanted = false; };
  }, [png]);
  if (broken) return <Notice tone="warn">{t.ocr.noPicture}</Notice>;
  return <canvas ref={own} role="img" aria-label={label} className="block w-full animate-appear" />;
}

const isDoubtful = (piece: OcrPiece, page: OcrPage): boolean =>
  !page.reviewed_at && !piece.corrected && (piece.confidence < page.threshold || !piece.text);

function PageReview({ page, evidenceId, editable, edits, onEdit, onSaved }: {
  page: OcrPage; evidenceId: Uuid; editable: boolean; edits: Readonly<Record<number, string>>;
  onEdit: (edits: Readonly<Record<number, string>>) => void; onSaved: (view: OcrView) => void;
}) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [only, setOnly] = useState(page.doubtful > 0);
  const [leaving, setLeaving] = useState(false);
  const own = useRef<HTMLOListElement>(null);
  const action = useAction();
  const canSave = editable && page.status === "READ" && !page.reviewed_at;
  useEffect(() => {
    if (canSave) own.current?.querySelector<HTMLElement>("[data-doubtful]")?.focus();
  }, [canSave]);
  const byLine = new Map<number, [number, OcrPiece][]>();
  page.pieces.forEach((piece, index) => byLine.set(piece.line, [...(byLine.get(piece.line) ?? []), [index, piece]]));
  const lines = [...byLine.values()].map((pieces, index) => ({ number: index + 1, pieces }));
  const shown = lines.filter(({ pieces }) => !only || pieces.some(([, piece]) => isDoubtful(piece, page)));
  const send = (body: object): void => void action.run(async () => {
    onSaved(await post<OcrView>(`/cases/${caseId}/evidence/${evidenceId}/ocr/review?page=${page.page}`, body));
  });
  const save = (): void => send({ corrections: Object.entries(edits).map(([piece, text]) => ({ piece: Number(piece), text })) });
  const edit = (index: number, text: string): void => {
    const rest = without(edits, index);
    onEdit(text === page.pieces[index]?.text ? rest : { ...rest, [index]: text });
  };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="max-h-[56vh] overflow-auto rounded-md border border-line bg-page" tabIndex={0} role="region" aria-label={t.ocr.picture}>
        <PagePicture evidenceId={evidenceId} page={page.page} caseId={caseId} />
      </div>
      <div className="flex min-w-0 flex-col gap-3">
        {page.status === "FAILED" ? !page.reviewed_at && (
          <Notice tone="warn" title={t.ocr.failed} action={<Button onClick={() => setLeaving(true)}>{t.ocr.leaveOut(page.page)}</Button>}>
            {t.ocr.failedHint}
          </Notice>
        ) : (
          <>
            <p className="text-sm text-muted">{canSave ? t.ocr.compare : t.ocr.extract}</p>
            <div className="flex flex-wrap items-center justify-between gap-x-4 text-sm">
              {page.doubtful > 0 && <CheckField label={t.ocr.onlyDoubtful(page.doubtful)} checked={only} onChange={setOnly} />}
              <span className="text-muted">{t.ocr.lines(shown.length, lines.length)}</span>
            </div>
            <ol ref={own} aria-label={t.ocr.text} className="max-h-[42vh] divide-y divide-line overflow-auto rounded-md border border-line">
              {shown.map(({ number, pieces }) => (
                <li key={number} className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2 px-2 py-1.5">
                  <span className="pt-1 text-sm text-muted">{t.ocr.lineOf(number)}</span>
                  <span className="flex flex-wrap items-start gap-1.5">
                    {pieces.map(([index, piece]) => {
                      const doubt = isDoubtful(piece, page);
                      const text = edits[index] ?? piece.text;
                      if (!canSave) return <span key={index} className="px-1 py-1 text-sm">{piece.text}</span>;
                      return (
                        <span key={index} className="flex min-w-0 flex-col">
                          <input
                            value={text} maxLength={500} spellCheck={false} size={Math.max(4, Math.min(text.length + 1, 44))}
                            aria-label={doubt ? t.ocr.doubtfulText(piece.text || t.ocr.unreadable, piece.confidence) : t.ocr.pieceText(piece.text)}
                            data-doubtful={doubt || undefined} onChange={(event) => edit(index, event.target.value)}
                            className={`max-w-full rounded border px-1.5 py-0.5 text-sm ${doubt
                              ? "border-warn bg-warn-soft" : "border-edge bg-surface"}`}
                          />
                          {doubt && (
                            <span aria-hidden className="flex items-center gap-1 text-sm text-warn">
                              <TriangleAlert size={13} />{piece.text ? `${piece.confidence}%` : t.ocr.unreadable}
                            </span>
                          )}
                        </span>
                      );
                    })}
                  </span>
                </li>
              ))}
              {shown.length === 0 && <li className="px-3 py-2 text-muted">{t.ocr.noText}</li>}
            </ol>
            {!leaving && <ErrorNotice error={action.error} />}
            {canSave && (
              <div className="flex flex-wrap items-center gap-3">
                <Button look={page.needs_review ? "primary" : "plain"} busy={action.busy} onClick={save}>
                  {only ? t.ocr.acceptDoubtful : t.ocr.accept(page.page)}
                </Button>
                <span className="text-sm text-muted">{t.ocr.acceptHint}</span>
              </div>
            )}
          </>
        )}
      </div>
      {leaving && (
        <Confirm
          title={t.ocr.leaveOut(page.page)} text={t.ocr.leaveOutText} submit={t.ocr.leaveOut(page.page)} action={action}
          onConfirm={() => send({ leave_out: true })} onClose={() => { action.clear(); setLeaving(false); }}
        />
      )}
    </div>
  );
}

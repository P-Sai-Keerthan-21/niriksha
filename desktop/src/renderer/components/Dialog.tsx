import { X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { useApp } from "../app/context";
import type { Action } from "../lib/hooks";
import { Button, ErrorNotice } from "./basics";

const SIZES = { normal: "max-w-[34rem]", wide: "max-w-[56rem]", full: "max-w-[86rem]" };

/** The browser's modal dialog: it keeps the focus inside, closes with Escape and returns the focus. */
export function Dialog({ title, onClose, children, footer, size = "normal" }: {
  title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; size?: keyof typeof SIZES;
}) {
  const { t } = useApp();
  const own = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = own.current;
    if (!dialog) return undefined;
    dialog.showModal();
    dialog.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={own} aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={onClose} // a second Escape closes it without asking
      className={`m-auto max-h-[92vh] w-full flex-col overflow-hidden rounded-md border border-line
        bg-surface text-ink open:flex open:animate-appear ${SIZES[size]}`}
    >
      <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-3">
        <h2 id={id} className="text-lg font-semibold">{title}</h2>
        <Button look="quiet" small icon={X} aria-label={t.common.close} title={t.common.close} onClick={onClose} />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
      {footer && (
        <div className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>
      )}
    </dialog>
  );
}

/** Covers everything, open dialogs too, until it is removed. */
export function Cover({ children }: { children: ReactNode }) {
  const own = useRef<HTMLDialogElement>(null);
  useEffect(() => own.current?.showModal(), []);
  return (
    <dialog
      ref={own} onCancel={(event) => event.preventDefault()} onClose={() => own.current?.showModal()}
      className="h-full max-h-none w-full max-w-none bg-page text-ink"
    >
      {children}
    </dialog>
  );
}

/** Closing a window with typed text asks first. Returns what closes it, and the question. */
export function useDiscard(typed: boolean, onClose: () => void): [() => void, ReactNode] {
  const { t } = useApp();
  const [asking, setAsking] = useState(false);
  return [() => { if (typed) setAsking(true); else onClose(); }, asking && (
    <Dialog
      title={t.common.discardTitle} onClose={() => setAsking(false)}
      footer={(
        <>
          <Button onClick={() => setAsking(false)} data-autofocus>{t.common.keep}</Button>
          <Button look="danger" onClick={onClose}>{t.common.discard}</Button>
        </>
      )}
    >
      <p>{t.common.discardText}</p>
    </Dialog>
  )];
}

/** One question with one clear answer on the button. */
export function Confirm({ title, text, submit, action, danger, onConfirm, onClose }: {
  title: string; text: ReactNode; submit: string; action: Action; danger?: boolean;
  onConfirm: () => void; onClose: () => void;
}) {
  const { t } = useApp();
  return (
    <Dialog
      title={title} onClose={onClose}
      footer={(
        <>
          <Button onClick={onClose} data-autofocus>{t.common.cancel}</Button>
          <Button look={danger ? "danger" : "primary"} busy={action.busy} onClick={onConfirm}>{submit}</Button>
        </>
      )}
    >
      <div className="flex flex-col gap-3">
        <div>{text}</div>
        <ErrorNotice error={action.error} />
      </div>
    </Dialog>
  );
}

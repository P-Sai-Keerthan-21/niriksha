import { Lock } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { useApp } from "../app/context";
import { Button, ErrorNotice, Notice } from "../components/basics";
import { Form, TextField } from "../components/form";
import { LanguageSwitch } from "../components/LanguageSwitch";
import { post } from "../lib/api";
import { useAction } from "../lib/hooks";
import type { SessionState } from "../../shared/types";

/** The frame of every screen before the program itself. */
export function Front({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useApp();
  const own = useRef<HTMLDivElement>(null);
  // After the frame, because a covering dialog takes the focus when it opens.
  useEffect(() => {
    const frame = requestAnimationFrame(() =>
      own.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus());
    return () => cancelAnimationFrame(frame);
  }, []);
  return (
    <div className="flex h-full flex-col overflow-y-auto">
      <header className="flex items-center justify-between gap-4 border-b border-line bg-surface px-6 py-3">
        <p>
          <span className="font-semibold">{t.app.name}</span>
          <span className="ml-3 text-sm">{t.app.tagline}</span>
          <span className="ml-3 text-sm text-muted">{t.app.force}</span>
        </p>
        <LanguageSwitch />
      </header>
      <main ref={own} className="mx-auto w-full max-w-md px-6 py-[8vh]">
        <h1 className="mb-4 text-xl font-semibold">{title}</h1>
        {children}
      </main>
    </div>
  );
}

export function Login({ onLogin }: { onLogin: (session: SessionState) => void }) {
  const { t } = useApp();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [checked, setChecked] = useState(false);
  const action = useAction();
  const submit = (): void => {
    setChecked(true);
    if (!username.trim() || !password) return;
    void action.run(async () => {
      const session = await post<SessionState>("/auth/login", { username: username.trim(), password });
      onLogin(session);
    }).then((worked) => { if (!worked) setPassword(""); });
  };
  const missing = (value: string): string | undefined =>
    checked && !value && action.error === undefined ? t.common.required : undefined;
  return (
    <Front title={t.login.title}>
      <Form onSubmit={submit} className="flex flex-col gap-4">
        <ErrorNotice error={action.error} />
        <TextField
          label={t.login.username} value={username} onChange={setUsername} autoFocus maxLength={64}
          autoComplete="off" error={missing(username.trim())}
        />
        <TextField
          label={t.login.password} type="password" value={password} onChange={setPassword}
          maxLength={256} error={missing(password)}
        />
        <Button look="primary" type="submit" busy={action.busy}>{t.login.submit}</Button>
      </Form>
      <p className="mt-8 border-t border-line pt-4 text-sm text-muted">{t.login.offline} {t.login.audited}</p>
    </Front>
  );
}

export function LockScreen({ session, onUnlock, onLogout }: {
  session: SessionState; onUnlock: () => void; onLogout: () => void;
}) {
  const { t } = useApp();
  const [password, setPassword] = useState("");
  const action = useAction();
  return (
    <Front title={t.login.lockedTitle}>
      <Form
        className="flex flex-col gap-4"
        onSubmit={() => {
          if (!password) return;
          void action.run(async () => {
            await post("/auth/unlock", { password });
            onUnlock();
          }).then(() => setPassword(""));
        }}
      >
        <p className="flex items-center gap-2">
          <Lock size={16} aria-hidden className="text-muted" /> {t.login.lockedAs(session.display_name)}
        </p>
        <p className="text-muted">{t.login.lockedHint}</p>
        <ErrorNotice error={action.error} />
        <TextField label={t.login.password} type="password" value={password} onChange={setPassword} autoFocus maxLength={256} />
        <div className="flex gap-2">
          <Button look="primary" type="submit" busy={action.busy} disabled={!password}>{t.login.unlock}</Button>
          <Button onClick={onLogout}>{t.login.logout}</Button>
        </div>
      </Form>
    </Front>
  );
}

export function ChangePassword({ onDone, onLogout }: { onDone: () => void; onLogout: () => void }) {
  const { t } = useApp();
  return (
    <Front title={t.login.changeTitle}>
      <p className="mb-4 text-muted">{t.login.changeHint}</p>
      <PasswordForm onDone={onDone} extra={<Button onClick={onLogout}>{t.login.logout}</Button>} />
    </Front>
  );
}

export function PasswordForm({ onDone, extra }: { onDone: () => void; extra?: ReactNode }) {
  const { t } = useApp();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [checked, setChecked] = useState(false);
  const [done, setDone] = useState(false);
  const action = useAction();
  const required = (value: string): string | undefined => (checked && !value ? t.common.required : undefined);
  return (
    <Form
      className="flex flex-col gap-4"
      onSubmit={() => {
        setChecked(true);
        setDone(false);
        if (!current || !next || next !== again) return;
        void action.run(async () => {
          await post("/auth/password", { current_password: current, new_password: next });
          setCurrent("");
          setNext("");
          setAgain("");
          setChecked(false);
          setDone(true);
          onDone();
        });
      }}
    >
      <ErrorNotice error={action.error} />
      {done && <Notice tone="ok">{t.login.changed}</Notice>}
      <TextField label={t.login.current} type="password" value={current} onChange={setCurrent} maxLength={256} error={required(current)} />
      <TextField label={t.login.next} hint={t.login.rules} type="password" value={next} onChange={setNext} maxLength={256} error={required(next)} />
      <TextField
        label={t.login.repeat} type="password" value={again} onChange={setAgain} maxLength={256}
        error={required(again) ?? (checked && next !== again ? t.login.mismatch : undefined)}
      />
      <div className="flex gap-2">
        <Button look="primary" type="submit" busy={action.busy}>{t.login.changeSubmit}</Button>
        {extra}
      </div>
    </Form>
  );
}

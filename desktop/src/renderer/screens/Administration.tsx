import { UserPlus } from "lucide-react";
import { useState } from "react";

import { useApp, useShell } from "../app/context";
import { Badge, Button, ErrorNotice, Loaded, PageTitle, Panel } from "../components/basics";
import { Confirm, Dialog } from "../components/Dialog";
import { ModelList } from "../components/ModelList";
import { Form, SelectField, TextField } from "../components/form";
import { Table } from "../components/table";
import { post } from "../lib/api";
import { describeCode } from "../lib/errors";
import { formatDay, splitMoment } from "../lib/format";
import { useAction, useQuery } from "../lib/hooks";
import { plainDigits } from "../lib/search";
import type { ModelChoice, Role, SystemStatus, UserView } from "../../shared/types";

export function Administration() {
  const { t } = useApp();
  const { session, toast } = useShell();
  const users = useQuery<UserView[]>("GET", "/admin/users");
  const [creating, setCreating] = useState(false);
  const [stopping, setStopping] = useState<UserView | null>(null);
  const [resetting, setResetting] = useState<UserView | null>(null);
  const action = useAction();
  const setActive = (one: UserView, active: boolean): void => void action.run(async () => {
    await post(`/admin/users/${one.id}/active`, { active });
    setStopping(null);
    toast(active ? t.users.activatedToast : t.users.deactivatedToast);
    users.reload();
  });
  return (
    <div className="pb-6">
      <PageTitle hint={t.users.intro} actions={<Button look="primary" icon={UserPlus} onClick={() => setCreating(true)}>{t.users.create}</Button>}>
        {t.users.title}
      </PageTitle>
      <div className="flex flex-col gap-4">
        {!stopping && <ErrorNotice error={action.error} />}
        <Loaded of={users}>
          {(data) => (
            <Panel flush>
              <Table
                label={t.users.title} rows={data} rowKey={(one) => one.id}
                columns={[
                  { head: t.users.name, cell: (one) => <>{one.display_name}{one.id === session.user_id && <span className="text-muted"> ({t.users.you})</span>}</> },
                  { head: t.users.username, cell: (one) => one.username },
                  { head: t.users.role, cell: (one) => describeCode(t.users.roles, one.role, t, one.role) },
                  { head: t.users.status, tight: true, cell: (one) => <Badge tone={one.is_active ? "ok" : "neutral"}>{one.is_active ? t.users.active : t.users.inactive}</Badge> },
                  { head: t.users.created, tight: true, cell: (one) => formatDay(splitMoment(one.created_at)?.day ?? one.created_at, t) },
                  {
                    head: t.evidence.action, quiet: true, right: true,
                    cell: (one) => one.id !== session.user_id && (
                      <span className="inline-flex flex-wrap justify-end gap-2">
                        <Button small onClick={() => setResetting(one)}>{t.users.reset}</Button>
                        <Button
                          small busy={action.busy && !stopping}
                          onClick={() => {
                            action.clear();
                            if (one.is_active) setStopping(one);
                            else setActive(one, true);
                          }}
                        >
                          {one.is_active ? t.users.deactivate : t.users.activate}
                        </Button>
                      </span>
                    ),
                  },
                ]}
              />
            </Panel>
          )}
        </Loaded>
        <IdleLock />
        <OcrLimit />
        <AssistantModel />
      </div>
      {creating && (
        <CreateUser
          onClose={() => setCreating(false)}
          onDone={(name) => { setCreating(false); toast(t.users.createdToast(name)); users.reload(); }}
        />
      )}
      {resetting && (
        <ResetPassword one={resetting} onClose={() => setResetting(null)} onDone={() => { setResetting(null); toast(t.users.resetToast); }} />
      )}
      {stopping && (
        <Confirm
          title={t.users.deactivateTitle(stopping.display_name)} text={t.users.deactivateText} submit={t.users.deactivate}
          action={action} danger onClose={() => setStopping(null)} onConfirm={() => setActive(stopping, false)}
        />
      )}
    </div>
  );
}

function IdleLock() {
  const { t } = useApp();
  const { session, toast } = useShell();
  const [text, setText] = useState(String(session.idle_lock_minutes));
  const [wrong, setWrong] = useState(false);
  const action = useAction();
  return (
    <Panel title={t.users.idle} hint={t.users.idleHint}>
      <Form
        className="flex flex-col gap-3"
        onSubmit={() => {
          const plain = plainDigits(text).trim();
          const minutes = /^\d{1,3}$/.test(plain) ? Number(plain) : 0;
          setWrong(minutes < 1 || minutes > 480);
          if (minutes < 1 || minutes > 480) return;
          void action.run(async () => {
            await post("/admin/settings/idle-lock", { minutes });
            toast(t.users.idleSaved);
          });
        }}
      >
        <ErrorNotice error={action.error} />
        <div className="flex items-start gap-3">
          <TextField className="w-52" label={t.users.idleMinutes} inputMode="numeric" maxLength={3} value={text} onChange={setText} error={wrong ? t.conflicts.idleMinutes : undefined} />
          <Button type="submit" className="mt-6" busy={action.busy}>{t.users.idleSubmit}</Button>
        </div>
      </Form>
    </Panel>
  );
}

function OcrLimit() {
  const { t } = useApp();
  const { toast } = useShell();
  const system = useQuery<SystemStatus>("GET", "/system/status");
  const [text, setText] = useState<string | null>(null);
  const [wrong, setWrong] = useState(false);
  const action = useAction();
  return (
    <Panel title={t.ocr.limitTitle} hint={t.ocr.limitHint}>
      <Loaded of={system}>
        {({ ocr }) => (
          <Form
            className="flex flex-col gap-3"
            onSubmit={() => {
              const plain = plainDigits(text ?? String(ocr.min_confidence)).trim();
              const percent = /^\d{1,3}$/.test(plain) ? Number(plain) : 0;
              const bad = percent < 50 || percent > 100;
              setWrong(bad);
              if (bad) return;
              void action.run(async () => {
                await post("/admin/settings/ocr-confidence", { percent });
                toast(t.ocr.limitSaved);
              });
            }}
          >
            <ErrorNotice error={action.error} />
            <div className="flex items-start gap-3">
              <TextField className="w-52" label={t.ocr.limit} inputMode="numeric" maxLength={3} value={text ?? String(ocr.min_confidence)} onChange={setText} error={wrong ? t.conflicts.percent : undefined} />
              <Button type="submit" className="mt-6" busy={action.busy}>{t.ocr.limitSubmit}</Button>
            </div>
          </Form>
        )}
      </Loaded>
    </Panel>
  );
}

function AssistantModel() {
  const { t } = useApp();
  const { toast } = useShell();
  const models = useQuery<ModelChoice[]>("GET", "/admin/settings/assistant-model", undefined, true);
  const action = useAction();
  const choose = (one: ModelChoice): void => void action.run(async () => {
    await post("/admin/settings/assistant-model", { model_id: one.id });
    toast(t.settings.modelSaved);
    models.reload();
  });
  return (
    <Panel title={t.dashboard.assistant} hint={t.settings.chooseHint}>
      <ErrorNotice error={action.error} />
      <Loaded of={models}>
        {(data) => (
          <ModelList
            models={data}
            action={(one) => (
              <Button small busy={action.busy} disabled={!one.installed} aria-label={`${t.settings.useModel}: ${one.display_name}`} onClick={() => choose(one)}>
                {t.settings.useModel}
              </Button>
            )}
          />
        )}
      </Loaded>
    </Panel>
  );
}

function CreateUser({ onDone, onClose }: { onDone: (name: string) => void; onClose: () => void }) {
  const { t } = useApp();
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [role, setRole] = useState<Role>("IO");
  const [password, setPassword] = useState("");
  const [checked, setChecked] = useState(false);
  const action = useAction();
  const required = (value: string): string | undefined => (checked && !value.trim() ? t.common.required : undefined);
  const submit = (): void => {
    setChecked(true);
    if (!name.trim() || !username.trim() || !password) return;
    void action.run(async () => {
      await post("/admin/users", { display_name: name.trim(), username: username.trim(), role, temporary_password: password });
      onDone(name.trim());
    });
  };
  return (
    <Dialog
      title={t.users.create} onClose={onClose}
      footer={<><Button onClick={onClose}>{t.common.cancel}</Button><Button look="primary" busy={action.busy} onClick={submit}>{t.users.createSubmit}</Button></>}
    >
      <Form onSubmit={submit} className="flex flex-col gap-4">
        <ErrorNotice error={action.error} />
        <TextField label={t.users.name} value={name} onChange={setName} maxLength={200} autoFocus error={required(name)} />
        <TextField label={t.users.username} hint={t.users.usernameHint} value={username} onChange={setUsername} maxLength={64} error={required(username)} />
        <SelectField label={t.users.role} value={role} onChange={setRole} options={[["IO", t.users.roles.IO ?? ""], ["ADMIN", t.users.roles.ADMIN ?? ""]]} />
        <TextField label={t.users.temporary} hint={t.users.temporaryHint} type="password" autoComplete="new-password" value={password} onChange={setPassword} maxLength={256} error={required(password)} />
        <button type="submit" hidden aria-hidden tabIndex={-1} />
      </Form>
    </Dialog>
  );
}

function ResetPassword({ one, onDone, onClose }: { one: UserView; onDone: () => void; onClose: () => void }) {
  const { t } = useApp();
  const [password, setPassword] = useState("");
  const action = useAction();
  const submit = (): void => {
    if (!password) return;
    void action.run(async () => {
      await post(`/admin/users/${one.id}/password`, { temporary_password: password });
      onDone();
    });
  };
  return (
    <Dialog
      title={t.users.resetTitle(one.display_name)} onClose={onClose}
      footer={<><Button onClick={onClose}>{t.common.cancel}</Button><Button look="primary" busy={action.busy} disabled={!password} onClick={submit}>{t.users.resetSubmit}</Button></>}
    >
      <Form onSubmit={submit} className="flex flex-col gap-4">
        <ErrorNotice error={action.error} />
        <TextField label={t.users.temporary} hint={t.users.temporaryHint} type="password" autoComplete="new-password" value={password} onChange={setPassword} maxLength={256} autoFocus />
      </Form>
    </Dialog>
  );
}

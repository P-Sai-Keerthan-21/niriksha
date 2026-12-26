/** The program after login: menu, the open screen, and the panel with original lines. */

import {
  BookOpenText, CalendarClock, CircleCheck, Download, Files, FileText, FolderOpen, LayoutDashboard, Lightbulb,
  Lock, LogOut, MessagesSquare, Phone, ScrollText, Search, Settings, TriangleAlert, Users, X, type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { Button } from "../components/basics";
import { LanguageSwitch } from "../components/LanguageSwitch";
import { ServicesProvider } from "../components/Services";
import { Administration } from "../screens/Administration";
import { Audit } from "../screens/Audit";
import { Cases } from "../screens/Cases";
import { CaseScreen } from "../screens/CaseScreen";
import { Dashboard } from "../screens/Dashboard";
import { ExportScreen } from "../screens/Export";
import { SettingsScreen } from "../screens/Settings";
import { forgetImports, outcomeOf, resumeImports, useAllImports } from "../lib/imports";
import { caseKeys, generalKeys, LOCK_KEYS, shortcutOf } from "../lib/shortcuts";
import type { SessionState, Uuid } from "../../shared/types";
import { ShellContext, useApp, useShell, type ShellState, type SourceRef, type ToastOptions } from "./context";
import type { CasePage, Route } from "./route";
import { SourcePanel } from "./SourcePanel";
import { StatusBar } from "./StatusBar";

const WARN_SECONDS = 60;

interface Message extends ToastOptions { id: number; text: string }

export function Shell({ session, onLogout, onLock, onStay }: {
  session: SessionState; onLogout: () => void; onLock: () => void; onStay: () => void;
}) {
  const { t } = useApp();
  const isAdmin = session.role === "ADMIN";
  const [route, setRoute] = useState<Route>({ screen: isAdmin ? "users" : "dashboard" });
  const [lastCase, setLastCase] = useState<{ id: Uuid; crimeNumber: string } | null>(null);
  const [source, setSource] = useState<{ records: SourceRef[]; at: number } | null>(null);
  const [toast, setToast] = useState<Message | null>(null);
  const [kept] = useState(() => new Map<string, unknown>());
  const main = useRef<HTMLElement>(null);
  const opener = useRef<HTMLElement | null>(null);

  const go = useCallback((next: Route) => {
    setRoute(next);
    if (next.screen !== "case") setSource(null);
    main.current?.scrollTo(0, 0);
    // A message belongs to the screen that said it, unless saying it led here.
    setToast((now) => (now && Date.now() - now.id < 1000 ? now : null));
  }, []);
  const openSource = useCallback((records: SourceRef[], at = 0) => {
    if (document.activeElement instanceof HTMLElement) opener.current = document.activeElement;
    setSource({ records, at });
  }, []);
  const say = useCallback((text: string, options?: ToastOptions) => setToast({ ...options, id: Date.now(), text }), []);
  const shell = useMemo<ShellState>(
    () => ({ session, route, go, openSource, toast: say, kept }),
    [session, route, go, openSource, say, kept]);
  const onOpened = useCallback((id: Uuid, crimeNumber: string) =>
    setLastCase((now) => (now?.id === id && now.crimeNumber === crimeNumber ? now : { id, crimeNumber })), []);

  useEffect(() => forgetImports, []);
  useEffect(() => { if (!session.locked) resumeImports(); }, [session.locked]);

  const openCase = route.screen === "case" ? route.caseId : null;
  // While another case is loading, the menu must not lead to the one before.
  const menuCase = openCase && lastCase?.id !== openCase ? { id: openCase, crimeNumber: "" } : lastCase;
  const caseId = menuCase?.id;
  useEffect(() => {
    if (session.locked) return undefined;
    const press = (event: KeyboardEvent): void => {
      const wanted = shortcutOf(event);
      // An open window keeps what was typed in it.
      if (!wanted || event.repeat || document.querySelector("dialog[open]")) return;
      if (wanted.to === "lock") onLock();
      else if (wanted.to === "general") {
        const screen = generalScreens(isAdmin)[wanted.at]?.[0];
        if (!screen) return;
        go({ screen });
      } else {
        const page = CASE_PAGES[wanted.at]?.[0];
        if (!page || !caseId) return;
        go({ screen: "case", caseId, at: { page } });
      }
      event.preventDefault();
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, [session.locked, isAdmin, caseId, go, onLock]);
  return (
    <ShellContext value={shell}>
      <ServicesProvider session={session}>
      <ImportNews />
      <a
        href="#content"
        onClick={(event) => {
          event.preventDefault();
          main.current?.focus();
        }}
        className="sr-only focus:not-sr-only focus:absolute focus:z-30 focus:m-2 focus:rounded-md focus:bg-surface focus:text-accent focus:px-3 focus:py-2"
      >
        {t.app.skip}
      </a>
      <div className="flex h-full">
        <Menu isAdmin={isAdmin} route={route} go={go} lastCase={menuCase} />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex min-h-12 items-center justify-between gap-4 border-b border-line bg-surface px-5 py-1.5">
            <p className="min-w-0 truncate text-sm text-muted">{t.app.times}</p>
            <div className="flex shrink-0 items-center gap-2">
              <LanguageSwitch />
              <span className="hidden max-w-52 truncate pl-2 text-sm lg:inline">{session.display_name}</span>
              <Button look="quiet" small icon={Lock} onClick={onLock} aria-label={t.login.lock} aria-keyshortcuts="Control+L" title={`${t.login.lock} (${LOCK_KEYS})`} />
              <Button look="quiet" small icon={LogOut} onClick={onLogout} aria-label={t.login.logout} title={t.login.logout} />
            </div>
          </header>
          {session.idle_seconds_left > 0 && session.idle_seconds_left <= WARN_SECONDS && !session.locked && (
            <div role="alert" className="flex items-center justify-between gap-4 bg-warn-soft px-5 py-2">
              {t.login.locksSoon(session.idle_seconds_left)}
              <Button small onClick={onStay}>{t.login.stay}</Button>
            </div>
          )}
          <div className="relative flex min-h-0 flex-1 overflow-hidden">
            <main
              id="content" ref={main} tabIndex={-1}
              className="@container min-w-0 flex-1 scroll-pt-14 overflow-y-auto px-5 py-4 outline-none"
            >
              <div className="mx-auto h-full max-w-[96rem]">
                <Screen route={route} onOpened={onOpened} />
              </div>
            </main>
            {source && (
              <SourcePanel
                records={source.records} at={source.at} openCase={openCase}
                onMove={(at) => setSource({ ...source, at })}
                onClose={() => {
                  setSource(null);
                  opener.current?.focus();
                }}
              />
            )}
          </div>
          <StatusBar />
        </div>
      </div>
      {toast && <Toast key={toast.id} message={toast} onGone={() => setToast(null)} />}
      </ServicesProvider>
    </ShellContext>
  );
}

function Screen({ route, onOpened }: { route: Route; onOpened: (id: Uuid, crimeNumber: string) => void }) {
  switch (route.screen) {
    case "dashboard": return <Dashboard />;
    case "cases": return <Cases />;
    case "case": return <CaseScreen key={route.caseId} caseId={route.caseId} at={route.at} onOpened={onOpened} />;
    case "users": return <Administration />;
    case "audit": return <Audit />;
    case "export": return <ExportScreen />;
    case "settings": return <SettingsScreen />;
  }
}

const CASE_PAGES: [CasePage["page"], LucideIcon][] = [
  ["overview", FolderOpen], ["evidence", Files], ["ask", MessagesSquare], ["search", Search],
  ["timeline", CalendarClock], ["numbers", Phone], ["leads", Lightbulb], ["documents", FileText],
];

type GeneralScreen = Exclude<Route["screen"], "case">;
const generalScreens = (isAdmin: boolean): [GeneralScreen, LucideIcon][] => [
  ...(isAdmin ? [["users", Users], ["audit", ScrollText], ["export", Download]] as [GeneralScreen, LucideIcon][]
    : [["dashboard", LayoutDashboard], ["cases", BookOpenText]] as [GeneralScreen, LucideIcon][]),
  ["settings", Settings],
];

function Menu({ isAdmin, route, go, lastCase }: {
  isAdmin: boolean; route: Route; go: (route: Route) => void;
  lastCase: { id: Uuid; crimeNumber: string } | null;
}) {
  const { t } = useApp();
  const item = (Icon: LucideIcon, text: string, keys: string, current: boolean, open: () => void): ReactNode => (
    <li key={text}>
      <button
        type="button" onClick={open} aria-current={current ? "page" : undefined}
        aria-keyshortcuts={keys.replace("Ctrl", "Control")} title={`${text} (${keys})`}
        className={`reacts relative flex min-h-8 w-full items-center gap-2.5 rounded-md px-3 py-1 text-left text-sm leading-snug
          max-lg:justify-center ${current ? "bg-accent-soft font-semibold text-ink" : "text-muted hover:bg-sunken hover:text-ink"}`}
      >
        <span
          aria-hidden className={`absolute inset-y-1.5 left-0 w-[3px] rounded-full bg-accent transition-transform duration-150
            ${current ? "" : "scale-y-0"}`}
        />
        <Icon size={17} aria-hidden className={`shrink-0 ${current ? "text-accent" : ""}`} />
        <span className="max-lg:sr-only">{text}</span>
      </button>
    </li>
  );
  const general = generalScreens(isAdmin).map(([screen, Icon], at) =>
    item(Icon, t.nav[screen], generalKeys(at), route.screen === screen, () => go({ screen })));
  return (
    <nav aria-label={t.nav.label} className="frame flex w-14 shrink-0 flex-col border-r border-line bg-surface lg:w-60">
      <div className="relative min-h-0 flex-1 overflow-y-auto pb-2">
      <div className="px-5 pt-3 pb-3 max-lg:sr-only">
        <p className="text-lg font-semibold">{t.app.name}</p>
        <p className="text-sm text-muted">{t.app.tagline}</p>
      </div>
      <ul className="flex flex-col gap-0.5 px-2 max-lg:pt-3">{general.slice(0, -1)}</ul>
      {!isAdmin && lastCase && (
        <div className="mt-2 border-t border-line px-2 pt-2.5">
          <p className="px-3 pb-1.5 max-lg:sr-only">
            <span className="block text-sm text-muted">{t.nav.caseLabel}</span>
            <span className="block text-sm font-semibold break-words">{lastCase.crimeNumber || t.states.loading}</span>
          </p>
          <ul className="flex flex-col gap-0.5">
            {CASE_PAGES.map(([page, Icon], at) =>
              item(Icon, t.nav[page], caseKeys(at), route.screen === "case" && route.at.page === page,
                () => go({ screen: "case", caseId: lastCase.id, at: { page } })))}
          </ul>
        </div>
      )}
      </div>
      {/* Always in view, also when the pages above have to be scrolled. */}
      <div className="relative shrink-0 border-t border-line px-2 pt-2 pb-2">
        <ul>{general.slice(-1)}</ul>
        <p className="px-3 pt-1 text-sm leading-snug text-muted max-lg:sr-only">{t.app.force}</p>
      </div>
    </nav>
  );
}

/** Says when imports have finished while the officer looks at something else. */
function ImportNews() {
  const { t } = useApp();
  const { route, toast } = useShell();
  const jobs = useAllImports();
  const round = useRef(new Set<Uuid>());
  useEffect(() => {
    const active = jobs.filter((job) => job.state === "waiting" || job.state === "running");
    active.forEach((job) => round.current.add(job.evidenceId));
    if (active.length > 0 || round.current.size === 0) return;
    const ids = round.current;
    round.current = new Set();
    const last = jobs.findLast((job) => ids.has(job.evidenceId));
    if (!last) return;
    if (route.screen === "case" && route.at.page === "evidence" && route.caseId === last.caseId) return;
    const { done, open } = outcomeOf(jobs, ids);
    toast(open > 0 ? t.status.importsOpen(done, open) : t.status.importsDone(done), {
      tone: open > 0 ? "warn" : "ok", open: { screen: "case", caseId: last.caseId, at: { page: "evidence" } },
    });
  }, [jobs, route, toast, t]);
  return null;
}

function Toast({ message, onGone }: { message: Message; onGone: () => void }) {
  const { t } = useApp();
  const { go } = useShell();
  const { text, tone = "ok", open } = message;
  useEffect(() => {
    const timer = setTimeout(onGone, open ? 12_000 : 6000);
    return () => clearTimeout(timer);
  }, [onGone, open]);
  const Icon = tone === "ok" ? CircleCheck : TriangleAlert;
  return (
    <div
      role="status"
      className="frame fixed bottom-12 left-1/2 z-20 flex max-w-lg -translate-x-1/2 animate-appear items-center gap-3 rounded-md
        border border-edge bg-surface py-2 pr-2 pl-4"
    >
      <Icon size={18} aria-hidden className={`shrink-0 ${tone === "ok" ? "text-ok" : "text-warn"}`} />
      <span>{text}</span>
      {open && <Button look="link" onClick={() => { onGone(); go(open); }}>{t.nav.evidence}</Button>}
      <Button look="quiet" small icon={X} aria-label={t.common.dismiss} title={t.common.dismiss} onClick={onGone} />
    </div>
  );
}

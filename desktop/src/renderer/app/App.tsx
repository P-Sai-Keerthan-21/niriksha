/** Decides what is shown: the start of the engine, the login, the lock, or the program. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { en } from "../i18n/en";
import { ta } from "../i18n/ta";
import { Cover } from "../components/Dialog";
import { get, listenForSessionProblems, post } from "../lib/api";
import type { EngineState, Preferences } from "../../shared/ipc";
import type { SessionState } from "../../shared/types";
import { ChangePassword, LockScreen, Login } from "../screens/Login";
import { EngineScreen } from "../screens/Engine";
import { AppContext, type AppState } from "./context";
import { Shell } from "./Shell";

const POLL = 15_000;

export function App({ initial }: { initial: Preferences }) {
  const [preferences, setPreferences] = useState(initial);
  const [engine, setEngine] = useState<EngineState>({ state: "starting" });
  const [session, setSession] = useState<SessionState | null>(null);
  const touched = useRef(0);

  useEffect(() => {
    document.documentElement.lang = preferences.language;
    document.documentElement.dataset.theme = preferences.theme;
  }, [preferences]);

  useEffect(() => {
    const change = (state: EngineState): void => {
      setEngine(state);
      if (state.state !== "ready") setSession(null);
    };
    void window.app.engine().then(change);
    return window.app.onEngineChanged(change);
  }, []);

  const refresh = useCallback(async () => {
    try {
      setSession(await get<SessionState>("/auth/session"));
    } catch {
      // A lost session or engine is reported by the listeners.
    }
  }, []);

  useEffect(() => listenForSessionProblems((problem) => {
    if (problem === "not_logged_in") setSession(null);
    else setSession((now) => now && (problem === "session_locked"
      ? { ...now, locked: true } : { ...now, must_change_password: true }));
  }), []);

  const loggedIn = session !== null;
  useEffect(() => {
    if (!loggedIn) return undefined;
    const timer = setInterval(() => void refresh(), POLL);
    // Typing into a long form sends no request, so the engine has to be told about it.
    const active = (): void => {
      if (Date.now() - touched.current < 60_000) return;
      touched.current = Date.now();
      void get("/system/status").catch(() => undefined);
    };
    window.addEventListener("keydown", active);
    window.addEventListener("pointerdown", active);
    return () => {
      clearInterval(timer);
      window.removeEventListener("keydown", active);
      window.removeEventListener("pointerdown", active);
    };
  }, [loggedIn, refresh]);

  const state = useMemo<AppState>(() => ({
    t: preferences.language === "ta" ? ta : en,
    ...preferences,
    setPreferences: (change) => {
      const next = { ...preferences, ...change };
      setPreferences(next);
      void window.app.savePreferences(next);
    },
  }), [preferences]);

  const logout = (): void => {
    void post("/auth/logout").catch(() => undefined).finally(() => setSession(null));
  };

  let screen;
  if (engine.state !== "ready") screen = <EngineScreen engine={engine} />;
  else if (!session) {
    screen = (
      <Login
        onLogin={(own) => {
          touched.current = Date.now();
          setSession(own);
        }}
      />
    );
  } else {
    const blocked = session.locked || session.must_change_password;
    screen = (
      <>
        {blocked && (
          <Cover>
            {session.locked
              ? <LockScreen session={session} onUnlock={() => void refresh()} onLogout={logout} />
              : <ChangePassword onDone={() => void refresh()} onLogout={logout} />}
          </Cover>
        )}
        {/* Kept behind the lock, so that nothing typed is lost. Not shown, not focusable.
            Before the password change the engine refuses everything, so there is nothing to keep. */}
        {!session.must_change_password && (
          <div hidden={blocked} className={blocked ? "" : "h-full"}>
            <Shell
              key={session.user_id} session={session} onLogout={logout}
              onLock={() => {
                setSession({ ...session, locked: true });
                void post("/auth/lock").catch(() => undefined);
              }}
              onStay={() => void get("/system/status").then(refresh, () => undefined)}
            />
          </div>
        )}
      </>
    );
  }
  return <AppContext value={state}>{screen}</AppContext>;
}

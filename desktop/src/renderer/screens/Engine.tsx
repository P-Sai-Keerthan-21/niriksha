import { Copy } from "lucide-react";
import { useState } from "react";

import { useApp } from "../app/context";
import { Button, Loading, Notice } from "../components/basics";
import { copyText } from "../lib/clipboard";
import type { EngineState } from "../../shared/ipc";
import { Front } from "./Login";

export function EngineScreen({ engine }: { engine: EngineState }) {
  const { t } = useApp();
  const [asked, setAsked] = useState(false);
  if (engine.state !== "stopped") {
    return (
      <Front title={t.app.name}>
        <Loading text={t.engine.starting} />
        <p className="text-muted">{t.engine.startingHint}</p>
      </Front>
    );
  }
  const again = (
    <Button
      look="primary" className="mt-4" busy={asked}
      onClick={() => {
        setAsked(true);
        void window.app.restart().finally(() => setAsked(false));
      }}
    >
      {t.engine.restart}
    </Button>
  );
  if (engine.reason === "NOT_SET_UP") {
    return (
      <Front title={t.engine.setupTitle}>
        <p>{t.engine.setupText}</p>
        <ol className="my-3 flex list-decimal flex-col gap-2 pl-5">
          {t.engine.setupSteps.map((step, index) => (
            <li key={step}>
              {step}
              {index === 2 && engine.commands.map((command) => <CommandLine key={command} text={command} />)}
            </li>
          ))}
        </ol>
        {again}
      </Front>
    );
  }
  return (
    <Front title={engine.reason === "CRASHED" ? t.engine.crashed : t.engine.stopped}>
      <Notice tone="bad">{t.engine.problems[engine.reason]}</Notice>
      {again}
    </Front>
  );
}

function CommandLine({ text }: { text: string }) {
  const { t } = useApp();
  const [copied, setCopied] = useState(false);
  return (
    <div className="mt-2 flex flex-wrap items-start justify-between gap-x-3 gap-y-1 rounded border border-line bg-page px-3 py-2">
      <code className="min-w-0 font-mono text-sm break-words select-all">{text}</code>
      <Button
        small look="quiet" icon={Copy} aria-label={`${t.engine.copyCommand}: ${text}`}
        onClick={() => { copyText(text); setCopied(true); }}
      >
        {copied ? t.engine.copied : t.engine.copyCommand}
      </Button>
    </div>
  );
}

import { Eye, EyeOff } from "lucide-react";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { useApp } from "../app/context";
import { readTime } from "../lib/search";
import { Button } from "./basics";

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: string | undefined;
  hideLabel?: boolean;
  className?: string;
}

interface Ids {
  id: string;
  "aria-describedby": string | undefined;
  "aria-invalid": true | undefined;
}

export function Field({
  label, hint, error, hideLabel, className = "", children,
}: FieldProps & { children: (ids: Ids) => ReactNode }) {
  const id = useId();
  const described = [hint ? `${id}-hint` : "", error ? `${id}-error` : ""].filter(Boolean).join(" ");
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <label htmlFor={id} className={hideLabel ? "sr-only" : "text-sm font-semibold"}>{label}</label>
      {children({
        id, "aria-describedby": described || undefined, "aria-invalid": error ? true : undefined,
      })}
      {hint && <p id={`${id}-hint`} className="text-sm text-muted">{hint}</p>}
      {error && <p id={`${id}-error`} className="text-sm text-bad">{error}</p>}
    </div>
  );
}

interface TextProps extends FieldProps {
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "password" | "date" | "time" | "number" | "search";
  autoFocus?: boolean;
  autoComplete?: string;
  maxLength?: number;
  placeholder?: string;
  inputMode?: "numeric" | "tel" | "decimal";
  disabled?: boolean;
  /** Read aloud instead of the label, where the label is clear only by its place. */
  name?: string;
}

export function TextField({ value, onChange, type = "text", ...rest }: TextProps) {
  const { t } = useApp();
  const { label, hint, error, hideLabel, className, autoFocus, name, ...own } = rest;
  const [shown, setShown] = useState(false);
  const secret = type === "password";
  return (
    <Field {...{ label, hint, error, hideLabel, className }}>
      {(ids) => {
        const input = (
          <input
            {...ids} {...own} aria-label={name} type={secret && shown ? "text" : type} value={value}
            data-autofocus={autoFocus || undefined} autoComplete={own.autoComplete ?? "off"} spellCheck={false}
            className={`control ${secret ? "pr-11" : ""}`} onChange={(event) => onChange(event.target.value)}
          />
        );
        if (!secret) return input;
        const text = shown ? t.common.conceal : t.common.reveal;
        return (
          <div className="relative">
            {input}
            <Button
              look="quiet" small icon={shown ? EyeOff : Eye} aria-label={text} title={text} aria-pressed={shown}
              className="absolute inset-y-0.5 right-0.5" onClick={() => setShown(!shown)}
            />
          </div>
        );
      }}
    </Field>
  );
}

/** Always 24 hours, as everywhere on screen. The clock field of the browser follows Windows instead. */
export function TimeField({ value, onChange, ...rest }: Omit<TextProps, "type" | "inputMode" | "placeholder">) {
  const { t } = useApp();
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <div onBlur={() => setDraft(null)} className="contents">
      <TextField
        {...rest} inputMode="numeric" maxLength={8} placeholder={t.search.timeFormat} value={draft ?? value}
        onChange={(text) => {
          setDraft(text);
          onChange(text.trim() ? (readTime(text) ?? text) : "");
        }}
      />
    </div>
  );
}

export function TextArea({ value, onChange, rows = 4, maxLength, ...field }: FieldProps & {
  value: string; onChange: (value: string) => void; rows?: number; maxLength?: number;
}) {
  return (
    <Field {...field}>
      {(ids) => (
        <textarea
          {...ids} rows={rows} value={value} maxLength={maxLength} spellCheck={false}
          className="control resize-y" onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  );
}

export function SelectField<T extends string>({ value, onChange, options, disabled, ...field }: FieldProps & {
  value: T; onChange: (value: T) => void; options: readonly (readonly [T, string])[]; disabled?: boolean;
}) {
  return (
    <Field {...field}>
      {(ids) => (
        <select
          {...ids} value={value} disabled={disabled} className="control"
          onChange={(event) => onChange(event.target.value as T)}
        >
          {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
        </select>
      )}
    </Field>
  );
}

export function CheckField({ label, checked, onChange }: {
  label: string; checked: boolean; onChange: (checked: boolean) => void;
}) {
  return (
    <label className="inline-flex min-h-8 items-center gap-2">
      <input
        type="checkbox" checked={checked} className="size-4 shrink-0"
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  );
}

/** A form that never leaves the page. */
export function Form({ onSubmit, children, className, label }: {
  onSubmit: () => void; children: ReactNode; className?: string; label?: string;
}) {
  return (
    <form
      noValidate className={className} aria-label={label}
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      {children}
    </form>
  );
}

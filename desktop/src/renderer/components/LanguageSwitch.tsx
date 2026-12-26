import { useApp } from "../app/context";

/** Each language is written in its own script, so it can always be found. */
export function LanguageSwitch() {
  const { language, setPreferences, t } = useApp();
  return (
    <div role="group" aria-label={t.settings.language} className="flex shrink-0 rounded-md border border-edge p-0.5">
      {(["en", "ta"] as const).map((one) => (
        <button
          key={one} type="button" lang={one} aria-pressed={language === one}
          onClick={() => setPreferences({ language: one })}
          className={`min-h-7 rounded px-2.5 text-sm ${language === one
            ? "bg-accent-soft font-semibold text-accent-strong" : "text-ink hover:bg-sunken"}`}
        >
          {one === "en" ? "English" : "தமிழ்"}
        </button>
      ))}
    </div>
  );
}

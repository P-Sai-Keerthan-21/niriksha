/** The screen that answers a question better than a search of the calls. */

import type { CasePage } from "../app/route";
import { NOTHING } from "../screens/Payments";
import type { Dict } from "../i18n/en";
import type { AssistantAnswer, OpensView } from "../../shared/types";

export function pageOfView(view: OpensView, answer: AssistantAnswer): CasePage {
  const records = answer.records;
  const number = records?.number ?? answer.understood?.number;
  switch (view) {
    case "NEXT_STEPS":
    case "SUMMARY": return { page: "overview" };
    case "LEGAL": return { page: "documents", legal: true }; // the button is the officer's request
    case "DOCUMENTS": return answer.document
      ? { page: "documents", template: answer.document.template ?? "", language: answer.document.language, fields: answer.document.fields }
      : { page: "documents" };
    case "LEADS": return { page: "leads" };
    case "LINKS": return { page: "numbers", links: true };
    case "TIMELINE": return { page: "timeline" };
    case "PAYMENTS":
      if (records?.topic !== "PAYMENTS") return { page: "search", tab: "PAYMENTS" };
      // Payments of a telephone number stand on the page of the number.
      if (records.number) return { page: "numbers", number: records.number };
      return { page: "search", tab: "PAYMENTS", payments: {
        ...NOTHING, account: records.account ?? "", side: records.side ?? "",
        least: records.min_paise === null ? "" : String(records.min_paise / 100),
        fromDay: records.first_day ?? "", toDay: records.last_day ?? "",
      } };
    case "NUMBER": return number ? { page: "numbers", number } : { page: "numbers" };
  }
}

/** The name on the button, or null for a screen this version does not know. */
export function nameOfView(answer: AssistantAnswer, t: Dict): string | null {
  const { opens } = answer;
  return opens && Object.hasOwn(t.ask.views, opens) ? t.ask.views[opens] : null;
}

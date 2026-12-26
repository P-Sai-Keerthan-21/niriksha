/** Where the officer is. Kept in memory: no address bar, nothing on disk. */

import type { SearchForm } from "../lib/search";
import type { PaymentForm } from "../screens/Payments";
import type { Tool, Uuid } from "../../shared/types";

export type SearchTab = Exclude<Tool, "RECORD_SOURCES"> | "PAYMENTS";

/** ``template`` opens the form for it, filled in with what is given. */
export interface DocumentsPage {
  page: "documents";
  template?: string;
  language?: "en" | "ta";
  fields?: Record<string, string>;
  legal?: boolean;
}

export type CasePage =
  | { page: "overview" }
  | { page: "evidence" }
  | { page: "search"; tab?: SearchTab; form?: SearchForm; payments?: PaymentForm }
  | { page: "ask" }
  | { page: "timeline" }
  | { page: "numbers"; number?: string; links?: boolean }
  | { page: "leads" }
  | DocumentsPage;

export type Route =
  | { screen: "dashboard" | "cases" | "settings" | "users" | "audit" | "export" }
  | { screen: "case"; caseId: Uuid; at: CasePage };

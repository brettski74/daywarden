/** The maths pattern summary page (S050.8): its data, the address of its choices, and the table's sort. */

import { viewQuery, type PeriodData, type View } from "./attempts";

export type PatternQuestion = {
  attempt: number;
  number: number;
  layout: "maths" | "word" | "formula";
  latex: string;
  text: string;
  outcome: "correct" | "incorrect" | "timeout";
  outcome_label: string;
  tries: number;
  form_tries: number;
};

export type PatternRow = {
  key: string;
  label: string;
  asked: number;
  first: number;
  later: number;
  form: number;
  missed: number;
  missed_percent: number;
  median_ms: number | null;
  questions: PatternQuestion[];
};

export type PatternsReport = PeriodData & {
  clients: string[];
  client: string;
  view: View;
  notes: string[];
  times: string;
  type: { name: string; label: string };
  types: { name: string; label: string }[];
  message: string | null;
  patterns: { rows: PatternRow[]; attempts: Record<string, { started: string; task: string }> } | null;
};

/** The task types this page covers. */
export const MATHS_TYPES = ["equations", "exponents", "inequalities", "word_problems"];

/** Choices that are the page's alone. The data does not change with them. */
export const PAGE_KEYS = ["row", "sort", "dir"];

export type SortKey = "label" | "asked" | "first" | "later" | "form" | "missed" | "median";
export type Dir = "asc" | "desc";

/** The table's columns. The row's name is its first column, named for what a row is on each type. */
export const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "label", label: "Pattern" },
  { key: "asked", label: "Asked" },
  { key: "first", label: "Right first try" },
  { key: "later", label: "Right later" },
  { key: "form", label: "Wrong form tries" },
  { key: "missed", label: "Missed (0 points)" },
  { key: "median", label: "Median time of right answers" },
];

/** What a row is, for the first column's heading. */
export function rowNoun(type: string): string {
  return type === "exponents" ? "Rule" : type === "word_problems" ? "Problem" : "Pattern";
}

const DEFAULT_SORT: SortKey = "missed";

export type PageChoice = { row: string | null; sort: SortKey; dir: Dir };

/** A column's first direction: the name smallest first, the counts largest first. */
export function naturalDir(sort: SortKey): Dir {
  return sort === "label" ? "asc" : "desc";
}

export function pageChoice(search: string): PageChoice {
  const params = new URLSearchParams(search);
  const sort = COLUMNS.some(({ key }) => key === params.get("sort")) ? (params.get("sort") as SortKey) : DEFAULT_SORT;
  const dir: Dir = params.get("dir") === "asc" || params.get("dir") === "desc" ? (params.get("dir") as Dir) : naturalDir(sort);
  return { row: params.get("row"), sort, dir };
}

/** The page for a type, with the view and the page's own choices in its address. */
export function mathsPatternsAddress(type: string, view: View, choice: Partial<PageChoice> = {}): string {
  const extra: [string, string][] = [];
  if (choice.row) extra.push(["row", choice.row]);
  const sort = choice.sort ?? DEFAULT_SORT;
  const dir = choice.dir ?? naturalDir(sort);
  if (sort !== DEFAULT_SORT || dir !== naturalDir(DEFAULT_SORT)) extra.push(["sort", sort], ["dir", dir]);
  return `/attempts/maths/${encodeURIComponent(type)}${viewQuery(view, extra)}`;
}

/** The address's query with the page's choices changed and the view's kept. */
export function withChoice(search: string, patch: Partial<PageChoice>): string {
  const params = new URLSearchParams(search);
  const choice = { ...pageChoice(search), ...patch };
  for (const key of PAGE_KEYS) params.delete(key);
  if (choice.row) params.append("row", choice.row);
  if (choice.sort !== DEFAULT_SORT || choice.dir !== naturalDir(DEFAULT_SORT)) {
    params.append("sort", choice.sort);
    params.append("dir", choice.dir);
  }
  const text = [...params].map(([key, value]) => `${key}=${encodeURIComponent(value)}`).join("&");
  return text ? `?${text}` : "";
}

/** The address for a click on a column header: that column in its first direction, or the other direction when it is already the sort. */
export function sortedBy(search: string, key: SortKey): string {
  const now = pageChoice(search);
  const dir = now.sort === key ? (now.dir === "asc" ? "desc" : "asc") : naturalDir(key);
  return withChoice(search, { sort: key, dir });
}

function sortValue(row: PatternRow, key: SortKey): number | string | null {
  switch (key) {
    case "label":
      return row.label.toLowerCase();
    case "median":
      return row.median_ms;
    case "missed":
      // Missed is ordered by its share of Asked, so a row asked once does not outrank a row missed half the time.
      return row.missed / row.asked;
    default:
      return row[key];
  }
}

/** The rows in the table's order: by the chosen column, then Missed's share, then Asked, largest first, then by name. A row with no value goes last. */
export function sortRows(rows: PatternRow[], sort: SortKey, dir: Dir): PatternRow[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const left = sortValue(a, sort);
    const right = sortValue(b, sort);
    if (left !== right) {
      if (left === null) return 1;
      if (right === null) return -1;
      return sign * (left < right ? -1 : 1);
    }
    return b.missed / b.asked - a.missed / a.asked || b.asked - a.asked || a.label.localeCompare(b.label);
  });
}

export function medianText(row: PatternRow): string {
  return row.median_ms === null ? "none" : `${(row.median_ms / 1000).toFixed(1)} s`;
}

/** The sentence types confusions page (S051.2): its data and the addresses of its choices. The grid and the address's page keys are the parts of speech page's. */

import { viewQuery, type PeriodData, type View } from "./attempts";
import { listPairs, type GridColumn, type GridRow, type OfferedTask } from "./confusions";

/** One counted sentence: its attempt, its text with its end mark, its type, the type chosen on each try (null when none), and the tries the Try filter kept. */
export type TypeAsk = {
  attempt: number;
  started: string;
  day: string;
  task: string;
  text: string;
  belongs: string;
  tries: (string | null)[];
  kept: number[];
};

export type TypeConfusionsData = { columns: GridColumn[]; rows: GridRow[]; asks: Record<string, TypeAsk> };

export type TypeConfusionsReport = PeriodData & {
  clients: string[];
  client: string;
  view: View;
  notes: string[];
  times: string;
  tasks_offered: OfferedTask[];
  choices: { task: string[]; try: number[] };
  message: string | null;
  confusions: TypeConfusionsData | null;
};

/** The tries a sentence types sentence has. */
export const TRIES: [string, string][] = [
  ["1", "1st"],
  ["2", "2nd"],
];

export type TypeFilters = { task: string[]; try: string[] };

/** The address with the view, the Task and Try filters, and any of the page's own choices. Everything chosen is left out, and nothing chosen is ``none``. */
export function typeConfusionsAddress(view: View, filters: TypeFilters, report: Pick<TypeConfusionsReport, "tasks_offered">, extra: [string, string][] = []): string {
  const pairs = [
    ...listPairs("task", filters.task, report.tasks_offered.map(({ name }) => name)),
    ...listPairs("try", filters.try, TRIES.map(([value]) => value)),
  ];
  return `/attempts/sentence-types${viewQuery(view, [...pairs, ...extra])}`;
}

/** The confusions page with only one task chosen, as a trend page links to it. */
export function taskTypeConfusionsAddress(name: string, view: View): string {
  return `/attempts/sentence-types${viewQuery(view, [["task", name]])}`;
}

/** A cell's readout, such as ``Imperative chosen as Exclamatory: 7 of 31 Imperative choices``. */
export function typeCellText(row: GridRow, column: GridColumn, count: number): string {
  return `${row.label} chosen as ${column.label}: ${count} of ${row.placements} ${row.label} choices`;
}

export type TypePlaced = { key: string; ask: TypeAsk; try: number };

/** The chosen cell's choices, newest first. */
export function typePlacements(data: TypeConfusionsData, from: string, to: string): TypePlaced[] {
  const found: TypePlaced[] = [];
  for (const ref of Object.keys(data.asks).sort((a, b) => Number(b) - Number(a))) {
    const ask = data.asks[ref];
    if (ask.belongs !== from) continue;
    for (const number of ask.kept) if (ask.tries[number - 1] === to) found.push({ key: `${ref}-${number}`, ask, try: number });
  }
  return found;
}

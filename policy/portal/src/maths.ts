/**
 * Maths in the portal (S050.6): the library that draws it, and the maths task page's data and checks.
 *
 * The library is the child's pages' own, MathLive, served from the parent port at /parent/maths/. It loads the first time
 * a page draws maths, so the other pages never fetch it.
 */
import { label } from "./labels";

export const MATHS_ASSETS = "/parent/maths/";

type MathLive = { convertLatexToMarkup: (latex: string) => string; MathfieldElement?: { fontsDirectory: string | null } };
declare global {
  interface Window {
    MathLive?: MathLive;
  }
}

let loading: Promise<MathLive> | null = null;

/** Load MathLive and its static style once. Rejects when the library cannot be fetched. */
export function loadMaths(): Promise<MathLive> {
  if (window.MathLive) return Promise.resolve(window.MathLive);
  if (loading) return loading;
  loading = new Promise<MathLive>((resolve, reject) => {
    const style = document.createElement("link");
    style.rel = "stylesheet";
    style.href = `${MATHS_ASSETS}mathlive-static.css`;
    document.head.append(style);
    const script = document.createElement("script");
    script.src = `${MATHS_ASSETS}mathlive.min.js`;
    script.onload = () => {
      if (!window.MathLive) return reject(new Error("MathLive did not load"));
      if (window.MathLive.MathfieldElement) window.MathLive.MathfieldElement.fontsDirectory = `${MATHS_ASSETS}fonts`;
      resolve(window.MathLive);
    };
    script.onerror = () => {
      loading = null;
      reject(new Error("MathLive could not be fetched"));
    };
    document.head.append(script);
  });
  return loading;
}

// The maths task pages

/** One pattern or rule a task page lists. ``kinds`` are the solution kinds a pattern can give, for the types that have them. */
export type MathsItem = { id: string; label: string; example: string; kinds?: string[] };
export type MathsChoice = { field: string; options: { id: string; label: string }[]; chosen: string[] };
export type MathsData = {
  settings: Record<string, string>;
  default_timeout: string;
  list: { field: string; noun: string; written: boolean; items: MathsItem[]; chosen: { id: string; weight: number }[] };
  choices: MathsChoice[];
  answer_forms?: { id: string; label: string }[];
  answer_form?: string;
  max_rules?: { default: number; least: number; most: number };
};

/** What the page holds beyond the file: each item's checked state and weight text, and each choice's ids. */
export type MathsEdits = { items: Record<string, { on: boolean; weight: string }>; choices: Record<string, string[]> } | null;

export const SHARED = ["timeout", "correct_answers_required", "minimum_questions", "maximum_questions"];
const LONGEST_RUN = 50;
const DEFAULT_MAXIMUM = 10;
const DEFAULT_REQUIRED = 7;
const DURATION = /^(\d+)(ms|s|m|h)$/;

/** The rows as they stand: each item with whether it is on and its weight text, from the edits or the file. */
export function shownItems(data: MathsData, edits: MathsEdits): { item: MathsItem; on: boolean; weight: string }[] {
  const written = new Map(data.list.chosen.map((each) => [each.id, String(each.weight)]));
  return data.list.items.map((item) => {
    const edit = edits?.items[item.id];
    return { item, on: edit ? edit.on : written.has(item.id), weight: edit ? edit.weight : (written.get(item.id) ?? "") };
  });
}

export function shownChoice(choice: MathsChoice, edits: MathsEdits): string[] {
  return edits?.choices[choice.field] ?? choice.chosen;
}

/** The list a save sends: each checked item, in the type's order, with its weight text. */
export function listRequest(data: MathsData, edits: MathsEdits): { id: string; weight: string }[] {
  return shownItems(data, edits)
    .filter((row) => row.on)
    .map((row) => ({ id: row.item.id, weight: row.weight }));
}

/** Whether the list differs from the file's, in what is chosen or in a weight. */
export function listChanged(data: MathsData, edits: MathsEdits): boolean {
  if (!edits) return false;
  const was = shownItems(data, null).filter((row) => row.on);
  const now = shownItems(data, edits).filter((row) => row.on);
  return was.length !== now.length || was.some((row, at) => row.item.id !== now[at].item.id || (row.weight.trim() || "1") !== (now[at].weight.trim() || "1"));
}

export function choiceChanged(choice: MathsChoice, edits: MathsEdits): boolean {
  const now = shownChoice(choice, edits);
  return now.length !== choice.chosen.length || choice.chosen.some((id) => !now.includes(id));
}

export function anyMathsChange(data: MathsData, edits: MathsEdits): boolean {
  return listChanged(data, edits) || data.choices.some((choice) => choiceChanged(choice, edits));
}

/** The problems of the list and choices, each with the field it shows under, worded as the load error is. */
export type MathsProblems = Record<string, string[]>;

function names(items: { id: string }[]): string {
  return items.map((item) => item.id).join(", ");
}

export function mathsProblems(data: MathsData, edits: MathsEdits, settings: Record<string, string>): MathsProblems {
  const found: MathsProblems = {};
  const add = (field: string, text: string) => (found[field] ??= []).push(text);
  const rows = shownItems(data, edits).filter((row) => row.on);
  const field = data.list.field;
  if (rows.length === 0) add(field, `${field}: must be a list of one or more ${field}. Use ${names(data.list.items)}`);
  rows.forEach((row, at) => {
    const weight = row.weight.trim();
    if (weight !== "" && !/^[0-9]+$/.test(weight)) add(field, `${field} entry ${at + 1}: weight must be a whole number, 1 or more`);
    else if (weight !== "" && Number(weight) < 1) add(field, `${field} entry ${at + 1}: weight must be a whole number, 1 or more`);
  });
  for (const choice of data.choices) {
    const chosen = shownChoice(choice, edits);
    const allowed = choice.options.map((option) => option.id).join(", ");
    if (chosen.length === 0) add(choice.field, `${choice.field}: must be a list of one or more of ${allowed}`);
  }
  const solutions = data.choices.find((choice) => choice.field === "solutions");
  if (solutions) {
    const kinds = choiceOrder(solutions, shownChoice(solutions, edits));
    // A list the file leaves out is whatever the solution kinds allow, so only a list written or changed can disagree with them.
    if (kinds.length > 0 && (data.list.written || listChanged(data, edits))) {
      rows.forEach((row, at) => {
        if (row.item.kinds && !row.item.kinds.some((kind) => kinds.includes(kind))) {
          add(field, `${field} entry ${at + 1}: ${row.item.id} cannot give ${kinds.join(", ")} solutions. It gives ${row.item.kinds.join(", ")}`);
        }
      });
    }
  }
  if (data.max_rules) {
    const text = (settings.max_rules ?? data.settings.max_rules ?? "").trim();
    const bad = !/^[0-9]+$/.test(text) || Number(text) < data.max_rules.least || Number(text) > data.max_rules.most;
    if (text !== "" && bad) add("max_rules", `max_rules: must be a whole number from ${data.max_rules.least} to ${data.max_rules.most}`);
  }
  for (const [key, text] of Object.entries(settingProblems(data.settings, settings))) add(key, text);
  return found;
}

function choiceOrder(choice: MathsChoice, chosen: string[]): string[] {
  return choice.options.map((option) => option.id).filter((id) => chosen.includes(id));
}

/** What an empty shared field stands for, worked out from what is typed in the others, as the load works it out. */
export function placeholders(settings: Record<string, string>, written: Record<string, string>, timeout: string): Record<string, string> {
  const value = (key: string) => (settings[key] ?? written[key] ?? "").trim();
  const whole = (text: string) => (/^[0-9]+$/.test(text) ? Number(text) : null);
  const maximum = whole(value("maximum_questions")) ?? DEFAULT_MAXIMUM;
  const required = whole(value("correct_answers_required")) ?? Math.min(DEFAULT_REQUIRED, maximum);
  return { timeout, correct_answers_required: String(Math.min(DEFAULT_REQUIRED, maximum)), minimum_questions: String(required), maximum_questions: String(DEFAULT_MAXIMUM) };
}

/** The shared fields' load errors, by field. An empty field takes its default and is never a problem. */
export function settingProblems(written: Record<string, string>, settings: Record<string, string>): Record<string, string> {
  const value = (key: string) => (settings[key] ?? written[key] ?? "").trim();
  const found: Record<string, string> = {};
  const timeout = value("timeout");
  if (timeout !== "") {
    const match = DURATION.exec(timeout);
    if (/^[0-9]+$/.test(timeout)) found.timeout = "timeout: must be a duration such as 10s or 7500ms, not a bare number";
    else if (!match) found.timeout = "timeout: must be a duration such as 10s or 7500ms";
    else if (Number(match[1]) === 0) found.timeout = "timeout: must be longer than zero";
  }
  const whole = (text: string) => /^[0-9]+$/.test(text);
  const maxText = value("maximum_questions");
  let maximum = DEFAULT_MAXIMUM;
  if (maxText !== "") {
    if (!whole(maxText) || Number(maxText) < 1 || Number(maxText) > LONGEST_RUN) found.maximum_questions = `maximum_questions: must be a whole number from 1 to ${LONGEST_RUN}`;
    else maximum = Number(maxText);
  }
  for (const key of ["correct_answers_required", "minimum_questions"]) {
    const text = value(key);
    if (text !== "" && (!whole(text) || Number(text) < 1 || Number(text) > maximum)) {
      found[key] = `${key}: must be a whole number from 1 to ${maximum} (maximum_questions)`;
    }
  }
  return found;
}

export function problemCount(problems: MathsProblems): number {
  return Object.values(problems).reduce((total, each) => total + each.length, 0);
}

export function mathsCounts(problems: MathsProblems): string {
  const count = problemCount(problems);
  return count === 0 ? "No problems." : `${count} problem${count === 1 ? "" : "s"}.`;
}

export const MATHS_LABELS: Record<string, string> = { rules: "Rules", bases: "Bases", solutions: "Solution kinds" };
export function mathsLabel(field: string): string {
  return MATHS_LABELS[field] ?? label(field);
}

import { newId } from "./sentences";

/**
 * A word problem pool's problems as the editor holds them (S050.7), and what the page says about them.
 *
 * The service sends each problem as the pool file writes it, and a save sends each back in that form, so the
 * checks of S050.5 are the service's alone. The editor holds a problem as text boxes and rows, and ``toFile``
 * makes the file's form from them. A key the editor does not know stays in ``extra``, so the service's load check
 * can say it is unknown instead of the page dropping it.
 */

export type FileProblem = Record<string, unknown>;
/** A word problem pool's page, as the service sends it. */
export type WordPoolData = {
  id: string;
  name: string;
  file: string;
  version: string;
  level_of_difficulty: string;
  problems: FileProblem[];
  /** Why an entry of the file could not be shown. */
  issues: string[];
  tasks: string[];
};

export type Kind = "word" | "formula";
/** A letter and its number: a word problem's variable, or a formula problem's known value. */
export type Pair = { id: string; letter: string; value: string };
export type Quantity = { id: string; name: string; value: string; unit: string; places: string; asked: boolean };
export type Step = { id: string; note: string; maths: string };
export type Line = { id: string; text: string };

/** One problem on the page. ``origin`` is its place in the file, or null for a new problem. */
export type WordBlock = {
  id: string;
  origin: number | null;
  kind: Kind;
  text: string;
  level: string;
  variables: Pair[];
  equations: Line[];
  quantities: Quantity[];
  formulas: Line[];
  equation: string;
  known: Pair[];
  isolate: string;
  isolated: string;
  answerValue: string;
  answerPlaces: string;
  answerUnit: string;
  steps: Step[];
  extra: FileProblem;
};

/** One thing the service said is wrong with a problem. ``field`` is its section, ``row`` the row in it, from 0. */
export type ProblemError = { field: string; row: number | null; message: string };

export const WORD_KEYS = ["text", "level_of_difficulty", "variables", "equations", "quantities", "steps"];
export const FORMULA_KEYS = ["text", "level_of_difficulty", "formulas", "equation", "known", "isolate", "isolated", "answer", "steps"];
export const NO_PROBLEMS = "There are no word problems. Add at least one.";
export const SAME_LETTER = "A letter can be listed only once.";

const NUMBER = /^[+-]?(\d+\.?\d*|\.\d+)$/;

export function newPair(letter = "", value = ""): Pair {
  return { id: newId("v"), letter, value };
}
export function newQuantity(): Quantity {
  return { id: newId("q"), name: "", value: "", unit: "", places: "", asked: false };
}
export function newStep(note = "", maths = ""): Step {
  return { id: newId("t"), note, maths };
}
export function newLine(text = ""): Line {
  return { id: newId("l"), text };
}

export function newBlock(kind: Kind): WordBlock {
  return {
    id: newId("p"),
    origin: null,
    kind,
    text: "",
    level: "",
    variables: kind === "word" ? [newPair()] : [],
    equations: kind === "word" ? [newLine()] : [],
    quantities: kind === "word" ? [newQuantity()] : [],
    formulas: kind === "formula" ? [newLine()] : [],
    equation: "",
    known: kind === "formula" ? [newPair()] : [],
    isolate: "",
    isolated: "",
    answerValue: "",
    answerPlaces: "",
    answerUnit: "",
    steps: [newStep()],
    extra: {},
  };
}

const isMap = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown): string => (value === undefined || value === null ? "" : typeof value === "string" ? value : String(value));

function pairs(value: unknown): Pair[] {
  return isMap(value) ? Object.entries(value).map(([letter, each]) => newPair(letter, text(each))) : [];
}
function lines(value: unknown): Line[] {
  return Array.isArray(value) ? value.map((each) => newLine(text(each))) : [];
}

/** The editor's form of a problem as the file writes it. ``origin`` is its place in the file. */
export function fromFile(problem: FileProblem, origin: number | null, id?: string): WordBlock {
  const formula = ["formulas", "equation", "known", "isolate", "isolated", "answer"].some((key) => key in problem);
  const word = ["variables", "equations", "quantities"].some((key) => key in problem);
  const kind: Kind = formula && !word ? "formula" : "word";
  const block = newBlock(kind);
  const known = new Set(kind === "word" ? WORD_KEYS : FORMULA_KEYS);
  const answer = isMap(problem.answer) ? problem.answer : {};
  const extra: FileProblem = {};
  for (const [key, value] of Object.entries(problem)) if (!known.has(key)) extra[key] = value;
  if (kind === "formula" && !isMap(problem.answer) && "answer" in problem) extra.answer = problem.answer;
  return {
    ...block,
    id: id ?? block.id,
    origin,
    text: text(problem.text),
    level: text(problem.level_of_difficulty),
    variables: kind === "word" ? pairs(problem.variables) : [],
    equations: kind === "word" ? lines(problem.equations) : [],
    quantities:
      kind === "word" && Array.isArray(problem.quantities)
        ? problem.quantities.map((each) => {
            const item = isMap(each) ? each : {};
            return { id: newId("q"), name: text(item.name), value: text(item.value), unit: text(item.unit), places: text(item.places), asked: item.asked === true };
          })
        : [],
    formulas: kind === "formula" ? lines(problem.formulas) : [],
    equation: kind === "formula" ? text(problem.equation) : "",
    known: kind === "formula" ? pairs(problem.known) : [],
    isolate: kind === "formula" ? text(problem.isolate) : "",
    isolated: kind === "formula" ? text(problem.isolated) : "",
    answerValue: text(answer.value),
    answerPlaces: text(answer.places),
    answerUnit: text(answer.unit),
    steps: Array.isArray(problem.steps)
      ? problem.steps.map((each) => {
          const item = isMap(each) ? each : {};
          return newStep(text(item.note), text(item.maths));
        })
      : [],
    extra,
  };
}

export function loaded(data: Pick<WordPoolData, "problems">): WordBlock[] {
  return data.problems.map((problem, index) => fromFile(problem, index, `p${index}`));
}

/** A number typed in a box as the file writes it: a whole or decimal number as a number, anything else as the text typed. */
function numberOrText(value: string): number | string {
  const typed = value.trim();
  return NUMBER.test(typed) ? Number(typed) : typed;
}

function mapOf(rows: Pair[]): Record<string, unknown> {
  const made: Record<string, unknown> = {};
  for (const row of rows) {
    if (row.letter.trim() === "" && row.value.trim() === "") continue;
    made[row.letter.trim()] = numberOrText(row.value);
  }
  return made;
}

/** The problem in the pool file's form, with a row left empty taken out. */
export function toFile(block: WordBlock): FileProblem {
  const made: FileProblem = { text: block.text.trim() };
  if (block.level.trim() !== "") made.level_of_difficulty = numberOrText(block.level);
  const listed = (rows: Line[]) => rows.map((row) => row.text.trim()).filter((row) => row !== "");
  if (block.kind === "word") {
    made.variables = mapOf(block.variables);
    made.equations = listed(block.equations);
    made.quantities = block.quantities
      .filter((row) => row.name.trim() !== "" || row.value.trim() !== "" || row.unit.trim() !== "" || row.places.trim() !== "" || row.asked)
      .map((row) => {
        const quantity: FileProblem = { name: row.name.trim(), value: row.value.trim() };
        if (row.unit.trim() !== "") quantity.unit = row.unit.trim();
        if (row.places.trim() !== "") quantity.places = numberOrText(row.places);
        if (row.asked) quantity.asked = true;
        return quantity;
      });
  } else {
    made.formulas = listed(block.formulas);
    made.equation = block.equation.trim();
    made.known = mapOf(block.known);
    made.isolate = block.isolate.trim();
    made.isolated = block.isolated.trim();
    const answer: FileProblem = { value: block.answerValue.trim() };
    if (block.answerPlaces.trim() !== "") answer.places = numberOrText(block.answerPlaces);
    if (block.answerUnit.trim() !== "") answer.unit = block.answerUnit.trim();
    made.answer = answer;
  }
  const steps = block.steps
    .filter((row) => row.note.trim() !== "" || row.maths.trim() !== "")
    .map((row) => {
      const step: FileProblem = {};
      if (row.note.trim() !== "") step.note = row.note.trim();
      if (row.maths.trim() !== "") step.maths = row.maths.trim();
      return step;
    });
  made.steps = steps;
  return { ...made, ...block.extra };
}

/** Whether two values are the same, whatever the order of the keys of a mapping. */
export function same(a: unknown, b: unknown): boolean {
  if (Array.isArray(a) || Array.isArray(b)) return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((each, index) => same(each, b[index]));
  if (isMap(a) && isMap(b)) {
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    return [...keys].every((key) => same(a[key], b[key]));
  }
  return a === b;
}

/** What the page can see is wrong without asking the service: a letter listed twice, which a mapping cannot hold. */
export function localErrors(block: WordBlock): ProblemError[] {
  const found: ProblemError[] = [];
  for (const [field, rows] of [["variables", block.kind === "word" ? block.variables : []], ["known", block.kind === "formula" ? block.known : []]] as const) {
    const seen = new Set<string>();
    rows.forEach((row, index) => {
      const letter = row.letter.trim();
      if (letter === "") return;
      if (seen.has(letter)) found.push({ field, row: index, message: SAME_LETTER });
      seen.add(letter);
    });
  }
  return found;
}

export function blockChanged(original: FileProblem | undefined, block: WordBlock): boolean {
  return original === undefined || !same(toFile(block), original);
}

export function blocksChanged(data: Pick<WordPoolData, "problems">, blocks: WordBlock[]): boolean {
  if (blocks.length !== data.problems.length || blocks.some((block, index) => block.origin !== index)) return true;
  return blocks.some((block) => blockChanged(data.problems[block.origin ?? -1], block));
}

/** The problems as a save sends them. */
export function toRequest(blocks: WordBlock[]) {
  return blocks.map((block) => ({ origin: block.origin, problem: toFile(block) }));
}

/** A problem's heading: the start of its text, and its kind. */
export function headingOf(block: WordBlock): string {
  const typed = block.text.trim().replace(/\s+/g, " ");
  const start = typed === "" ? "No text yet" : typed.length > 60 ? `${typed.slice(0, 60).trimEnd()}…` : typed;
  return `${start} (${block.kind === "word" ? "word problem" : "formula problem"})`;
}

/** The errors in ``errors`` for a section, and for a row of it when one is given. */
export function errorsFor(errors: ProblemError[], field: string, row?: number): ProblemError[] {
  return errors.filter((error) => error.field === field && (row === undefined ? error.row === null : error.row === row));
}

/** The errors that belong to no section on the page, shown at the top of the problem. */
export function looseErrors(errors: ProblemError[], block: WordBlock): ProblemError[] {
  const sections = new Set(block.kind === "word" ? ["text", "level_of_difficulty", "variables", "equations", "quantities", "steps"] : ["text", "level_of_difficulty", "formulas", "equation", "known", "isolate", "isolated", "answer", "steps"]);
  return errors.filter((error) => !sections.has(error.field));
}

/** The problem moved ``by`` places, or as it was when that is off the ends. */
export function moved<T>(items: T[], index: number, by: -1 | 1): T[] {
  const to = index + by;
  if (to < 0 || to >= items.length) return items;
  const next = items.slice();
  next.splice(to, 0, ...next.splice(index, 1));
  return next;
}

/** The problem moved to the place of ``to``. */
export function movedTo<T>(items: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= items.length || to >= items.length) return items;
  const next = items.slice();
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}

/** The key the server-check results are kept under: the pool's level and the problem as it would be saved. */
export function checkKey(level: string, block: WordBlock): string {
  return `${level.trim()}|${JSON.stringify(toFile(block))}`;
}

export function blocked(blocks: WordBlock[], errors: Record<string, ProblemError[]>): boolean {
  return blocks.length === 0 || blocks.some((block) => localErrors(block).length > 0 || (errors[block.id] ?? []).length > 0);
}

export function countsText(blocks: WordBlock[], errors: Record<string, ProblemError[]>): string {
  const troubled = blocks.filter((block) => localErrors(block).length > 0 || (errors[block.id] ?? []).length > 0).length;
  const problems = `${blocks.length} problem${blocks.length === 1 ? "" : "s"}.`;
  return `${problems} ${troubled === 0 ? "None" : troubled} with problems.`;
}

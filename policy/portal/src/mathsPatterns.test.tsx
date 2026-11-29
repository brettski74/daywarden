import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mathsPatternsAddress, pageChoice, sortRows, sortedBy, withChoice, type PatternRow, type PatternsReport } from "./mathsPatterns";
import { FACTS, TREND, fakeService, renderPortal, shown, type Call } from "./test/portal";

const VIEW = FACTS.view as PatternsReport["view"];

const question = (attempt: number, number: number, outcome: "correct" | "incorrect" | "timeout", label: string, tries: number, form = 0) => ({
  attempt,
  number,
  layout: "maths" as const,
  latex: `x=${number}`,
  text: "",
  outcome,
  outcome_label: label,
  tries,
  form_tries: form,
});

const row = (key: string, label: string, counts: Partial<PatternRow>): PatternRow => ({
  key,
  label,
  asked: 0,
  first: 0,
  later: 0,
  form: 0,
  missed: 0,
  missed_percent: 0,
  median_ms: null,
  questions: [],
  ...counts,
});

const ROWS: PatternRow[] = [
  row("brackets", "Brackets on both sides", {
    asked: 9,
    first: 4,
    later: 2,
    form: 3,
    missed: 3,
    missed_percent: 33,
    median_ms: 6500,
    questions: [question(9, 2, "incorrect", "Wrong", 3, 1), question(7, 1, "correct", "Right", 2)],
  }),
  row("one_step_add", "One step add", { asked: 2, first: 2, median_ms: 2000, questions: [question(7, 2, "correct", "Right", 1)] }),
  row("fractions", "Fractions", { asked: 1, missed: 1, missed_percent: 100, questions: [question(9, 1, "timeout", "Timeout", 0)] }),
];

const REPORT: PatternsReport = {
  clients: ["younger", "older"],
  client: "younger",
  view: VIEW,
  notes: [],
  today: "2026-11-17",
  range: FACTS.range,
  days: FACTS.days,
  times: "Times are Australia/Sydney.",
  type: { name: "equations", label: "equations" },
  types: [
    { name: "equations", label: "equations" },
    { name: "exponents", label: "exponents" },
    { name: "inequalities", label: "inequalities" },
    { name: "word_problems", label: "word problems" },
  ],
  message: null,
  patterns: { rows: ROWS, attempts: { "7": { started: "Tuesday 27 October 2026, 16:00", task: "linear" }, "9": { started: "Friday 13 November 2026, 16:00", task: "linear" } } },
} as unknown as PatternsReport;

function service(report: unknown = REPORT) {
  return fakeService((call) => {
    if (call.path === "/parent/api/attempts/maths/equations") return { body: report };
    if (call.path === "/parent/api/attempts/tasks/equations/linear") return { body: { ...TREND, task: { type: "equations", name: "linear", label: "equations/linear", in_policy: true }, facts: null } };
    return undefined;
  });
}

const asked = (calls: Call[]) => calls.filter((call) => call.path === "/parent/api/attempts/maths/equations").map((call) => call.search);
const cells = (tr: HTMLElement) => [...tr.querySelectorAll("td")].map((cell) => cell.textContent);

describe("the maths patterns address and sort", () => {
  it("keeps the view and the chosen row, and leaves the sort out while it is the default", () => {
    expect(mathsPatternsAddress("exponents", { ...VIEW, range: "past-week" })).toBe("/attempts/maths/exponents?client=younger&range=past-week");
    expect(mathsPatternsAddress("equations", VIEW, { row: "a b" })).toBe("/attempts/maths/equations?client=younger&row=a%20b");
    expect(withChoice("?client=younger&row=x", { sort: "asked", dir: "desc" })).toBe("?client=younger&row=x&sort=asked&dir=desc");
    expect(pageChoice("?sort=nope&dir=up")).toEqual({ row: null, sort: "missed", dir: "desc" });
  });

  it("sorts Missed by its share of Asked by default, any column on request, and a header turns its column round", () => {
    const labels = (rows: PatternRow[]) => rows.map((each) => each.label);
    expect(labels(sortRows(ROWS, "missed", "desc"))).toEqual(["Fractions", "Brackets on both sides", "One step add"]);
    expect(labels(sortRows(ROWS, "asked", "desc"))).toEqual(["Brackets on both sides", "One step add", "Fractions"]);
    expect(labels(sortRows(ROWS, "label", "asc"))).toEqual(["Brackets on both sides", "Fractions", "One step add"]);
    // A row with no right answers goes last whichever way Median time is sorted.
    expect(labels(sortRows(ROWS, "median", "asc"))).toEqual(["One step add", "Brackets on both sides", "Fractions"]);
    expect(labels(sortRows(ROWS, "median", "desc"))).toEqual(["Brackets on both sides", "One step add", "Fractions"]);
    expect(sortedBy("?client=younger", "label")).toBe("?client=younger&sort=label&dir=asc");
    expect(sortedBy("?client=younger", "missed")).toBe("?client=younger&sort=missed&dir=asc");
    expect(sortedBy("?client=younger&sort=missed&dir=asc", "missed")).toBe("?client=younger");
  });
});

describe("the maths patterns page", () => {
  it("asks for the view alone, links to the other types, and shows each pattern's counts with the most missed first", async () => {
    const calls = service();
    renderPortal("/parent/attempts/maths/equations?client=younger&row=brackets");
    expect(await screen.findByRole("heading", { level: 1, name: "Equations patterns" })).toBeInTheDocument();
    expect(asked(calls)).toEqual(["?client=younger"]);
    const types = screen.getByRole("navigation", { name: "Types" });
    expect(within(types).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      "/parent/attempts/maths/exponents?client=younger",
      "/parent/attempts/maths/inequalities?client=younger",
      "/parent/attempts/maths/word_problems?client=younger",
    ]);
    const table = screen.getByRole("table", { name: "equations patterns" });
    expect(within(table).getAllByRole("columnheader").map((head) => head.textContent)).toEqual([
      "Pattern",
      "Asked",
      "Right first try",
      "Right later",
      "Wrong form tries",
      "Missed (0 points) ↓",
      "Median time of right answers",
    ]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((each) => cells(each))).toEqual([
      ["Fractions", "1", "0", "0", "0", "1 (100%)", "none"],
      ["Brackets on both sides", "9", "4", "2", "3", "3 (33%)", "6.5 s"],
      ["One step add", "2", "2", "0", "0", "0 (0%)", "2.0 s"],
    ]);
  });

  it("lists a row's questions with a link to each attempt when the row is chosen by click or by Enter, without asking again", async () => {
    const calls = service();
    const { router } = renderPortal("/parent/attempts/maths/equations?client=younger");
    const table = await screen.findByRole("table", { name: "equations patterns" });
    await userEvent.click(within(table).getByRole("link", { name: "Brackets on both sides" }).closest("tr")!.querySelector("td:nth-child(3)")!);
    await waitFor(() => expect(shown(router)).toBe("/parent/attempts/maths/equations?client=younger&row=brackets"));
    const chosen = await screen.findByRole("table", { name: "Questions for Brackets on both sides" });
    const body = within(chosen).getAllByRole("row").slice(1);
    expect(body.map((each) => cells(each).map((text) => text?.replace(/\s+/g, " ")))).toEqual([
      ["Friday 13 November 2026, 16:00 · question 2", "linear", "x=2", "Wrong", "3 (1 wrong form)"],
      ["Tuesday 27 October 2026, 16:00 · question 1", "linear", "x=1", "Right", "2"],
    ]);
    expect(within(body[0]).getByRole("link")).toHaveAttribute("href", "/parent/attempts/9");

    const link = within(table).getByRole("link", { name: "One step add" });
    link.focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(shown(router)).toBe("/parent/attempts/maths/equations?client=younger&row=one_step_add"));
    expect(await screen.findByRole("table", { name: "Questions for One step add" })).toBeInTheDocument();
    expect(asked(calls)).toHaveLength(1);
  });

  it("sorts by a header and keeps the sort in the address", async () => {
    service();
    const { router } = renderPortal("/parent/attempts/maths/equations?client=younger");
    const table = await screen.findByRole("table", { name: "equations patterns" });
    expect(within(table).getByRole("columnheader", { name: /Missed/ })).toHaveAttribute("aria-sort", "descending");
    await userEvent.click(within(table).getByRole("button", { name: "Asked" }));
    await waitFor(() => expect(shown(router)).toBe("/parent/attempts/maths/equations?client=younger&sort=asked&dir=desc"));
    await waitFor(() => expect(within(table).getAllByRole("row")[1].querySelector("td")?.textContent).toBe("Brackets on both sides"));
  });

  it("says when there are no questions in the period", async () => {
    service({ ...REPORT, patterns: null, message: "No equations questions for younger in this period." });
    renderPortal("/parent/attempts/maths/equations?client=younger");
    expect(await screen.findByText("No equations questions for younger in this period.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("is linked from a maths task's trend page with the client and dates kept", async () => {
    service();
    renderPortal("/parent/attempts/tasks/equations/linear?client=younger&range=past-week");
    const link = await screen.findByRole("link", { name: "Maths patterns" });
    expect(link).toHaveAttribute("href", "/parent/attempts/maths/equations?client=younger");
  });
});

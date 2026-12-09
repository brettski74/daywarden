import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { View } from "./attempts";
import { taskTypeConfusionsAddress, typeConfusionsAddress, typePlacements, type TypeConfusionsData, type TypeConfusionsReport } from "./sentenceTypeConfusions";
import { ATTEMPT, TREND, fakeService, renderPortal, shown, type Call } from "./test/portal";

const VIEW: View = {
  client: "younger",
  range: "past-month",
  from: "",
  to: "",
  set: ["required", "potential", "practice"],
  outcome: ["pass", "failure", "abandoned", "unfinished", "in_progress"],
};

/** An imperative sentence chosen as exclamatory once, then right. A question chosen right. */
const DATA: TypeConfusionsData = {
  columns: [
    { part: "interrogative", label: "Interrogative" },
    { part: "exclamatory", label: "Exclamatory" },
    { part: "imperative", label: "Imperative" },
  ],
  rows: [
    { part: "interrogative", label: "Interrogative", placements: 1, right: 100, cells: [1, 0, 0] },
    { part: "imperative", label: "Imperative", placements: 2, right: 50, cells: [0, 1, 1] },
  ],
  asks: {
    "0": {
      attempt: 71, started: "Monday 16 November 2026, 16:00", day: "2026-11-16", task: "types", text: "Put on your boots.",
      belongs: "imperative", tries: ["exclamatory", "imperative"], kept: [1, 2],
    },
    "1": {
      attempt: 72, started: "Tuesday 17 November 2026, 16:00", day: "2026-11-17", task: "types", text: "Where is my hat?",
      belongs: "interrogative", tries: ["interrogative"], kept: [1],
    },
  },
};

const REPORT: TypeConfusionsReport = {
  clients: ["younger", "older"],
  client: "younger",
  view: VIEW,
  notes: [],
  times: "Times are Europe/London.",
  today: "2026-11-18",
  range: "Thursday 19 October to Wednesday 18 November 2026",
  days: { from: "2026-10-19", to: "2026-11-18" },
  tasks_offered: [
    { name: "types", in_policy: true },
    { name: "old-types", in_policy: false },
  ],
  choices: { task: ["types", "old-types"], try: [1, 2] },
  message: null,
  confusions: DATA,
};

const TYPE_ATTEMPT = {
  ...ATTEMPT,
  id: 71,
  task: "types",
  type: "sentence_types",
  client: "younger",
  record: { settings: {} },
  answers: null,
  sentence_types: {
    last: {
      run: 2,
      expired: null,
      figures: { points: 1.5, pass_mark: 5, questions: 3, maximum: 8, wrong: 1, timeouts: 1, time_ms: 70_000, average_ms: 6000 },
      sentences: [
        {
          text: "Put on your boots.", type: "imperative", type_label: "Imperative", outcome: "correct", outcome_label: "Correct", points: 0.5,
          tries: [
            { choice: "exclamatory", label: "Exclamatory", right: false, points: 0, timeout: false, taken_ms: 4000 },
            { choice: "imperative", label: "Imperative", right: true, points: 0.5, timeout: false, taken_ms: 8000 },
          ],
        },
        {
          text: "We went skating.", type: "declarative", type_label: "Declarative", outcome: "timeout", outcome_label: "Timed out", points: 0,
          tries: [{ choice: null, label: null, right: null, points: 0, timeout: true, taken_ms: 30_000 }],
        },
      ],
    },
    expired: [
      {
        run: 1, expired: "Wednesday 18 November 2026, 15:00", figures: null,
        sentences: [
          {
            text: "Where is my hat?", type: "interrogative", type_label: "Interrogative", outcome: "correct", outcome_label: "Correct", points: 1,
            tries: [{ choice: "interrogative", label: "Interrogative", right: true, points: 1, timeout: false, taken_ms: 3000 }],
          },
        ],
      },
    ],
  },
};

function service() {
  return fakeService((call) => {
    if (call.path === "/parent/api/attempts/sentence-types") return { body: REPORT };
    if (call.path === "/parent/api/attempts/71") return { body: TYPE_ATTEMPT };
    if (call.path === "/parent/api/attempts/tasks/sentence_types/types") return { body: { ...TREND, task: { type: "sentence_types", name: "types", label: "sentence_types/types", in_policy: true }, facts: null } };
    return undefined;
  });
}

const asked = (calls: Call[]) => calls.filter((call) => call.path === "/parent/api/attempts/sentence-types").map((call) => call.search);

describe("the sentence types confusions addresses", () => {
  it("leaves filters out while everything is chosen, and names none and a pair", () => {
    expect(typeConfusionsAddress(VIEW, { task: ["types", "old-types"], try: ["1", "2"] }, REPORT)).toBe("/attempts/sentence-types?client=younger");
    expect(typeConfusionsAddress(VIEW, { task: [], try: ["2"] }, REPORT, [["from_part", "imperative"], ["to_part", "exclamatory"]])).toBe(
      "/attempts/sentence-types?client=younger&task=none&try=2&from_part=imperative&to_part=exclamatory",
    );
    expect(taskTypeConfusionsAddress("types", { ...VIEW, range: "past-week" })).toBe("/attempts/sentence-types?client=younger&range=past-week&task=types");
  });

  it("finds a cell's choices newest first, only on the tries kept", () => {
    expect(typePlacements(DATA, "imperative", "exclamatory").map(({ ask, try: number }) => [ask.attempt, number])).toEqual([[71, 1]]);
    expect(typePlacements({ ...DATA, asks: { "0": { ...DATA.asks["0"], kept: [2] } } }, "imperative", "exclamatory")).toEqual([]);
  });
});

describe("the sentence types confusions page", () => {
  it("draws the grid with each row's Right and a readout, and moves between cells with the arrow keys", async () => {
    const calls = service();
    renderPortal("/parent/attempts/sentence-types?client=younger&try=1");
    const grid = await screen.findByRole("table", { name: "Confusions" });
    expect(asked(calls)).toEqual(["?client=younger&try=1"]);
    expect(within(grid).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual(["Interrogative", "Exclamatory", "Imperative"]);
    expect(within(grid).getAllByRole("rowheader").map((cell) => cell.textContent)).toEqual(["InterrogativeRight 100%", "ImperativeRight 50%"]);
    const cell = within(grid).getByRole("link", { name: "Imperative put in Exclamatory: 1 of 2" });
    expect(cell.closest("td")).toHaveAttribute("data-level", "4");
    fireEvent.pointerEnter(cell);
    await waitFor(() => expect(document.querySelector(".facts-readout")).toHaveTextContent("Imperative chosen as Exclamatory: 1 of 2 Imperative choices"));
    cell.focus();
    fireEvent.keyDown(cell, { key: "ArrowUp" });
    expect(document.activeElement).toHaveAccessibleName("Interrogative put in Exclamatory: 0 of 1");
    expect(screen.getByLabelText("Key")).toHaveTextContent("Right: the type chosen is the sentence's type");
    expect(screen.queryByRole("button", { name: /^Pool/ })).toBeNull();
  });

  it("chooses a cell in the address without asking again, and lists its sentences, each opening its attempt", async () => {
    const calls = service();
    const { router } = renderPortal("/parent/attempts/sentence-types?client=younger");
    const grid = await screen.findByRole("table", { name: "Confusions" });
    await userEvent.click(within(grid).getByRole("link", { name: "Imperative put in Exclamatory: 1 of 2" }));
    await waitFor(() => expect(shown(router)).toBe("/parent/attempts/sentence-types?client=younger&from_part=imperative&to_part=exclamatory"));
    const list = await screen.findByRole("table", { name: "Imperative sentences chosen as Exclamatory" });
    expect(within(list).getByRole("link", { name: "Put on your boots." })).toHaveAttribute("href", "/parent/attempts/71");
    expect(within(list).getAllByRole("row")[1]).toHaveTextContent("1st");
    expect(asked(calls)).toHaveLength(1);
  });

  it("sends a Try choice to the service and keeps the chosen cell in the address", async () => {
    const calls = service();
    const { router } = renderPortal("/parent/attempts/sentence-types?client=younger&from_part=imperative&to_part=exclamatory");
    await screen.findByRole("table", { name: "Confusions" });
    await userEvent.click(screen.getByRole("button", { name: /^Try 1st/ }));
    await userEvent.click(screen.getByRole("option", { name: "1st" }));
    await waitFor(() => expect(shown(router)).toBe("/parent/attempts/sentence-types?client=younger&try=2&from_part=imperative&to_part=exclamatory"));
    await waitFor(() => expect(asked(calls)).toEqual(["?client=younger", "?client=younger&try=2"]));
  });

  it("says why it has nothing to show", async () => {
    fakeService((call) =>
      call.path === "/parent/api/attempts/sentence-types" ? { body: { ...REPORT, confusions: null, message: "No sentence types choices for younger in this period." } } : undefined,
    );
    renderPortal("/parent/attempts/sentence-types?client=younger");
    expect(await screen.findByText("No sentence types choices for younger in this period.")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Confusions" })).toBeNull();
  });

  it("is linked from a sentence types task's trend with only that task chosen", async () => {
    service();
    renderPortal("/parent/attempts/tasks/sentence_types/types?client=younger&range=past-week");
    expect(await screen.findByRole("link", { name: "Sentence types confusions" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/parent\/attempts\/sentence-types\?client=younger.*&task=types$/),
    );
  });
});

describe("a sentence types attempt's page", () => {
  it("shows the last run's summary, each sentence with its end mark and type, each try's type blue or red, and each expired run", async () => {
    service();
    renderPortal("/parent/attempts/71");
    const sentences = await screen.findByRole("list", { name: "Last run's sentences" });
    const summary = document.querySelector(".run-summary")!;
    expect(summary).toHaveTextContent("Points1.5 / 5 right");
    expect(summary).toHaveTextContent("Questions3 / 8");
    const first = within(sentences).getByRole("listitem", { name: "Sentence 1" });
    expect(first).toHaveTextContent("Put on your boots. (Imperative)");
    expect(within(within(first).getByRole("listitem", { name: "Try 1" })).getByText("Exclamatory")).toHaveAttribute("data-colour", "red");
    expect(within(within(first).getByRole("listitem", { name: "Try 2" })).getByText("Imperative")).toHaveAttribute("data-colour", "blue");
    expect(within(first).getByRole("listitem", { name: "Try 2" })).toHaveTextContent("0.5 points");
    expect(within(sentences).getByRole("listitem", { name: "Sentence 2" })).toHaveTextContent("We went skating. (Declarative)");
    expect(within(sentences).getByRole("listitem", { name: "Sentence 2" })).toHaveTextContent("Timeout");
    const expired = screen.getByRole("region", { name: "Run 1, expired Wednesday 18 November 2026, 15:00" });
    expect(expired).toHaveTextContent("Where is my hat? (Interrogative)");
  });
});

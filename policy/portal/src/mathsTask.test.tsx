import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mathsProblems, placeholders, settingProblems, type MathsData } from "./maths";
import { ATTEMPT, CHECK, TASKS, TODAY, fakeService, renderPortal, type Call, type Reply } from "./test/portal";

const COMMON = { pass_cooldown: "1", failure_cooldown: "", max_skips: "", max_passes: "", available_from: "", due_date: "" };
const SHARED = { timeout: "", correct_answers_required: "", minimum_questions: "", maximum_questions: "" };
const SOLUTIONS = {
  field: "solutions",
  options: [
    { id: "integer", label: "Integer" },
    { id: "fraction", label: "Fraction" },
    { id: "root", label: "Root" },
    { id: "decimal", label: "Decimal (2 places)" },
  ],
  chosen: ["integer", "fraction"],
};
const EQUATIONS: MathsData = {
  settings: { ...SHARED, timeout: "2m" },
  default_timeout: "3m",
  list: {
    field: "patterns",
    noun: "pattern",
    written: true,
    items: [
      { id: "brackets", label: "Brackets", example: "2(x+3)=14", kinds: ["integer", "fraction", "decimal"] },
      { id: "cube", label: "Cube", example: "x^3=27", kinds: ["integer", "root", "decimal"] },
      { id: "square", label: "Square", example: "x^2=49", kinds: ["integer", "fraction", "root", "decimal"] },
    ],
    chosen: [{ id: "brackets", weight: 3 }],
  },
  choices: [SOLUTIONS],
};
const EXPONENTS: MathsData = {
  settings: { ...SHARED, max_rules: "" },
  default_timeout: "3m",
  list: {
    field: "rules",
    noun: "rule",
    written: false,
    items: [
      { id: "product", label: "Product", example: "2^3\\cdot 2^4" },
      { id: "quotient", label: "Quotient", example: "\\frac{x^7}{x^2}" },
    ],
    chosen: [
      { id: "product", weight: 1 },
      { id: "quotient", weight: 1 },
    ],
  },
  choices: [
    {
      field: "bases",
      options: [
        { id: "numbers", label: "Numbers" },
        { id: "letters", label: "Letters" },
      ],
      chosen: ["numbers", "letters"],
    },
  ],
  max_rules: { default: 2, least: 1, most: 3 },
};
const INEQUALITIES: MathsData = {
  ...EQUATIONS,
  settings: { ...SHARED, answer_form: "" },
  list: { ...EQUATIONS.list, noun: "pattern", written: false, items: [{ id: "one_step", label: "One step", example: "x+3>5", kinds: ["integer", "fraction"] }], chosen: [{ id: "one_step", weight: 1 }] },
  answer_forms: [
    { id: "inequality", label: "Inequality" },
    { id: "interval", label: "Interval" },
    { id: "both", label: "Both, in two fields" },
  ],
  answer_form: "both",
};

function page(type: string, name: string, extra: Record<string, unknown>) {
  return { ...CHECK, name, type, version: "v1", fields: COMMON, today: TODAY, ...extra };
}

async function open(type: string, name: string, extra: Record<string, unknown>, handler?: (call: Call) => Reply | undefined) {
  const calls = fakeService((call) => {
    const answered = handler?.(call);
    if (answered) return answered;
    if (call.path === "/parent/api/tasks") return { body: { tasks: [...TASKS.tasks, { type, name }] } };
    return call.path === `/parent/api/tasks/${type}/${name}` && call.method === "GET" ? { body: page(type, name, extra) } : undefined;
  });
  renderPortal(`/parent/tasks/${type}/${name}`);
  await screen.findByRole("heading", { name });
  return calls;
}

const sentBody = (calls: Call[]) => calls.find((call) => call.method === "POST")!.body as Record<string, unknown>;
const DONE = (name: string) => (call: Call) => (call.method === "POST" ? { body: { message: `Saved ${name}.`, warnings: [] } } : undefined);

describe("an equations task page", () => {
  it("shows each pattern with a checkbox, its example question, and a weight, then the solution kinds and the settings", async () => {
    await open("equations", "lin", { maths: EQUATIONS });
    const table = screen.getByRole("table", { name: "Patterns" });
    expect(within(table).getByRole("checkbox", { name: "Brackets" })).toBeChecked();
    expect(within(table).getByRole("checkbox", { name: "Cube" })).not.toBeChecked();
    expect(within(table).getByRole("textbox", { name: "Brackets weight" })).toHaveValue("3");
    expect(within(table).getByRole("textbox", { name: "Cube weight" })).toBeDisabled();
    expect(within(table).getByRole("math", { name: "x^3=27" })).toBeInTheDocument();
    const kinds = screen.getByRole("group", { name: "Solution kinds" });
    expect(within(kinds).getByRole("checkbox", { name: "Integer" })).toBeChecked();
    expect(within(kinds).getByRole("checkbox", { name: "Root" })).not.toBeChecked();
    expect(screen.getByRole("textbox", { name: "Timeout" })).toHaveValue("2m");
    for (const name of ["Correct Answers Required", "Minimum Questions", "Maximum Questions"]) expect(screen.getByRole("textbox", { name })).toBeInTheDocument();
  });

  it("draws the example with the library when it is loaded", async () => {
    window.MathLive = { convertLatexToMarkup: (latex: string) => `<b class="drawn">${latex}</b>` };
    try {
      await open("equations", "lin", { maths: EQUATIONS });
      await waitFor(() => expect(document.querySelector(".maths[data-drawn] .drawn")).not.toBeNull());
    } finally {
      delete window.MathLive;
    }
  });

  it("shows 3m as the empty Timeout and saves the checked patterns with their weights and the chosen kinds", async () => {
    const calls = await open("equations", "lin", { maths: { ...EQUATIONS, settings: SHARED } }, DONE("lin"));
    expect(screen.getByRole("textbox", { name: "Timeout" })).toHaveAttribute("placeholder", "3m");
    await userEvent.click(screen.getByRole("checkbox", { name: "Square" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Square weight" }), "{Backspace}2");
    await userEvent.click(screen.getByRole("checkbox", { name: "Root" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Maximum Questions" }), "12");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    expect(sentBody(calls)).toMatchObject({
      version: "v1",
      patterns: [
        { id: "brackets", weight: "3" },
        { id: "square", weight: "2" },
      ],
      solutions: ["integer", "fraction", "root"],
      settings: { maximum_questions: "12" },
    });
  });

  it("saves with Ctrl+S, and asks before leaving with unsaved changes", async () => {
    const calls = await open("equations", "lin", { maths: EQUATIONS }, DONE("lin"));
    await userEvent.click(screen.getByRole("checkbox", { name: "Square" }));
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    await userEvent.click(screen.getByRole("checkbox", { name: "Cube" }));
    await userEvent.click(screen.getByRole("link", { name: /^Attempts/ }));
    expect(await screen.findByRole("alertdialog", { name: "Leave this page?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Stay" }));
    expect(screen.getByRole("heading", { name: "lin" })).toBeInTheDocument();
  });

  it("shows the load error under the solution kinds when none is chosen, and blocks Save", async () => {
    await open("equations", "lin", { maths: EQUATIONS });
    const kinds = within(screen.getByRole("group", { name: "Solution kinds" }));
    await userEvent.click(kinds.getByRole("checkbox", { name: "Integer" }));
    await userEvent.click(kinds.getByRole("checkbox", { name: "Fraction" }));
    expect(screen.getByText("solutions: must be a list of one or more of integer, fraction, root, decimal")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("names the pattern that cannot give the chosen kinds", async () => {
    await open("equations", "lin", { maths: EQUATIONS });
    await userEvent.click(screen.getByRole("checkbox", { name: "Cube" }));
    await userEvent.click(within(screen.getByRole("group", { name: "Solution kinds" })).getByRole("checkbox", { name: "Integer" }));
    expect(screen.getByText("patterns entry 2: cube cannot give fraction solutions. It gives integer, root, decimal")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("shows the field's load error under a timeout or count out of range and blocks Save", async () => {
    await open("equations", "lin", { maths: EQUATIONS });
    await userEvent.clear(screen.getByRole("textbox", { name: "Timeout" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Timeout" }), "5");
    expect(screen.getByText("timeout: must be a duration such as 10s or 7500ms, not a bare number")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Maximum Questions" }), "51");
    expect(screen.getByText("maximum_questions: must be a whole number from 1 to 50")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await userEvent.clear(screen.getByRole("textbox", { name: "Maximum Questions" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Maximum Questions" }), "8");
    await userEvent.type(screen.getByRole("textbox", { name: "Minimum Questions" }), "9");
    expect(screen.getByText("minimum_questions: must be a whole number from 1 to 8 (maximum_questions)")).toBeInTheDocument();
  });

  it("shows a refusal from the service in the status bar", async () => {
    await open("equations", "lin", { maths: EQUATIONS }, (call) =>
      call.method === "POST" ? { status: 400, body: { error: "This save would leave the policy unable to load, so nothing was saved." } } : undefined,
    );
    await userEvent.click(screen.getByRole("checkbox", { name: "Square" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/unable to load/)).toBeInTheDocument();
  });
});

describe("an exponents task page", () => {
  it("shows its rules, then bases and Max Rules with 2 as its placeholder, then the question fields, and saves a change", async () => {
    const calls = await open("exponents", "laws", { maths: EXPONENTS }, DONE("laws"));
    const table = screen.getByRole("table", { name: "Rules" });
    expect(within(table).getByRole("checkbox", { name: "Product" })).toBeChecked();
    expect(within(table).getByRole("math", { name: "\\frac{x^7}{x^2}" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Bases" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Max Rules" })).toHaveAttribute("placeholder", "2");
    await userEvent.click(within(table).getByRole("checkbox", { name: "Quotient" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Max Rules" }), "3");
    await userEvent.click(within(screen.getByRole("group", { name: "Bases" })).getByRole("checkbox", { name: "Numbers" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    expect(sentBody(calls)).toMatchObject({ rules: [{ id: "product", weight: "1" }], bases: ["letters"], settings: { max_rules: "3" } });
  });

  it("refuses a Max Rules outside 1 to 3", async () => {
    await open("exponents", "laws", { maths: EXPONENTS });
    await userEvent.type(screen.getByRole("textbox", { name: "Max Rules" }), "4");
    expect(screen.getByText("max_rules: must be a whole number from 1 to 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("refuses no rule and no base", async () => {
    await open("exponents", "laws", { maths: EXPONENTS });
    await userEvent.click(screen.getByRole("checkbox", { name: "Product" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Quotient" }));
    expect(screen.getByText("rules: must be a list of one or more rules. Use product, quotient")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
});

describe("an inequalities task page", () => {
  it("shows its patterns, solution kinds and Answer Form, and saves the form", async () => {
    const calls = await open("inequalities", "signs", { maths: INEQUALITIES }, DONE("signs"));
    expect(screen.getByRole("table", { name: "Patterns" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Solution kinds" })).toBeInTheDocument();
    const form = screen.getByRole("combobox", { name: "Answer Form" });
    expect(form).toHaveValue("both");
    await userEvent.selectOptions(form, "interval");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    expect(sentBody(calls)).toMatchObject({ settings: { answer_form: "interval" } });
  });
});

describe("a word problems task page", () => {
  const WORD = {
    settings: { ...SHARED },
    pools: ["Grade 9"],
    available: [
      { id: "grade-9", name: "Grade 9", sentences: 4 },
      { id: "spare", name: "Spare", sentences: 2 },
    ],
  };

  it("shows Pools, a 3m timeout placeholder, and the settings as the capitalisation page does", async () => {
    await open("word_problems", "problems", { word_problems: WORD });
    expect(screen.getByRole("button", { name: "Pools Grade 9" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Timeout" })).toHaveAttribute("placeholder", "3m");
    expect(screen.getByRole("textbox", { name: "Maximum Questions" })).toHaveAttribute("placeholder", "4");
    expect(screen.getByRole("link", { name: "Edit Grade 9" })).toHaveAttribute("href", "/parent/assets/word-problem-pools/grade-9");
    expect(screen.getByRole("status")).toHaveTextContent("1 pool. 4 problems.");
  });

  it("saves the chosen pools and settings with no filter or help points", async () => {
    const calls = await open("word_problems", "problems", { word_problems: WORD }, DONE("problems"));
    await userEvent.type(screen.getByRole("textbox", { name: "Timeout" }), "4m");
    await userEvent.click(screen.getByRole("button", { name: /^Pools/ }));
    await userEvent.click(within(screen.getByRole("listbox", { name: "Pools" })).getByRole("option", { name: "Spare" }));
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    const sent = sentBody(calls);
    expect(sent).toMatchObject({ pools: ["Grade 9", "Spare"], settings: { timeout: "4m" } });
    expect(sent).not.toHaveProperty("parts_of_speech");
    expect(sent).not.toHaveProperty("help_points");
  });
});

describe("the new task page", () => {
  it("offers the four maths types", async () => {
    fakeService((call) =>
      call.path === "/parent/api/new-task"
        ? {
            body: {
              types: ["arithmetic", "equations", "exponents", "inequalities", "word_problems"],
              clients: ["younger"],
              fields: COMMON,
              today: TODAY,
            },
          }
        : undefined,
    );
    renderPortal("/parent/new-task");
    const type = await screen.findByRole("combobox", { name: "Type" });
    expect(within(type).getAllByRole("option").map((option) => option.textContent)).toEqual(
      expect.arrayContaining(["equations", "exponents", "inequalities", "word_problems"]),
    );
  });

  it("lists the maths tasks in the Task Administration sidebar with the others", async () => {
    await open("equations", "lin", { maths: EQUATIONS });
    await userEvent.click(screen.getByRole("button", { name: /Task Administration/ }));
    expect(await screen.findAllByRole("link", { name: "lin" })).not.toHaveLength(0);
  });
});

describe("the checks", () => {
  it("work out the empty fields' placeholders from the others", () => {
    expect(placeholders({}, SHARED, "3m")).toEqual({ timeout: "3m", correct_answers_required: "7", minimum_questions: "7", maximum_questions: "10" });
    expect(placeholders({ maximum_questions: "5" }, SHARED, "3m")).toMatchObject({ correct_answers_required: "5", minimum_questions: "5" });
    expect(placeholders({ correct_answers_required: "4" }, SHARED, "3m")).toMatchObject({ minimum_questions: "4" });
  });

  it("take an empty field as its default and name a bad one", () => {
    expect(settingProblems(SHARED, {})).toEqual({});
    expect(settingProblems(SHARED, { timeout: "0s" }).timeout).toBe("timeout: must be longer than zero");
    expect(settingProblems(SHARED, { timeout: "ten" }).timeout).toBe("timeout: must be a duration such as 10s or 7500ms");
    expect(settingProblems(SHARED, { correct_answers_required: "11" }).correct_answers_required).toBe(
      "correct_answers_required: must be a whole number from 1 to 10 (maximum_questions)",
    );
  });

  it("leave a list the file omits alone when only the solution kinds change, until it is changed", () => {
    const omitted = { ...EQUATIONS, list: { ...EQUATIONS.list, written: false, chosen: [{ id: "cube", weight: 1 }] } };
    expect(mathsProblems(omitted, { items: {}, choices: { solutions: ["fraction"] } }, {})).toEqual({});
    expect(Object.keys(mathsProblems(omitted, { items: { cube: { on: true, weight: "2" } }, choices: { solutions: ["fraction"] } }, {}))).toEqual(["patterns"]);
  });
});

describe("a maths attempt page", () => {
  const tryOf = (extra: Record<string, unknown>) => ({
    verdict: "wrong",
    verdict_label: "Wrong",
    hint: "",
    points: 0,
    timeout: false,
    taken_ms: 5000,
    answers: [],
    ...extra,
  });
  const FIGURES = { points: 1.5, pass_mark: 2, questions: 2, maximum: 5, wrong: 1, timeouts: 0, time_ms: 30000, average_ms: 15000 };
  const EQ_ATTEMPT = {
    ...ATTEMPT,
    task: "lin",
    type: "equations",
    maths: {
      last: {
        run: 2,
        expired: null,
        figures: FIGURES,
        questions: [
          {
            layout: "maths",
            pattern: "square",
            latex: "x^2=49",
            prompt: "Solve for x. Write exact answers.",
            outcome: "correct",
            outcome_label: "Correct",
            points: 0.5,
            allowed_ms: 180000,
            answers: [{ label: "x =", latex: "7" }],
            tries: [
              tryOf({ hint: "You have 1 correct solution, and there are more.", answers: [{ label: "", latex: "-7" }], taken_ms: 4000 }),
              tryOf({ verdict: "form", verdict_label: "Right value, wrong form", hint: "Simplify.", answers: [{ label: "", latex: "\\frac{14}{2}" }], taken_ms: 9000 }),
              tryOf({ verdict: "right", verdict_label: "Right", points: 0.25, answers: [{ label: "", latex: "7" }], taken_ms: 12000 }),
            ],
            steps: [
              { note: "Take the square root of both sides", latex: "x=\\pm 7" },
              { note: "Both solutions work", latex: "" },
            ],
          },
          {
            layout: "maths",
            pattern: "square",
            latex: "x^2=25",
            prompt: "",
            outcome: "timeout",
            outcome_label: "Timed out",
            points: 0,
            allowed_ms: 180000,
            answers: [{ label: "x =", latex: "5" }],
            tries: [tryOf({ timeout: true, verdict_label: "No answer", taken_ms: 180000 })],
            steps: [],
          },
        ],
      },
      expired: [{ run: 1, expired: "Monday 2 November 2026, 16:30", figures: { ...FIGURES, points: 0 }, questions: [] }],
    },
  };

  async function openAttempt(body: unknown, handler?: (call: Call) => Reply | undefined) {
    const calls = fakeService((call) => handler?.(call) ?? (call.path === "/parent/api/attempts/42" ? { body } : undefined));
    renderPortal("/parent/attempts/42");
    await screen.findByRole("heading", { name: "Last run" });
    return calls;
  }

  it("shows the last run's figures, then each question with every try's verdict, hint, points and time", async () => {
    await openAttempt(EQ_ATTEMPT);
    expect(screen.getByText("1.5 / 2 right")).toBeInTheDocument();
    expect(screen.getAllByText("2 / 5").length).toBeGreaterThan(0);
    const first = within(screen.getByRole("listitem", { name: "Question 1" }));
    expect(first.getByRole("math", { name: "x^2=49" })).toBeInTheDocument();
    expect(first.getByText("Solve for x. Write exact answers.")).toBeInTheDocument();
    const second = within(first.getByRole("listitem", { name: "Try 2" }));
    expect(second.getByText("Right value, wrong form")).toBeInTheDocument();
    expect(second.getByRole("math", { name: "\\frac{14}{2}" })).toBeInTheDocument();
    expect(second.getByText("Simplify.")).toBeInTheDocument();
    expect(second.getByText("9.0 s")).toBeInTheDocument();
    const third = within(first.getByRole("listitem", { name: "Try 3" }));
    expect(third.getByText("Right")).toBeInTheDocument();
    expect(third.getByText("0.25 points")).toBeInTheDocument();
    expect(within(first.getByRole("listitem", { name: "Try 1" })).getByText("Wrong")).toBeInTheDocument();
    const timeout = within(screen.getByRole("listitem", { name: "Question 2" }));
    expect(timeout.getByText("Timeout")).toBeInTheDocument();
    expect(timeout.getAllByText("Timed out")).not.toHaveLength(0);
  });

  it("opens a worked solution with its steps, and shows the stored record and the expired run", async () => {
    await openAttempt(EQ_ATTEMPT);
    const first = within(screen.getByRole("listitem", { name: "Question 1" }));
    expect(first.queryByText("Take the square root of both sides")).not.toBeInTheDocument();
    await userEvent.click(first.getByRole("button", { name: "Worked solution" }));
    expect(await first.findByText(/Take the square root of both sides/)).toBeInTheDocument();
    expect(first.getByRole("math", { name: "x=\\pm 7" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Run 1, expired Monday 2 November 2026, 16:30" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stored record" })).toBeInTheDocument();
  });

  it("shows a word problem's variables with the quantity each stands for, and his equations, for each try", async () => {
    await openAttempt({
      ...ATTEMPT,
      task: "words",
      type: "word_problems",
      maths: {
        last: {
          run: 1,
          expired: null,
          figures: FIGURES,
          questions: [
            {
              layout: "word",
              pattern: "word_problem",
              latex: "Eason has 16 coins.",
              prompt: "",
              text: "Eason has 16 coins.",
              outcome: "correct",
              outcome_label: "Correct",
              points: 1,
              allowed_ms: 540000,
              answers: [{ label: "Zoe's coins (coins)", latex: "22" }],
              right_model: { variables: [{ letter: "d", name: "Eason's dimes" }], equations: ["10d=100"] },
              tries: [
                tryOf({
                  verdict: "right",
                  verdict_label: "Right",
                  points: 1,
                  variables: [{ letter: "d", name: "Eason's dimes" }],
                  equations: ["10d+25(16-d)=20d"],
                  answers: [{ label: "", latex: "22" }],
                }),
              ],
              steps: [{ note: "Let d be Eason's dimes", latex: "d=10" }],
            },
          ],
        },
        expired: [],
      },
    });
    const only = within(screen.getByRole("listitem", { name: "Try 1" }));
    expect(only.getByText(/Eason's dimes/)).toBeInTheDocument();
    expect(only.getByRole("math", { name: "d" })).toBeInTheDocument();
    expect(only.getByRole("math", { name: "10d+25(16-d)=20d" })).toBeInTheDocument();
    expect(screen.getByText("Eason has 16 coins.")).toBeInTheDocument();
  });

  it("shows an attempt in progress with a question not answered yet", async () => {
    await openAttempt({
      ...EQ_ATTEMPT,
      summary: [{ label: "Outcome", value: "In progress" }],
      maths: {
        last: {
          run: 1,
          expired: null,
          figures: { ...FIGURES, questions: 0, points: 0, wrong: 0 },
          questions: [{ ...EQ_ATTEMPT.maths.last.questions[0], outcome: null, outcome_label: "Not answered yet", points: 0, tries: [] }],
        },
        expired: [],
      },
    });
    expect(screen.getAllByText("Not answered yet").length).toBeGreaterThan(0);
  });
});

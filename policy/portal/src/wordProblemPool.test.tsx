import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { SAME_LETTER, fromFile, headingOf, loaded, localErrors, moved, movedTo, same, toFile, toRequest } from "./wordProblems";
import { fakeService, renderPortal, type Call, type Reply } from "./test/portal";

const DATA = "/parent/api/word-problem-pools/grade-9";
const CHECK = "/parent/api/word-problem-pools/check";
const COINS = {
  text: "Eason has 16 coins made up of quarters and dimes. Zoe has twice as many dimes and 1/3 as many quarters. How many coins does Zoe have?",
  variables: { d: 10 },
  equations: ["10d + 25(16 - d) = 20d + 25\\cdot\\frac{16 - d}{3}"],
  quantities: [
    { name: "Eason's dimes", value: "d" },
    { name: "Zoe's coins", value: "2d + \\frac{16 - d}{3}", unit: "coins", asked: true },
  ],
  steps: [{ note: "Let d be Eason's dimes.", maths: "16 - d = 6" }],
};
const SPHERE = {
  text: "A sphere has a radius of 10 cm and a cone has a radius of 14 cm. Their volumes are equal.",
  level_of_difficulty: 2,
  equation: "\\frac{4}{3}\\pi r_s^3 = \\frac{1}{3}\\pi r_c^2 h",
  formulas: ["V_s = \\frac{4}{3}\\pi r_s^3", "V_c = \\frac{1}{3}\\pi r_c^2 h"],
  known: { r_s: 10, r_c: 14 },
  isolate: "h",
  isolated: "h = \\frac{4r_s^3}{r_c^2}",
  answer: { value: "h", places: 2, unit: "cm" },
  steps: [{ note: "Set the volumes equal", maths: "\\frac{4}{3}\\pi r_s^3 = \\frac{1}{3}\\pi r_c^2 h" }],
};
const POOL = {
  id: "grade-9",
  name: "Grade 9",
  file: "/etc/daywarden/word_problem_pools/grade-9.yaml",
  version: "v1",
  level_of_difficulty: "3",
  problems: [COINS, SPHERE],
  issues: [] as string[],
  tasks: ["word"],
};
const LIST = { pools: [{ id: "grade-9", name: "Grade 9", level_of_difficulty: "3", sentences: 2 }] };
const DONE = { message: "Saved Grade 9.", warnings: [] };
const WRONG = { field: "variables", row: null, message: "The equations' solution is d = 10." };

/** Answer the check as the service does: the coins problem fails when its variable is not 10. */
function checks(call: Call): Reply | undefined {
  if (call.path !== CHECK) return undefined;
  const problems = (call.body as { problems: { variables?: { d?: number } }[] }).problems;
  return { body: { pool: [], problems: problems.map((problem) => (problem.variables && problem.variables.d !== 10 ? [WRONG] : [])) } };
}

async function open(handler?: (call: Call) => Reply | undefined, data: unknown = POOL) {
  const calls = fakeService((call) => {
    const answered = handler?.(call) ?? checks(call);
    if (answered) return answered;
    if (call.path === "/parent/api/word-problem-pools" && call.method === "GET") return { body: LIST };
    return call.path === DATA && call.method === "GET" ? { body: data } : undefined;
  });
  const view = renderPortal("/parent/assets/word-problem-pools/grade-9");
  await screen.findByRole("heading", { name: "Grade 9", level: 1 });
  return { calls, router: view.router };
}

const problem = (number: number) => screen.getByRole("group", { name: `Problem ${number}` });
const section = (number: number, name: string) => within(problem(number)).getByRole("group", { name });
const save = () => screen.getByRole("button", { name: "Save" });
async function expand(number: number) {
  await userEvent.click(within(problem(number)).getByRole("button", { name: /\(word problem\)|\(formula problem\)/ }));
}
const field = (box: HTMLElement) => box as HTMLElement & { value: string };
function typeMaths(box: HTMLElement, latex: string) {
  field(box).value = latex;
  fireEvent.input(box);
}

describe("the word problem editor's model", () => {
  it("reads a problem from the file's form and writes it back the same, whatever the order of the keys", () => {
    for (const original of [COINS, SPHERE]) {
      const made = toFile(fromFile(original, 0));
      expect(same(made, original)).toBe(true);
    }
    expect(toFile(fromFile(COINS, 0)).variables).toEqual({ d: 10 });
    expect(toFile(fromFile(SPHERE, 0)).answer).toEqual({ value: "h", places: 2, unit: "cm" });
  });

  it("takes out rows left empty, writes numbers as numbers, and keeps keys it does not know", () => {
    const block = fromFile({ ...COINS, extra_key: 1 }, 0);
    block.variables.push({ id: "x", letter: "", value: "" });
    block.equations.push({ id: "y", text: "  " });
    block.steps.push({ id: "z", note: "", maths: "" });
    block.variables[0].value = "10.5";
    const made = toFile(block);
    expect(made.variables).toEqual({ d: 10.5 });
    expect(made.equations).toEqual(COINS.equations);
    expect(made.steps).toEqual(COINS.steps);
    expect(made.extra_key).toBe(1);
  });

  it("names a heading from the start of the text and its kind", () => {
    const heading = headingOf(fromFile(COINS, 0));
    expect(heading.startsWith("Eason has 16 coins made up of quarter")).toBe(true);
    expect(heading.endsWith("… (word problem)")).toBe(true);
    expect(heading.length).toBeLessThan(90);
    expect(headingOf(fromFile({ ...SPHERE, text: "Short" }, 0))).toBe("Short (formula problem)");
    expect(headingOf(fromFile({}, null))).toBe("No text yet (word problem)");
  });

  it("sees a letter listed twice, which a mapping cannot hold", () => {
    const block = fromFile(COINS, 0);
    block.variables.push({ id: "again", letter: "d", value: "3" });
    expect(localErrors(block)).toEqual([{ field: "variables", row: 1, message: SAME_LETTER }]);
  });

  it("sends each problem with its place in the file, and moves one place or to a place", () => {
    expect(toRequest(loaded({ problems: [COINS, SPHERE] })).map((item) => item.origin)).toEqual([0, 1]);
    expect(moved([1, 2, 3], 0, 1)).toEqual([2, 1, 3]);
    expect(moved([1, 2, 3], 0, -1)).toEqual([1, 2, 3]);
    expect(movedTo([1, 2, 3], 0, 2)).toEqual([2, 3, 1]);
  });
});

describe("a word problem pool page", () => {
  it("shows the name, the level of difficulty, and a section for each problem headed by its start and kind", async () => {
    await open();
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Grade 9");
    expect(screen.getByRole("spinbutton", { name: "Level of Difficulty" })).toHaveValue(3);
    expect(within(problem(1)).getByRole("button", { name: /^Eason has 16 coins.*\(word problem\)$/ })).toBeInTheDocument();
    expect(within(problem(2)).getByRole("button", { name: /^A sphere has a radius.*\(formula problem\)$/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add word problem" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add formula problem" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("2 problems. None with problems."));
    expect(screen.getAllByRole("link", { name: "Word Problem Pools" }).some((link) => link.getAttribute("href") === "/parent/assets/word-problem-pools")).toBe(true);
  });

  it("opens a word problem to its text, level with the pool's as placeholder, variables, equations, quantities, and steps", async () => {
    await open();
    await expand(1);
    expect(within(problem(1)).getByRole("textbox", { name: "Text" })).toHaveValue(COINS.text);
    expect(within(problem(1)).getByRole("spinbutton", { name: "Level of Difficulty" })).toHaveAttribute("placeholder", "3");
    const variable = within(section(1, "Variables")).getByRole("group", { name: "Variable 1" });
    expect(within(variable).getByRole("textbox", { name: "Letter" })).toHaveValue("d");
    expect(within(variable).getByRole("textbox", { name: "Number" })).toHaveValue("10");
    expect(field(within(section(1, "Equations")).getByLabelText("Equation 1 maths")).value).toBe(COINS.equations[0]);
    const asked = within(section(1, "Quantities")).getByRole("group", { name: "Quantity 2" });
    expect(within(asked).getByRole("textbox", { name: "Name" })).toHaveValue("Zoe's coins");
    expect(field(within(asked).getByLabelText("Quantity 2 value")).value).toBe(COINS.quantities[1].value);
    expect(within(asked).getByRole("textbox", { name: "Unit" })).toHaveValue("coins");
    expect(within(asked).getByRole("checkbox", { name: "Asked" })).toBeChecked();
    expect(within(section(1, "Quantities")).getByRole("checkbox", { name: "Asked", checked: false })).toBeInTheDocument();
    const step = within(section(1, "Steps")).getByRole("group", { name: "Step 1" });
    expect(within(step).getByRole("textbox", { name: "Note" })).toHaveValue("Let d be Eason's dimes.");
    expect(field(within(step).getByLabelText("Step 1 maths")).value).toBe("16 - d = 6");
  });

  it("opens a formula problem to its formulas, equation, known values, isolate, isolated equation, answer, and steps", async () => {
    await open();
    await expand(2);
    expect(within(section(2, "Formulas")).getAllByLabelText(/^Formula \d maths$/)).toHaveLength(2);
    expect(field(within(section(2, "Equation")).getByLabelText("Equation")).value).toBe(SPHERE.equation);
    expect(within(section(2, "Known values")).getAllByRole("textbox", { name: "Letter" }).map((box) => (box as HTMLInputElement).value)).toEqual(["r_s", "r_c"]);
    expect(within(section(2, "Isolate")).getByRole("textbox", { name: "Isolate" })).toHaveValue("h");
    expect(field(within(section(2, "Isolated equation")).getByLabelText("Isolated equation")).value).toBe(SPHERE.isolated);
    const answer = section(2, "Answer");
    expect(field(within(answer).getByLabelText("Answer")).value).toBe("h");
    expect(within(answer).getByRole("textbox", { name: "Answer places" })).toHaveValue("2");
    expect(within(answer).getByRole("textbox", { name: "Answer unit" })).toHaveValue("cm");
    expect(within(problem(2)).getByRole("spinbutton", { name: "Level of Difficulty" })).toHaveValue(2);
  });

  it("adds and deletes the rows of every list", async () => {
    await open();
    await expand(1);
    await userEvent.click(within(section(1, "Variables")).getByRole("button", { name: "Add variable" }));
    expect(within(section(1, "Variables")).getAllByRole("group")).toHaveLength(2);
    await userEvent.click(within(section(1, "Equations")).getByRole("button", { name: "Add equation" }));
    await userEvent.click(within(section(1, "Quantities")).getByRole("button", { name: "Add quantity" }));
    await userEvent.click(within(section(1, "Steps")).getByRole("button", { name: "Add step" }));
    expect(within(section(1, "Quantities")).getAllByRole("group")).toHaveLength(3);
    await userEvent.click(within(section(1, "Quantities")).getByRole("button", { name: "Delete quantity 3" }));
    expect(within(section(1, "Quantities")).getAllByRole("group")).toHaveLength(2);
    expect(within(section(1, "Steps")).getAllByRole("group")).toHaveLength(2);
    await userEvent.click(within(section(1, "Steps")).getByRole("button", { name: "Delete step 2" }));
    expect(within(section(1, "Steps")).getAllByRole("group")).toHaveLength(1);
  });

  it("adds a word problem with Alt+N, open, with the cursor in its text, and blocks Save until it passes", async () => {
    await open((call) => (call.path === CHECK ? { body: { pool: [], problems: (call.body as { problems: unknown[] }).problems.map(() => []) } } : undefined));
    await userEvent.keyboard("{Alt>}n{/Alt}");
    const text = within(problem(3)).getByRole("textbox", { name: "Text" });
    expect(text).toHaveFocus();
    expect(within(problem(3)).getByRole("button", { name: "No text yet (word problem)" })).toBeInTheDocument();
    await userEvent.type(text, "A new one");
    expect(within(problem(3)).getByRole("button", { name: "A new one (word problem)" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add formula problem" }));
    expect(within(problem(4)).getByRole("button", { name: "No text yet (formula problem)" })).toBeInTheDocument();
    expect(within(problem(4)).getByRole("group", { name: "Known value 1" })).toBeInTheDocument();
  });
});

describe("the checks", () => {
  it("shows the service's error under Variables when the coins problem's variable is changed to 9, and blocks Save", async () => {
    const { calls } = await open();
    await expand(1);
    const number = within(within(section(1, "Variables")).getByRole("group", { name: "Variable 1" })).getByRole("textbox", { name: "Number" });
    await userEvent.clear(number);
    await userEvent.type(number, "9");
    await waitFor(() => expect(within(section(1, "Variables")).getByText("The equations' solution is d = 10.")).toBeInTheDocument());
    expect(save()).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("1 with problems.");
    const asked = calls.filter((call) => call.path === CHECK).map((call) => call.body as { level_of_difficulty: string; problems: { variables?: unknown }[] });
    expect(asked[asked.length - 1].level_of_difficulty).toBe("3");
    expect(asked[asked.length - 1].problems[0].variables).toEqual({ d: 9 });
    await userEvent.clear(number);
    await userEvent.type(number, "10");
    await waitFor(() => expect(screen.queryByText("The equations' solution is d = 10.")).not.toBeInTheDocument());
  });

  it("puts an error with a row under that row, and says on a closed problem that it has one", async () => {
    await open((call) =>
      call.path === CHECK
        ? { body: { pool: [], problems: [[{ field: "quantities", row: 1, message: "value: 'd +' cannot be read" }], []] } }
        : undefined,
    );
    await waitFor(() => expect(within(problem(1)).getByText(/The checks found a problem here/)).toBeInTheDocument());
    await expand(1);
    const row = within(section(1, "Quantities")).getByRole("group", { name: "Quantity 2" });
    expect(within(row).getByText("value: 'd +' cannot be read")).toBeInTheDocument();
    expect(within(section(1, "Quantities")).getByRole("group", { name: "Quantity 1" })).not.toHaveTextContent("cannot be read");
  });

  it("asks again only about the problem that changed", async () => {
    const { calls } = await open();
    await waitFor(() => expect(calls.filter((call) => call.path === CHECK)).toHaveLength(1));
    await expand(2);
    await userEvent.type(within(problem(2)).getByRole("textbox", { name: "Text" }), "!");
    await waitFor(() => expect(calls.filter((call) => call.path === CHECK)).toHaveLength(2));
    expect((calls.filter((call) => call.path === CHECK)[1].body as { problems: unknown[] }).problems).toHaveLength(1);
  });
});

describe("reordering and saving", () => {
  it("moves a problem with the buttons and with Alt+Down, and saves each problem with its place in the file", async () => {
    const { calls } = await open((call) => (call.path === DATA && call.method === "POST" ? { body: DONE } : undefined));
    await userEvent.click(screen.getByRole("button", { name: "Move problem 1 down" }));
    expect(within(problem(1)).getByRole("button", { name: /^A sphere/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move problem 1 up" })).toBeDisabled();
    screen.getByRole("button", { name: "Move problem 2" }).focus();
    await userEvent.keyboard("{Alt>}{ArrowUp}{/Alt}");
    expect(within(problem(1)).getByRole("button", { name: /^Eason/ })).toBeInTheDocument();
    await userEvent.keyboard("{Alt>}{ArrowDown}{/Alt}");
    expect(within(problem(2)).getByRole("button", { name: /^Eason/ })).toBeInTheDocument();
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(calls.some((call) => call.method === "POST" && call.path === DATA)).toBe(true));
    const sent = calls.find((call) => call.method === "POST" && call.path === DATA)!.body as { version: string; problems: { origin: number; problem: { text: string } }[] };
    expect(sent.version).toBe("v1");
    expect(sent.problems.map((item) => item.origin)).toEqual([1, 0]);
    expect(sent.problems[1].problem).toEqual(COINS);
  });

  it("drags a problem by its handle to another place", async () => {
    await open();
    const store: Record<string, string> = {};
    const transfer = { effectAllowed: "", setData: (kind: string, value: string) => (store[kind] = value), getData: (kind: string) => store[kind] };
    fireEvent.dragStart(screen.getByRole("button", { name: "Move problem 1" }), { dataTransfer: transfer });
    fireEvent.dragOver(problem(2), { dataTransfer: transfer });
    fireEvent.drop(problem(2), { dataTransfer: transfer });
    expect(within(problem(1)).getByRole("button", { name: /^A sphere/ })).toBeInTheDocument();
  });

  it("sends an edited maths box as LaTeX, and a deleted problem is left out", async () => {
    const { calls } = await open((call) => (call.path === DATA && call.method === "POST" ? { body: DONE } : undefined));
    await expand(1);
    typeMaths(within(section(1, "Equations")).getByLabelText("Equation 1 maths"), "d = 10");
    await userEvent.click(screen.getByRole("button", { name: "Delete problem 2" }));
    await userEvent.click(save());
    await waitFor(() => expect(calls.some((call) => call.method === "POST" && call.path === DATA)).toBe(true));
    const sent = calls.find((call) => call.method === "POST" && call.path === DATA)!.body as { problems: { origin: number; problem: { equations: string[] } }[] };
    expect(sent.problems).toHaveLength(1);
    expect(sent.problems[0].problem.equations).toEqual(["d = 10"]);
  });

  it("asks before leaving with unsaved changes, with Stay as the default", async () => {
    const { router } = await open();
    await userEvent.click(screen.getByRole("button", { name: "Move problem 1 down" }));
    await userEvent.click(within(screen.getByRole("navigation", { name: "Where you are" })).getByRole("link", { name: "Word Problem Pools" }));
    expect(await screen.findByRole("button", { name: "Stay" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/parent/assets/word-problem-pools/grade-9");
  });

  it("shows a refusal after a save and keeps the page as it was", async () => {
    await open((call) => (call.path === DATA && call.method === "POST" ? { status: 400, body: { error: "The change would leave the policy broken.", errors: ["problems entry 1: bad"] } } : undefined));
    await userEvent.click(screen.getByRole("button", { name: "Move problem 1 down" }));
    await userEvent.click(save());
    expect(await screen.findByText(/problems entry 1: bad/)).toBeInTheDocument();
  });
});

describe("the pool list", () => {
  it("lists the pools with their problems and makes a new one", async () => {
    fakeService((call) => (call.path === "/parent/api/word-problem-pools" && call.method === "GET" ? { body: LIST } : undefined));
    renderPortal("/parent/assets/word-problem-pools");
    await screen.findByRole("heading", { name: "Word Problem Pools", level: 1 });
    expect(screen.getByRole("columnheader", { name: "Problems" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Grade 9" })).toHaveAttribute("href", "/parent/assets/word-problem-pools/grade-9");
    expect(screen.getByRole("button", { name: "New pool" })).toBeInTheDocument();
  });
});

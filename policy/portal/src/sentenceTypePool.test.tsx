import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { TWICE, blocked, blocksChanged, countsText, endMarkProblem, loaded, newBlock, pasteInto, problems, toRequest, type TypedPoolData } from "./sentenceTypes";
import { fakeService, renderPortal, type Call, type Reply } from "./test/portal";

const DATA = "/parent/api/sentence-type-pools/winter";
const SENTENCES: TypedPoolData["sentences"] = {
  declarative: [{ text: "The bus is late.", level_of_difficulty: "" }],
  interrogative: [{ text: "Where is my hat?", level_of_difficulty: "2" }],
  exclamatory: [],
  imperative: [{ text: "Put on your boots.", level_of_difficulty: "" }],
};
const POOL = {
  id: "winter",
  name: "Winter",
  file: "/etc/daywarden/sentence_type_pools/winter.yaml",
  version: "v1",
  level_of_difficulty: "1.5",
  sentences: SENTENCES,
  problems: [],
  tasks: ["types"],
};
const LIST = { pools: [{ id: "winter", name: "Winter", level_of_difficulty: "1.5", sentences: 3 }] };
const DONE = { message: "Saved Winter.", warnings: [] };

async function open(handler?: (call: Call) => Reply | undefined, data: unknown = POOL) {
  const calls = fakeService((call) => {
    const answered = handler?.(call);
    if (answered) return answered;
    if (call.path === "/parent/api/sentence-type-pools" && call.method === "GET") return { body: LIST };
    return call.path === DATA && call.method === "GET" ? { body: data } : undefined;
  });
  const view = renderPortal("/parent/assets/sentence-type-pools/winter");
  await screen.findByRole("heading", { name: "Winter" });
  return { calls, router: view.router };
}

const row = (number: number) => screen.getByRole("region", { name: `Sentence ${number}` });
const text = (number: number) => within(row(number)).getByRole("textbox", { name: "Sentence" }) as HTMLInputElement;
const kind = (number: number) => within(row(number)).getByRole("combobox", { name: "Type" }) as HTMLSelectElement;
const save = () => screen.getByRole("button", { name: "Save" });

describe("the sentence type rules", () => {
  it("checks the end mark against the type, as the load does", () => {
    expect(endMarkProblem("Where is my hat?", "interrogative")).toBeNull();
    expect(endMarkProblem("Where is my hat?", "declarative")).toBe("The sentence ends in ?. A declarative sentence ends in a period (.).");
    expect(endMarkProblem("Where is my hat", "interrogative")).toBe("The sentence has no end mark. A interrogative sentence ends in a question mark (?).");
    expect(endMarkProblem("Stop that!", "imperative")).toBeNull();
    expect(endMarkProblem("Close the door.", "imperative")).toBeNull();
    expect(endMarkProblem("Close the door.", "exclamatory")).not.toBeNull();
    expect(endMarkProblem("!", "exclamatory")).toBe("The sentence is only an end mark.");
  });

  it("flags an empty sentence, a repeated one in any type, a bad end mark, and a bad level", () => {
    const blocks = [
      newBlock("declarative", "It is cold."),
      newBlock("declarative", ""),
      { ...newBlock("imperative", "  it is   COLD. "), level: "" },
      newBlock("interrogative", "Is it cold."),
      { ...newBlock("declarative", "Ok."), level: "11" },
    ];
    expect(problems(blocks, 0)).toEqual([]);
    expect(problems(blocks, 1)).toEqual(["The sentence is empty."]);
    expect(problems(blocks, 2)).toEqual([TWICE]);
    expect(problems(blocks, 3)).toHaveLength(1);
    expect(problems(blocks, 4)).toEqual(["Level of difficulty must be a number from 0.5 through 10."]);
    expect(blocked([])).toBe(true);
    expect(countsText(blocks)).toBe("5 sentences. 4 with problems.");
  });

  it("sends each type's list in order, and a sentence whose type changed as a new sentence of its new type", () => {
    const blocks = loaded({ sentences: SENTENCES });
    expect(blocksChanged({ sentences: SENTENCES }, blocks)).toBe(false);
    const moved = blocks.map((block) => (block.text === "Put on your boots." ? { ...block, kind: "exclamatory" as const, text: "Put on your boots!" } : block));
    expect(toRequest(moved)).toEqual({
      declarative: [{ origin: 0, text: "The bus is late.", level_of_difficulty: "" }],
      interrogative: [{ origin: 0, text: "Where is my hat?", level_of_difficulty: "2" }],
      exclamatory: [{ origin: null, text: "Put on your boots!", level_of_difficulty: "" }],
      imperative: [],
    });
  });

  it("splits a pasted block into the first line and the non-empty lines after it", () => {
    expect(pasteInto(newBlock("declarative", "Hi"), 2, 2, "one")).toBeNull();
    expect(pasteInto(newBlock(), 0, 0, "A b.\n\n C d. \r\nE f.")).toEqual({ first: "A b.", more: ["C d.", "E f."] });
  });
});

describe("a sentence type pool page", () => {
  it("shows a row for each sentence grouped by type, with its type, its level box, and a count", async () => {
    await open();
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Winter");
    expect([1, 2, 3].map((number) => text(number).value)).toEqual(["The bus is late.", "Where is my hat?", "Put on your boots."]);
    expect([1, 2, 3].map((number) => kind(number).value)).toEqual(["declarative", "interrogative", "imperative"]);
    expect([...kind(1).options].map((option) => option.textContent)).toEqual(["Declarative", "Interrogative", "Exclamatory", "Imperative"]);
    expect(within(row(1)).getByRole("spinbutton", { name: "Level of Difficulty" })).toHaveAttribute("placeholder", "1.5");
    expect(within(row(2)).getByRole("spinbutton", { name: "Level of Difficulty" })).toHaveValue(2);
    expect(screen.getByRole("status")).toHaveTextContent("3 sentences. None with problems.");
  });

  it("adds an empty row with the type of the row the cursor was in, and puts the cursor in it", async () => {
    await open();
    await userEvent.click(text(2));
    await userEvent.keyboard("{Alt>}n{/Alt}");
    expect(text(3)).toHaveFocus();
    expect(text(3)).toHaveValue("");
    expect(kind(3)).toHaveValue("interrogative");
    expect(within(row(3)).getByText("The sentence is empty.")).toBeInTheDocument();
    expect(save()).toBeDisabled();
  });

  it("adds a Declarative row when the cursor was in no row", async () => {
    await open(undefined, { ...POOL, sentences: { ...SENTENCES, declarative: [] } });
    await userEvent.click(screen.getByRole("button", { name: "Add sentence" }));
    expect(text(1)).toHaveFocus();
    expect(kind(1)).toHaveValue("declarative");
  });

  it("puts a pasted first line in the row and each other non-empty line below it with the same type", async () => {
    await open();
    await userEvent.clear(text(2));
    fireEvent.paste(text(2), { clipboardData: { getData: () => "Is it cold?\n\nIs it late?\nIs it dark?" } });
    await waitFor(() => expect(screen.getByRole("region", { name: "Sentence 5" })).toBeInTheDocument());
    expect([2, 3, 4].map((number) => text(number).value)).toEqual(["Is it cold?", "Is it late?", "Is it dark?"]);
    expect([2, 3, 4].map((number) => kind(number).value)).toEqual(["interrogative", "interrogative", "interrogative"]);
  });

  it("shows the end mark problem when a question is changed to Declarative, and blocks Save", async () => {
    await open();
    await userEvent.selectOptions(kind(2), "declarative");
    // The row now belongs with the declarative sentences, after the one that was there.
    expect(text(2).value).toBe("Where is my hat?");
    expect(kind(2)).toHaveValue("declarative");
    expect(within(row(2)).getByText("The sentence ends in ?. A declarative sentence ends in a period (.).")).toBeInTheDocument();
    expect(save()).toBeDisabled();
    await userEvent.keyboard("{Control>}s{/Control}");
    expect(screen.getByRole("status")).toHaveTextContent("Fix the problems marked under the sentences first.");
  });

  it("saves with Ctrl+S, sending each type's sentences with their place in the file", async () => {
    const { calls } = await open((call) => (call.path === DATA && call.method === "POST" ? { body: DONE } : undefined));
    await userEvent.click(within(row(3)).getByRole("button", { name: "Delete sentence" }));
    await userEvent.type(text(1), "{Backspace}!");
    await userEvent.selectOptions(kind(1), "exclamatory");
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    const sent = calls.find((call) => call.method === "POST")!.body as { sentences: unknown; version: string };
    expect(sent.version).toBe("v1");
    expect(sent.sentences).toEqual({
      declarative: [],
      interrogative: [{ origin: 0, text: "Where is my hat?", level_of_difficulty: "2" }],
      exclamatory: [{ origin: null, text: "The bus is late!", level_of_difficulty: "" }],
      imperative: [],
    });
  });

  it("is listed in the Asset Administration sidebar", async () => {
    await open();
    expect(screen.getAllByRole("link", { name: "Sentence Type Pools" }).some((link) => link.getAttribute("href") === "/parent/assets/sentence-type-pools")).toBe(true);
  });
});

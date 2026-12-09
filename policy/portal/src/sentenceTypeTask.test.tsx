import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CHECK, TASKS, TODAY, fakeService, renderPortal, type Call, type Reply } from "./test/portal";

const PAGE = {
  ...CHECK,
  name: "types",
  type: "sentence_types",
  version: "v1",
  fields: { pass_cooldown: "1", failure_cooldown: "", max_skips: "", max_passes: "", available_from: "", due_date: "" },
  sentence_types: {
    settings: { timeout: "", correct_answers_required: "", minimum_questions: "", maximum_questions: "" },
    pools: ["Winter"],
    available: [
      { id: "winter", name: "Winter", sentences: 12 },
      { id: "summer", name: "Summer", sentences: 3 },
    ],
  },
  today: TODAY,
};
const DONE = { message: "Saved types.", warnings: [] };

async function openTypes(handler?: (call: Call) => Reply | undefined) {
  const calls = fakeService((call) => {
    const answered = handler?.(call);
    if (answered) return answered;
    if (call.path === "/parent/api/tasks") return { body: { tasks: [...TASKS.tasks, { type: "sentence_types", name: "types" }] } };
    return call.path === "/parent/api/tasks/sentence_types/types" && call.method === "GET" ? { body: PAGE } : undefined;
  });
  renderPortal("/parent/tasks/sentence_types/types");
  await screen.findByRole("heading", { name: "types" });
  return calls;
}

describe("a sentence types task page", () => {
  it("shows the settings with a 30s timeout placeholder and the pools, with no filter or help points", async () => {
    await openTypes();
    expect(screen.getByRole("textbox", { name: "Timeout" })).toHaveAttribute("placeholder", "30s");
    expect(screen.getByRole("textbox", { name: "Maximum Questions" })).toHaveAttribute("placeholder", "12");
    expect(screen.getByRole("button", { name: "Pools Winter" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Parts of speech filter" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Help points" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edit Winter" })).toHaveAttribute("href", "/parent/assets/sentence-type-pools/winter");
    expect(screen.getByRole("status")).toHaveTextContent("1 pool. 12 sentences.");
  });

  it("is listed in the Task Administration sidebar", async () => {
    await openTypes();
    expect(screen.getAllByRole("link", { name: "types" }).some((link) => link.getAttribute("href") === "/parent/tasks/sentence_types/types")).toBe(true);
  });

  it("saves the settings and pools with no parts of speech filter or help points", async () => {
    const calls = await openTypes((call) => (call.method === "POST" ? { body: DONE } : undefined));
    await userEvent.type(screen.getByRole("textbox", { name: "Timeout" }), "20s");
    await userEvent.click(screen.getByRole("button", { name: /^Pools/ }));
    await userEvent.click(within(screen.getByRole("listbox", { name: "Pools" })).getByRole("option", { name: "Summer" }));
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    const sent = calls.find((call) => call.method === "POST")!.body as Record<string, unknown>;
    expect(sent).toMatchObject({ version: "v1", pools: ["Winter", "Summer"], settings: { timeout: "20s" } });
    expect(sent).not.toHaveProperty("parts_of_speech");
    expect(sent).not.toHaveProperty("help_points");
  });
});

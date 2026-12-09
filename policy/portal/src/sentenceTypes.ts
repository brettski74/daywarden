import { LEVEL_RANGE, NO_SENTENCES, levelProblem, newId } from "./sentences";
import type { PoolData } from "./sentences";

/**
 * A sentence type pool's sentences as the editor holds them (S051.2), and what the page says about them.
 * A sentence is its text with its end mark, its type, and its own level of difficulty, which is empty for the pool's.
 */

export const KINDS = ["declarative", "interrogative", "exclamatory", "imperative"] as const;
export type Kind = (typeof KINDS)[number];
export const KIND_LABELS: Record<Kind, string> = {
  declarative: "Declarative",
  interrogative: "Interrogative",
  exclamatory: "Exclamatory",
  imperative: "Imperative",
};

export type TypedSentence = { text: string; level_of_difficulty: string };
/** A sentence type pool's page, as the service sends it: each type's sentences in the file's order. */
export type TypedPoolData = Omit<PoolData, "sentences"> & { sentences: Record<Kind, TypedSentence[]> };
/** One sentence on the page. ``origin`` is its place in its type's list in the file, or null for a new sentence. */
export type TypeBlock = { id: string; origin: { kind: Kind; index: number } | null; kind: Kind; text: string; level: string };

export const NO_TEXT = "The sentence is empty.";
export const TWICE = "This sentence is already in the pool.";
export { LEVEL_RANGE, NO_SENTENCES };

const MARKS: Record<Kind, string> = { declarative: ".", interrogative: "?", exclamatory: "!", imperative: ".!" };
const RULES: Record<Kind, string> = {
  declarative: "a period (.)",
  interrogative: "a question mark (?)",
  exclamatory: "an exclamation mark (!)",
  imperative: "a period (.) or an exclamation mark (!)",
};

export function loaded(data: Pick<TypedPoolData, "sentences">): TypeBlock[] {
  return KINDS.flatMap((kind) =>
    (data.sentences[kind] ?? []).map((sentence, index) => ({ id: `${kind}${index}`, origin: { kind, index }, kind, text: sentence.text, level: sentence.level_of_difficulty })),
  );
}

export function newBlock(kind: Kind = "declarative", text = ""): TypeBlock {
  return { id: newId("t"), origin: null, kind, text, level: "" };
}

/** The blocks in the order the page shows them: grouped by type, each group in the order its blocks were added or loaded. */
export function grouped(blocks: TypeBlock[]): TypeBlock[] {
  return KINDS.flatMap((kind) => blocks.filter((block) => block.kind === kind));
}

/** A sentence as the pool compares it: its words, which are the runs between spaces, without regard to case. */
function same(text: string): string {
  return text.trim().split(/\s+/).join(" ").toLowerCase();
}

/** Why the sentence's end mark does not fit its type, or null. ``text`` is not empty. */
export function endMarkProblem(text: string, kind: Kind): string | null {
  const tidy = text.trim();
  const last = tidy.charAt(tidy.length - 1);
  const rule = `A ${kind} sentence ends in ${RULES[kind]}.`;
  if (!".?!".includes(last)) return `The sentence has no end mark. ${rule}`;
  if (!MARKS[kind].includes(last)) return `The sentence ends in ${last}. ${rule}`;
  if (tidy.slice(0, -1).trim() === "") return "The sentence is only an end mark.";
  return null;
}

/** What stops a save, for the sentence at ``index`` among the blocks as shown. Each is shown under its row. */
export function problems(blocks: TypeBlock[], index: number): string[] {
  const block = blocks[index];
  const found: string[] = [];
  const text = block.text.trim();
  if (text === "") found.push(NO_TEXT);
  else {
    const mark = endMarkProblem(text, block.kind);
    if (mark) found.push(mark);
    if (blocks.slice(0, index).some((other) => same(other.text) === same(text))) found.push(TWICE);
  }
  const level = levelProblem(block.level);
  if (level) found.push(level);
  return found;
}

export function blocked(blocks: TypeBlock[]): boolean {
  const shown = grouped(blocks);
  return shown.length === 0 || shown.some((_block, index) => problems(shown, index).length > 0);
}

export function countsText(blocks: TypeBlock[]): string {
  const shown = grouped(blocks);
  const troubled = shown.filter((_block, index) => problems(shown, index).length > 0).length;
  const sentences = `${shown.length} sentence${shown.length === 1 ? "" : "s"}.`;
  return `${sentences} ${troubled === 0 ? "None" : troubled} with problems.`;
}

/** The number of sentences in a pool as the service sent it. */
export function total(data: Pick<TypedPoolData, "sentences">): number {
  return KINDS.reduce((sum, kind) => sum + (data.sentences[kind] ?? []).length, 0);
}

/** The sentence a block was loaded from, or undefined for a new sentence or one whose type was changed. */
export function originalOf(data: Pick<TypedPoolData, "sentences">, block: TypeBlock): TypedSentence | undefined {
  return block.origin !== null && block.origin.kind === block.kind ? data.sentences[block.kind]?.[block.origin.index] : undefined;
}

export function blockChanged(data: Pick<TypedPoolData, "sentences">, block: TypeBlock): boolean {
  const original = originalOf(data, block);
  return original === undefined || block.text !== original.text || block.level.trim() !== original.level_of_difficulty.trim();
}

export function blocksChanged(data: Pick<TypedPoolData, "sentences">, blocks: TypeBlock[]): boolean {
  const first = loaded(data);
  if (blocks.length !== first.length || blocks.some((block, index) => block.id !== first[index].id)) return true;
  return blocks.some((block) => blockChanged(data, block));
}

/**
 * The sentences as a save sends them: each type's list in order, each sentence with its place in that type's list in the file.
 * A sentence whose type was changed is a new sentence of its new type, and is gone from its old one.
 */
export function toRequest(blocks: TypeBlock[]): Record<Kind, { origin: number | null; text: string; level_of_difficulty: string }[]> {
  return Object.fromEntries(
    KINDS.map((kind) => [
      kind,
      blocks
        .filter((block) => block.kind === kind)
        .map((block) => ({
          origin: block.origin !== null && block.origin.kind === kind ? block.origin.index : null,
          text: block.text,
          level_of_difficulty: block.level,
        })),
    ]),
  ) as Record<Kind, { origin: number | null; text: string; level_of_difficulty: string }[]>;
}

/**
 * What pasting ``pasted`` into the box of ``block`` does, with the box's text selected from ``start`` to ``end``:
 * the first line goes into that row, and each other non-empty line is a new row below it with the same type. Null when the text is one line.
 */
export function pasteInto(block: TypeBlock, start: number, end: number, pasted: string): { first: string; more: string[] } | null {
  const lines = pasted.split(/\r\n|\r|\n/);
  if (lines.length < 2) return null;
  const first = block.text.slice(0, start) + lines[0].trim() + block.text.slice(end);
  return { first, more: lines.slice(1).map((line) => line.trim()).filter((line) => line !== "") };
}

import { CircleX, Plus, Trash2 } from "lucide-react";
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState, type ClipboardEvent } from "react";
import { label } from "../labels";
import { levelProblem } from "../sentences";
import {
  KINDS,
  KIND_LABELS,
  NO_SENTENCES,
  blockChanged,
  grouped,
  newBlock,
  originalOf,
  pasteInto,
  problems,
  type Kind,
  type TypeBlock,
  type TypedPoolData,
} from "../sentenceTypes";

export const ADD_TITLE = "Add sentence (Alt+N)";

type Props = {
  /** The pool as saved: each block's ``origin`` names one of its sentences. */
  data: Pick<TypedPoolData, "sentences" | "problems">;
  blocks: TypeBlock[];
  /** The pool's level of difficulty as the page shows it, the placeholder of each sentence's own. */
  poolLevel: string;
  onBlocks: (change: (blocks: TypeBlock[]) => TypeBlock[]) => void;
};

/**
 * A sentence type pool's sentences: a row each with its text, its type, its own level of difficulty, and a delete button.
 * The rows are grouped by type, so changing a row's type moves it to the end of its new type's rows.
 */
export function SentenceTypeEditor({ data, blocks, poolLevel, onBlocks }: Props) {
  const root = useRef<HTMLElement>(null);
  const [wanted, setWanted] = useState<{ key: string } | null>(null);
  // The type of the row the cursor was last in, which a new row takes.
  const lastKind = useRef<Kind>("declarative");

  useLayoutEffect(() => {
    if (!wanted) return;
    const element = root.current?.querySelector<HTMLElement>(`[data-focus="${wanted.key}"]`);
    if (!element) return;
    setWanted(null);
    element.focus();
    if (element instanceof HTMLInputElement && element.type === "text") element.setSelectionRange(element.value.length, element.value.length);
    element.scrollIntoView?.({ block: "nearest" });
  }, [wanted, blocks]);

  const add = useCallback(() => {
    const block = newBlock(lastKind.current);
    onBlocks((current) => [...current, block]);
    setWanted({ key: `text:${block.id}` });
  }, [onBlocks]);

  const latestAdd = useRef(add);
  latestAdd.current = add;
  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (event.code !== "KeyN" && event.key.toLowerCase() !== "n") return;
      if (root.current?.closest("[inert]")) return;
      event.preventDefault();
      latestAdd.current();
    }
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, []);

  function paste(block: TypeBlock, event: ClipboardEvent<HTMLInputElement>) {
    const box = event.currentTarget;
    const found = pasteInto(block, box.selectionStart ?? box.value.length, box.selectionEnd ?? box.value.length, event.clipboardData.getData("text"));
    if (found === null) return;
    event.preventDefault();
    const added = found.more.map((text) => newBlock(block.kind, text));
    onBlocks((current) => {
      const at = current.findIndex((each) => each.id === block.id);
      const next = current.map((each) => (each.id === block.id ? { ...each, text: found.first } : each));
      next.splice(at + 1, 0, ...added);
      return next;
    });
    setWanted({ key: `text:${(added[added.length - 1] ?? block).id}` });
  }

  const shown = grouped(blocks);
  return (
    <section className="parts-of-speech" aria-label="Sentences" ref={root}>
      {data.problems.map((problem) => (
        <p key={problem} className="problem">
          {problem}
        </p>
      ))}

      {shown.map((block, index) => {
        const original = originalOf(data, block);
        const found = problems(shown, index);
        const levelChanged = original !== undefined && block.level.trim() !== original.level_of_difficulty.trim();
        return (
          <Fragment key={block.id}>
            {(index === 0 || shown[index - 1].kind !== block.kind) && <h2 className="type-group">{KIND_LABELS[block.kind]}</h2>}
            <section
              className="pos-block cap-row"
              aria-label={`Sentence ${index + 1}`}
              data-changed={blockChanged(data, block) || undefined}
              onFocus={() => {
                lastKind.current = block.kind;
              }}
            >
              <div className="cap-line">
                <input
                  type="text"
                  className="cap-text"
                  aria-label="Sentence"
                  data-focus={`text:${block.id}`}
                  value={block.text}
                  aria-invalid={found.length > 0 || undefined}
                  onPaste={(event) => paste(block, event)}
                  onChange={(event) => {
                    const text = event.target.value;
                    onBlocks((current) => current.map((each) => (each.id === block.id ? { ...each, text } : each)));
                  }}
                />
                <label className="pos-level">
                  <span>Type</span>
                  <select
                    data-focus={`kind:${block.id}`}
                    value={block.kind}
                    data-changed={(block.origin !== null && block.origin.kind !== block.kind) || undefined}
                    onChange={(event) => {
                      const kind = event.target.value as Kind;
                      lastKind.current = kind;
                      onBlocks((current) => {
                        // A row whose type changes goes to the end of its new type's rows.
                        const rest = current.filter((each) => each.id !== block.id);
                        const last = rest.map((each) => each.kind).lastIndexOf(kind);
                        const moved = { ...block, kind };
                        if (last < 0) return [...rest, moved];
                        return [...rest.slice(0, last + 1), moved, ...rest.slice(last + 1)];
                      });
                      setWanted({ key: `kind:${block.id}` });
                    }}
                  >
                    {KINDS.map((kind) => (
                      <option key={kind} value={kind}>
                        {KIND_LABELS[kind]}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="pos-level">
                  <span title="level_of_difficulty">{label("level_of_difficulty")}</span>
                  <input
                    type="number"
                    min="0.5"
                    max="10"
                    step="any"
                    value={block.level}
                    placeholder={poolLevel}
                    data-changed={levelChanged || undefined}
                    aria-invalid={levelProblem(block.level) !== null || undefined}
                    onChange={(event) => {
                      const level = event.target.value;
                      onBlocks((current) => current.map((each) => (each.id === block.id ? { ...each, level } : each)));
                    }}
                  />
                </label>
                <button
                  type="button"
                  className="icon-button icon-button-quiet"
                  aria-label="Delete sentence"
                  title="Delete sentence"
                  onClick={() => {
                    onBlocks((current) => current.filter((each) => each.id !== block.id));
                    setWanted({ key: "add-sentence" });
                  }}
                >
                  <Trash2 aria-hidden="true" />
                </button>
              </div>
              {found.length > 0 && (
                <ul className="pos-notes">
                  {found.map((problem) => (
                    <li key={problem} className="pos-note pos-problem">
                      <CircleX aria-hidden="true" />
                      {problem}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </Fragment>
        );
      })}

      <div className="pos-add">
        <button type="button" className="button" data-focus="add-sentence" title={ADD_TITLE} onClick={add}>
          <Plus aria-hidden="true" />
          Add sentence
        </button>
        {blocks.length === 0 && (
          <p className="pos-note pos-problem">
            <CircleX aria-hidden="true" />
            {NO_SENTENCES}
          </p>
        )}
      </div>
    </section>
  );
}

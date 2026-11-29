import { ChevronDown, ChevronUp, CircleX, GripVertical, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type DragEvent, type KeyboardEvent, type ReactNode } from "react";
import { label } from "../labels";
import { levelProblem } from "../sentences";
import {
  NO_PROBLEMS,
  blockChanged,
  errorsFor,
  headingOf,
  localErrors,
  looseErrors,
  moved,
  movedTo,
  newBlock,
  newLine,
  newPair,
  newQuantity,
  newStep,
  type FileProblem,
  type Line,
  type Pair,
  type ProblemError,
  type Quantity,
  type Step,
  type WordBlock,
  type WordPoolData,
} from "../wordProblems";
import { Fold } from "./Fold";
import { MathField } from "./MathField";

export const ADD_WORD_TITLE = "Add word problem (Alt+N)";

type Props = {
  /** The pool as saved: each block's ``origin`` names one of its problems. */
  data: Pick<WordPoolData, "problems" | "issues">;
  blocks: WordBlock[];
  /** The pool's level of difficulty as the page shows it, the placeholder of each problem's own. */
  poolLevel: string;
  /** What the service says is wrong with each problem, by the problem's id. */
  errors: Record<string, ProblemError[]>;
  onBlocks: (change: (blocks: WordBlock[]) => WordBlock[]) => void;
};

type Change = (block: WordBlock) => WordBlock;

/** The errors shown under a section or a row. */
function Notes({ errors }: { errors: ProblemError[] }) {
  if (errors.length === 0) return null;
  return (
    <ul className="pos-notes">
      {errors.map((error, index) => (
        <li key={`${error.message}${index}`} className="pos-note pos-problem">
          <CircleX aria-hidden="true" />
          {error.message}
        </li>
      ))}
    </ul>
  );
}

function DeleteButton({ what, onClick }: { what: string; onClick: () => void }) {
  return (
    <button type="button" className="icon-button icon-button-quiet" aria-label={`Delete ${what}`} title={`Delete ${what}`} onClick={onClick}>
      <Trash2 aria-hidden="true" />
    </button>
  );
}

function AddButton({ what, onClick }: { what: string; onClick: () => void }) {
  return (
    <button type="button" className="button button-quiet" onClick={onClick}>
      <Plus aria-hidden="true" />
      Add {what}
    </button>
  );
}

/** A list of rows in a section, each with its own delete button, and an add button below. */
function Section({ title, errors, children }: { title: string; errors: ProblemError[]; children: ReactNode }) {
  return (
    <fieldset className="wp-section" aria-label={title}>
      <legend>{title}</legend>
      {children}
      <Notes errors={errors} />
    </fieldset>
  );
}

function PairRows({ title, what, rows, errors, field, onRows }: {
  title: string;
  what: string;
  rows: Pair[];
  errors: ProblemError[];
  field: string;
  onRows: (rows: Pair[]) => void;
}) {
  return (
    <Section title={title} errors={errorsFor(errors, field)}>
      {rows.map((row, index) => {
        const mine = errorsFor(errors, field, index);
        return (
          <div key={row.id} className="wp-row" role="group" aria-label={`${what} ${index + 1}`}>
            <div className="wp-line">
              <input
                type="text"
                className="wp-letter"
                aria-label="Letter"
                value={row.letter}
                aria-invalid={mine.length > 0 || undefined}
                onChange={(event) => onRows(rows.map((each) => (each.id === row.id ? { ...each, letter: event.target.value } : each)))}
              />
              <input
                type="text"
                className="wp-number"
                inputMode="decimal"
                aria-label="Number"
                value={row.value}
                aria-invalid={mine.length > 0 || undefined}
                onChange={(event) => onRows(rows.map((each) => (each.id === row.id ? { ...each, value: event.target.value } : each)))}
              />
              <DeleteButton what={`${what.toLowerCase()} ${index + 1}`} onClick={() => onRows(rows.filter((each) => each.id !== row.id))} />
            </div>
            <Notes errors={mine} />
          </div>
        );
      })}
      <AddButton what={what.toLowerCase()} onClick={() => onRows([...rows, newPair()])} />
    </Section>
  );
}

function MathRows({ title, what, rows, errors, field, onRows }: {
  title: string;
  what: string;
  rows: Line[];
  errors: ProblemError[];
  field: string;
  onRows: (rows: Line[]) => void;
}) {
  return (
    <Section title={title} errors={errorsFor(errors, field)}>
      {rows.map((row, index) => {
        const mine = errorsFor(errors, field, index);
        return (
          <div key={row.id} className="wp-row" role="group" aria-label={`${what} ${index + 1}`}>
            <div className="wp-line">
              <MathField
                label={`${what} ${index + 1} maths`}
                value={row.text}
                invalid={mine.length > 0}
                onChange={(latex) => onRows(rows.map((each) => (each.id === row.id ? { ...each, text: latex } : each)))}
              />
              <DeleteButton what={`${what.toLowerCase()} ${index + 1}`} onClick={() => onRows(rows.filter((each) => each.id !== row.id))} />
            </div>
            <Notes errors={mine} />
          </div>
        );
      })}
      <AddButton what={what.toLowerCase()} onClick={() => onRows([...rows, newLine()])} />
    </Section>
  );
}

function Quantities({ rows, errors, onRows }: { rows: Quantity[]; errors: ProblemError[]; onRows: (rows: Quantity[]) => void }) {
  const change = (id: string, part: Partial<Quantity>) => onRows(rows.map((each) => (each.id === id ? { ...each, ...part } : each)));
  return (
    <Section title="Quantities" errors={errorsFor(errors, "quantities")}>
      {rows.map((row, index) => {
        const mine = errorsFor(errors, "quantities", index);
        return (
          <div key={row.id} className="wp-row" role="group" aria-label={`Quantity ${index + 1}`}>
            <div className="wp-line wp-wrap">
              <input type="text" className="wp-name" aria-label="Name" placeholder="Name" value={row.name} aria-invalid={mine.length > 0 || undefined} onChange={(event) => change(row.id, { name: event.target.value })} />
              <MathField label={`Quantity ${index + 1} value`} value={row.value} invalid={mine.length > 0} onChange={(latex) => change(row.id, { value: latex })} />
              <input type="text" className="wp-unit" aria-label="Unit" placeholder="Unit" value={row.unit} onChange={(event) => change(row.id, { unit: event.target.value })} />
              <input type="text" className="wp-places" inputMode="numeric" aria-label="Places" placeholder="Places" value={row.places} onChange={(event) => change(row.id, { places: event.target.value })} />
              <label className="wp-asked">
                <input type="checkbox" checked={row.asked} onChange={(event) => change(row.id, { asked: event.target.checked })} />
                Asked
              </label>
              <DeleteButton what={`quantity ${index + 1}`} onClick={() => onRows(rows.filter((each) => each.id !== row.id))} />
            </div>
            <Notes errors={mine} />
          </div>
        );
      })}
      <AddButton what="quantity" onClick={() => onRows([...rows, newQuantity()])} />
    </Section>
  );
}

function Steps({ rows, errors, onRows }: { rows: Step[]; errors: ProblemError[]; onRows: (rows: Step[]) => void }) {
  const change = (id: string, part: Partial<Step>) => onRows(rows.map((each) => (each.id === id ? { ...each, ...part } : each)));
  return (
    <Section title="Steps" errors={errorsFor(errors, "steps")}>
      {rows.map((row, index) => {
        const mine = errorsFor(errors, "steps", index);
        return (
          <div key={row.id} className="wp-row" role="group" aria-label={`Step ${index + 1}`}>
            <div className="wp-line wp-wrap">
              <input type="text" className="wp-note" aria-label="Note" placeholder="Note" value={row.note} aria-invalid={mine.length > 0 || undefined} onChange={(event) => change(row.id, { note: event.target.value })} />
              <MathField label={`Step ${index + 1} maths`} value={row.maths} invalid={mine.length > 0} onChange={(latex) => change(row.id, { maths: latex })} />
              <DeleteButton what={`step ${index + 1}`} onClick={() => onRows(rows.filter((each) => each.id !== row.id))} />
            </div>
            <Notes errors={mine} />
          </div>
        );
      })}
      <AddButton what="step" onClick={() => onRows([...rows, newStep()])} />
    </Section>
  );
}

/** One problem's boxes and rows. */
function ProblemBody({ block, poolLevel, errors, onChange }: { block: WordBlock; poolLevel: string; errors: ProblemError[]; onChange: (change: Change) => void }) {
  const set = (part: Partial<WordBlock>) => onChange((current) => ({ ...current, ...part }));
  const levelTrouble = levelProblem(block.level);
  const shown = [...errors, ...localErrors(block)];
  return (
    <>
      <Notes errors={looseErrors(shown, block)} />
      <label className="wp-field">
        <span>Text</span>
        <textarea
          rows={3}
          data-focus={`text:${block.id}`}
          value={block.text}
          aria-invalid={errorsFor(shown, "text").length > 0 || undefined}
          onChange={(event) => set({ text: event.target.value })}
        />
      </label>
      <Notes errors={errorsFor(shown, "text")} />
      <label className="wp-field wp-level">
        <span title="level_of_difficulty">{label("level_of_difficulty")}</span>
        <input
          type="number"
          min="0.5"
          max="10"
          step="any"
          value={block.level}
          placeholder={poolLevel}
          aria-invalid={levelTrouble !== null || errorsFor(shown, "level_of_difficulty").length > 0 || undefined}
          onChange={(event) => set({ level: event.target.value })}
        />
      </label>
      {levelTrouble && <Notes errors={[{ field: "level_of_difficulty", row: null, message: levelTrouble }]} />}
      <Notes errors={errorsFor(shown, "level_of_difficulty")} />
      {block.kind === "word" ? (
        <>
          <PairRows title="Variables" what="Variable" rows={block.variables} errors={shown} field="variables" onRows={(variables) => set({ variables })} />
          <MathRows title="Equations" what="Equation" rows={block.equations} errors={shown} field="equations" onRows={(equations) => set({ equations })} />
          <Quantities rows={block.quantities} errors={shown} onRows={(quantities) => set({ quantities })} />
        </>
      ) : (
        <>
          <MathRows title="Formulas" what="Formula" rows={block.formulas} errors={shown} field="formulas" onRows={(formulas) => set({ formulas })} />
          <Section title="Equation" errors={errorsFor(shown, "equation")}>
            <MathField label="Equation" value={block.equation} invalid={errorsFor(shown, "equation").length > 0} onChange={(equation) => set({ equation })} />
          </Section>
          <PairRows title="Known values" what="Known value" rows={block.known} errors={shown} field="known" onRows={(known) => set({ known })} />
          <Section title="Isolate" errors={errorsFor(shown, "isolate")}>
            <input type="text" className="wp-letter" aria-label="Isolate" value={block.isolate} aria-invalid={errorsFor(shown, "isolate").length > 0 || undefined} onChange={(event) => set({ isolate: event.target.value })} />
          </Section>
          <Section title="Isolated equation" errors={errorsFor(shown, "isolated")}>
            <MathField label="Isolated equation" value={block.isolated} invalid={errorsFor(shown, "isolated").length > 0} onChange={(isolated) => set({ isolated })} />
          </Section>
          <Section title="Answer" errors={errorsFor(shown, "answer")}>
            <div className="wp-line wp-wrap">
              <MathField label="Answer" value={block.answerValue} invalid={errorsFor(shown, "answer").length > 0} onChange={(answerValue) => set({ answerValue })} />
              <input type="text" className="wp-places" inputMode="numeric" aria-label="Answer places" placeholder="Places" value={block.answerPlaces} onChange={(event) => set({ answerPlaces: event.target.value })} />
              <input type="text" className="wp-unit" aria-label="Answer unit" placeholder="Unit" value={block.answerUnit} onChange={(event) => set({ answerUnit: event.target.value })} />
            </div>
          </Section>
        </>
      )}
      <Steps rows={block.steps} errors={shown} onRows={(steps) => set({ steps })} />
    </>
  );
}

/**
 * A word problem pool's problems: one expandable section for each, headed by the start of its text and its kind,
 * then buttons to add a word problem or a formula problem. Problems move by dragging the handle, or with the
 * move buttons and Alt+Up and Alt+Down, and every list a problem has adds and deletes its rows.
 */
export function WordProblemEditor({ data, blocks, poolLevel, errors, onBlocks }: Props) {
  const root = useRef<HTMLElement>(null);
  const dragging = useRef<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const [wanted, setWanted] = useState<string | null>(null);
  // A problem just added starts open, so its text box can take the focus. Any other starts closed.
  const [startOpen, setStartOpen] = useState<Set<string>>(() => new Set());

  useLayoutEffect(() => {
    if (!wanted) return;
    const element = root.current?.querySelector<HTMLElement>(`[data-focus="${wanted}"]`);
    if (!element) return;
    setWanted(null);
    element.focus();
    element.scrollIntoView?.({ block: "nearest" });
  }, [wanted, blocks]);

  const add = useCallback(
    (kind: "word" | "formula") => {
      const block = newBlock(kind);
      onBlocks((current) => [...current, block]);
      setStartOpen((current) => new Set(current).add(block.id));
      setWanted(`text:${block.id}`);
    },
    [onBlocks],
  );

  const latestAdd = useRef(add);
  latestAdd.current = add;
  useEffect(() => {
    function key(event: globalThis.KeyboardEvent) {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (event.code !== "KeyN" && event.key.toLowerCase() !== "n") return;
      if (root.current?.closest("[inert]")) return;
      event.preventDefault();
      latestAdd.current("word");
    }
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, []);

  function move(index: number, by: -1 | 1, id: string) {
    onBlocks((current) => moved(current, index, by));
    setWanted(`handle:${id}`);
  }

  function arrow(event: KeyboardEvent, index: number, id: string) {
    if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    event.preventDefault();
    event.stopPropagation();
    move(index, event.key === "ArrowUp" ? -1 : 1, id);
  }

  function drop(event: DragEvent, to: number) {
    if (dragging.current === null) return;
    event.preventDefault();
    const from = dragging.current;
    dragging.current = null;
    setOver(null);
    onBlocks((current) => movedTo(current, from, to));
  }

  const change = (id: string, change: Change) => onBlocks((current) => current.map((each) => (each.id === id ? change(each) : each)));
  const original = (block: WordBlock): FileProblem | undefined => (block.origin === null ? undefined : data.problems[block.origin]);

  return (
    <section className="parts-of-speech wp-editor" aria-label="Word problems" ref={root}>
      {data.issues.map((issue) => (
        <p key={issue} className="problem">
          {issue}
        </p>
      ))}

      {blocks.map((block, index) => {
        const mine = errors[block.id] ?? [];
        const trouble = mine.length > 0 || localErrors(block).length > 0;
        return (
          <div
            key={block.id}
            className="wp-problem"
            role="group"
            aria-label={`Problem ${index + 1}`}
            data-changed={blockChanged(original(block), block) || undefined}
            data-invalid={trouble || undefined}
            data-over={over === index || undefined}
            onKeyDown={(event) => arrow(event, index, block.id)}
            onDragOver={(event) => {
              if (dragging.current === null) return;
              event.preventDefault();
              setOver(index);
            }}
            onDrop={(event) => drop(event, index)}
          >
            <div className="wp-head">
              <button
                type="button"
                className="icon-button rule-handle"
                draggable
                data-focus={`handle:${block.id}`}
                aria-label={`Move problem ${index + 1}`}
                title="Drag to move this problem. Alt+Up and Alt+Down move the problem with the focus."
                onDragStart={(event) => {
                  event.dataTransfer.effectAllowed = "move";
                  event.dataTransfer.setData("text/plain", String(index));
                  dragging.current = index;
                }}
                onDragEnd={() => {
                  dragging.current = null;
                  setOver(null);
                }}
              >
                <GripVertical aria-hidden="true" />
              </button>
              <div className="wp-fold">
                <Fold title={headingOf(block)} level={3} open={startOpen.has(block.id)}>
                  <ProblemBody block={block} poolLevel={poolLevel} errors={mine} onChange={(each) => change(block.id, each)} />
                </Fold>
              </div>
              <span className="wp-buttons">
                <button type="button" className="icon-button icon-button-quiet" aria-label={`Move problem ${index + 1} up`} title="Move up" disabled={index === 0} onClick={() => move(index, -1, block.id)}>
                  <ChevronUp aria-hidden="true" />
                </button>
                <button type="button" className="icon-button icon-button-quiet" aria-label={`Move problem ${index + 1} down`} title="Move down" disabled={index === blocks.length - 1} onClick={() => move(index, 1, block.id)}>
                  <ChevronDown aria-hidden="true" />
                </button>
                <DeleteButton
                  what={`problem ${index + 1}`}
                  onClick={() => {
                    onBlocks((current) => current.filter((each) => each.id !== block.id));
                    setWanted("add-word");
                  }}
                />
              </span>
            </div>
            {trouble && (
              <p className="pos-note pos-problem wp-head-problem">
                <CircleX aria-hidden="true" />
                The checks found a problem here. Open it to see where.
              </p>
            )}
          </div>
        );
      })}

      <div className="pos-add">
        <button type="button" className="button" data-focus="add-word" title={ADD_WORD_TITLE} onClick={() => add("word")}>
          <Plus aria-hidden="true" />
          Add word problem
        </button>
        <button type="button" className="button" data-focus="add-formula" onClick={() => add("formula")}>
          <Plus aria-hidden="true" />
          Add formula problem
        </button>
        {blocks.length === 0 && (
          <p className="pos-note pos-problem">
            <CircleX aria-hidden="true" />
            {NO_PROBLEMS}
          </p>
        )}
      </div>
    </section>
  );
}

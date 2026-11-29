import { Fragment } from "react";
import { label } from "../labels";
import { Maths } from "../components/Maths";
import {
  SHARED,
  mathsLabel,
  placeholders,
  shownChoice,
  shownItems,
  type MathsData,
  type MathsEdits,
  type MathsProblems,
} from "../maths";

type Props = {
  type: string;
  data: MathsData;
  edits: MathsEdits;
  /** The settings typed on the page, which stand in for the file's. */
  settings: Record<string, string>;
  problems: MathsProblems;
  onSetting: (key: string, text: string) => void;
  onItem: (id: string, change: Partial<{ on: boolean; weight: string }>) => void;
  onChoice: (field: string, ids: string[]) => void;
};

const TITLES: Record<string, string> = { equations: "Equations", exponents: "Exponents", inequalities: "Inequalities" };

function Problems({ found }: { found: string[] | undefined }) {
  return (
    <>
      {found?.map((text) => (
        <p key={text} className="note note-problem setting-problem">
          {text}
        </p>
      ))}
    </>
  );
}

/** An equations, exponents, or inequalities task's patterns or rules, their weights, and the settings of its questions. */
export function MathsAdmin({ type, data, edits, settings, problems, onSetting, onItem, onChoice }: Props) {
  const rows = shownItems(data, edits);
  const written = (key: string) => data.settings[key] ?? "";
  const value = (key: string) => settings[key] ?? written(key);
  const hints = placeholders(settings, data.settings, data.default_timeout);
  const listLabel = mathsLabel(data.list.field);
  const textSetting = (key: string, placeholder?: string, numeric = true) => (
    <label key={key} className="setting">
      <span title={key}>{label(key)}</span>
      <input
        type="text"
        inputMode={numeric ? "numeric" : undefined}
        value={value(key)}
        placeholder={placeholder}
        aria-invalid={problems[key] !== undefined || undefined}
        data-changed={value(key).trim() !== written(key).trim() || undefined}
        onChange={(event) => onSetting(key, event.target.value)}
      />
    </label>
  );

  return (
    <section className="maths-task" aria-label={TITLES[type] ?? type}>
      <div className="task-common">
        <fieldset className="maths-list">
          <legend title={data.list.field}>{listLabel}</legend>
          <table className="records maths-rows" aria-label={listLabel}>
            <thead>
              <tr>
                <th scope="col">Use</th>
                <th scope="col">Example question</th>
                <th scope="col">Weight</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ item, on, weight }) => {
                const wasOn = data.list.chosen.some((each) => each.id === item.id);
                const wasWeight = String(data.list.chosen.find((each) => each.id === item.id)?.weight ?? "");
                return (
                  <tr key={item.id}>
                    <td>
                      <label className="maths-use">
                        <input
                          type="checkbox"
                          checked={on}
                          data-changed={on !== wasOn || undefined}
                          onChange={(event) => onItem(item.id, { on: event.target.checked, weight: event.target.checked ? weight || "1" : weight })}
                        />{" "}
                        <span title={item.id}>{item.label}</span>
                      </label>
                    </td>
                    <td>{item.example ? <Maths latex={item.example} /> : null}</td>
                    <td>
                      <input
                        type="text"
                        inputMode="numeric"
                        aria-label={`${item.label} weight`}
                        className="maths-weight"
                        value={on ? weight : ""}
                        placeholder="1"
                        disabled={!on}
                        data-changed={(on && wasOn && weight.trim() !== wasWeight.trim()) || undefined}
                        onChange={(event) => onItem(item.id, { weight: event.target.value })}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <Problems found={problems[data.list.field]} />
        </fieldset>

        {data.choices.map((choice) => {
          const chosen = shownChoice(choice, edits);
          return (
            <fieldset key={choice.field} className="maths-choice">
              <legend title={choice.field}>{mathsLabel(choice.field)}</legend>
              {choice.options.map((option) => (
                <label key={option.id}>
                  <input
                    type="checkbox"
                    checked={chosen.includes(option.id)}
                    data-changed={chosen.includes(option.id) !== choice.chosen.includes(option.id) || undefined}
                    onChange={() =>
                      onChoice(
                        choice.field,
                        choice.options.map((each) => each.id).filter((id) => (id === option.id ? !chosen.includes(id) : chosen.includes(id))),
                      )
                    }
                  />{" "}
                  {option.label}
                </label>
              ))}
              <Problems found={problems[choice.field]} />
            </fieldset>
          );
        })}

        <fieldset>
          <legend>{TITLES[type] ?? type} settings</legend>
          <div className="settings">
            {data.max_rules && (
              <>
                {textSetting("max_rules", String(data.max_rules.default))}
                <Problems found={problems.max_rules} />
              </>
            )}
            {data.answer_forms && (
              <label className="setting">
                <span title="answer_form">{label("answer_form")}</span>
                <select
                  value={value("answer_form") || data.answer_form}
                  data-changed={(value("answer_form") || data.answer_form) !== data.answer_form || undefined}
                  onChange={(event) => onSetting("answer_form", event.target.value)}
                >
                  {data.answer_forms.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {SHARED.map((key) => (
              <Fragment key={key}>
                {textSetting(key, hints[key], key !== "timeout")}
                <Problems found={problems[key]} />
              </Fragment>
            ))}
          </div>
        </fieldset>
      </div>
    </section>
  );
}

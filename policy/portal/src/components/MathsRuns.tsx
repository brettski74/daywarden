import { Check, Hourglass, TimerOff, TriangleAlert, X } from "lucide-react";
import { formatClock, formatPoints, formatSeconds, type Figures } from "../attempts";
import { Fold } from "./Fold";
import { Maths } from "./Maths";

/** A maths attempt's runs, as the service sends them (S050.6). Every expression is LaTeX. */
export type MathsAnswer = { label: string; latex: string };
export type MathsTry = {
  verdict: "right" | "form" | "wrong";
  verdict_label: string;
  hint: string;
  points: number;
  timeout: boolean;
  taken_ms: number;
  answers: MathsAnswer[];
  variables?: { letter: string; name: string }[];
  equations?: string[];
  isolated?: string;
};
export type MathsQuestion = {
  layout: "maths" | "word" | "formula";
  pattern: string;
  latex: string;
  prompt: string;
  text?: string;
  formulas?: string[];
  outcome: "correct" | "incorrect" | "timeout" | null;
  outcome_label: string;
  points: number;
  allowed_ms: number;
  answers: MathsAnswer[];
  right_model?: { variables?: { letter: string; name: string }[]; equations?: string[]; isolated?: string };
  tries: MathsTry[];
  steps: { note: string; latex: string }[];
};
export type MathsRun = { run: number; expired: string | null; figures: Figures | null; questions: MathsQuestion[] };
export type MathsRuns = { last: MathsRun; expired: MathsRun[] };

const OUTCOME_ICONS = { correct: Check, incorrect: X, timeout: TimerOff };
const VERDICT_ICONS = { right: Check, form: TriangleAlert, wrong: X };

function seconds(ms: number | null): string {
  return ms === null ? "" : formatSeconds(ms / 1000);
}

/** A run's figures, as S035.1 works them out. */
function Summary({ run }: { run: MathsRun }) {
  const f = run.figures;
  if (f === null) return null;
  const rows: [string, string][] = [
    ["Points", `${formatPoints(f.points)} / ${f.pass_mark ?? "?"} right`],
    ["Questions", `${f.questions}${f.maximum === null ? "" : ` / ${f.maximum}`}`],
    ["Wrong", String(f.wrong)],
    ["Timeouts", String(f.timeouts)],
    ["Time answering", formatClock(f.time_ms / 1000)],
  ];
  return (
    <dl className="summary run-summary">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Variables({ rows }: { rows: { letter: string; name: string }[] }) {
  if (rows.length === 0) return null;
  return (
    <ul className="maths-variables" aria-label="Variables">
      {rows.map((row, at) => (
        <li key={at}>
          <Maths latex={row.letter} /> is {row.name || "no quantity"}
        </li>
      ))}
    </ul>
  );
}

function Equations({ latex }: { latex: string[] }) {
  if (latex.length === 0) return null;
  return (
    <ul className="maths-equations" aria-label="Equations">
      {latex.map((each, at) => (
        <li key={at}>
          <Maths latex={each} />
        </li>
      ))}
    </ul>
  );
}

function Answers({ answers }: { answers: MathsAnswer[] }) {
  return (
    <>
      {answers.map((answer, at) => (
        <span key={at} className="maths-answer">
          {answer.label && <span className="maths-answer-label">{answer.label} </span>}
          {answer.latex === "" ? <i>nothing</i> : <Maths latex={answer.latex} />}
        </span>
      ))}
    </>
  );
}

function Try({ one, number }: { one: MathsTry; number: number }) {
  const Icon = VERDICT_ICONS[one.verdict];
  const kind = one.timeout ? "timeout" : one.verdict;
  return (
    <li className="maths-try" aria-label={`Try ${number}`}>
      <span className="maths-try-head">
        Try {number}
        <span className="run-outcome" data-outcome={one.timeout ? "timeout" : one.verdict === "right" ? "correct" : one.verdict === "form" ? "form" : "incorrect"} data-verdict={kind}>
          {one.timeout ? <TimerOff aria-hidden="true" /> : <Icon aria-hidden="true" />}
          {one.timeout ? "Timeout" : one.verdict_label}
        </span>
        {!one.timeout && <span>{`${formatPoints(one.points)} ${one.points === 1 ? "point" : "points"}`}</span>}
        <span>{seconds(one.taken_ms)}</span>
      </span>
      {one.variables && <Variables rows={one.variables} />}
      {one.equations && <Equations latex={one.equations} />}
      {one.isolated !== undefined && one.isolated !== "" && (
        <p className="maths-isolated">
          Isolated: <Maths latex={one.isolated} />
        </p>
      )}
      <p className="maths-given">
        <Answers answers={one.answers} />
      </p>
      {one.hint && <p className="maths-hint">{one.hint}</p>}
    </li>
  );
}

function Question({ question, number }: { question: MathsQuestion; number: number }) {
  const Icon = question.outcome === null ? Hourglass : OUTCOME_ICONS[question.outcome];
  const model = question.right_model;
  return (
    <li aria-label={`Question ${number}`} className="maths-question">
      <p className="maths-question-head">
        <span className="run-outcome" data-outcome={question.outcome ?? "waiting"}>
          <Icon aria-hidden="true" />
          {question.outcome_label}
        </span>
        <span>{`${formatPoints(question.points)} ${question.points === 1 ? "point" : "points"}`}</span>
        <span>Time allowed {seconds(question.allowed_ms)}</span>
      </p>
      {question.layout === "maths" ? (
        <>
          <p className="maths-asked">
            <Maths latex={question.latex} block />
          </p>
          {question.prompt && <p className="maths-prompt">{question.prompt}</p>}
        </>
      ) : (
        <>
          <p className="maths-text">{question.text}</p>
          {question.formulas && question.formulas.length > 0 && <Equations latex={question.formulas} />}
        </>
      )}
      <p className="maths-right">
        Right answer: <Answers answers={question.answers} />
      </p>
      <ul className="maths-tries">
        {question.tries.map((one, at) => (
          <Try key={at} one={one} number={at + 1} />
        ))}
        {question.outcome === null && question.tries.length === 0 && <li>Not answered yet</li>}
      </ul>
      <Fold title="Worked solution" level={4}>
        {model?.variables && model.variables.length > 0 && (
          <>
            <p>Variables</p>
            <Variables rows={model.variables} />
          </>
        )}
        {model?.equations && model.equations.length > 0 && (
          <>
            <p>Equations</p>
            <Equations latex={model.equations} />
          </>
        )}
        {model?.isolated && (
          <p>
            Isolated: <Maths latex={model.isolated} />
          </p>
        )}
        {question.steps.length === 0 ? (
          <p>No steps were stored.</p>
        ) : (
          <ol className="maths-steps">
            {question.steps.map((step, at) => (
              <li key={at}>
                {step.note}
                {step.latex && (
                  <>
                    {" "}
                    <Maths latex={step.latex} />
                  </>
                )}
              </li>
            ))}
          </ol>
        )}
      </Fold>
    </li>
  );
}

function Questions({ run, label }: { run: MathsRun; label: string }) {
  if (run.questions.length === 0) return <p>No questions yet.</p>;
  return (
    <ol className="maths-questions" aria-label={label}>
      {run.questions.map((question, at) => (
        <Question key={at} question={question} number={at + 1} />
      ))}
    </ol>
  );
}

/** A maths attempt's last run, then each expired run. */
export function MathsAttempt({ runs }: { runs: MathsRuns }) {
  return (
    <>
      <h2>Last run</h2>
      <Summary run={runs.last} />
      <Questions run={runs.last} label="Last run's questions" />
      {runs.expired.map((run) => {
        const heading = run.expired ? `Run ${run.run}, expired ${run.expired}` : `Run ${run.run}`;
        return (
          <section key={run.run} aria-label={heading}>
            <h2>{heading}</h2>
            <Summary run={run} />
            <Questions run={run} label={`Run ${run.run}'s questions`} />
          </section>
        );
      })}
    </>
  );
}

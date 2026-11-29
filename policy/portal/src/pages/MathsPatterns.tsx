import { useState } from "react";
import { Link, useLoaderData, useLocation, useNavigate, type LoaderFunctionArgs, type ShouldRevalidateFunctionArgs } from "react-router";
import { api, pageOf } from "../api";
import { viewQuery, type View } from "../attempts";
import { Maths } from "../components/Maths";
import { ViewFilters } from "../components/ViewFilters";
import { COLUMNS, PAGE_KEYS, mathsPatternsAddress, medianText, pageChoice, rowNoun, sortRows, sortedBy, withChoice, type PatternQuestion, type PatternRow, type PatternsReport } from "../mathsPatterns";
import { ContextBar, StatusBar, useTitle } from "../slots";

function dataSearch(url: URL): string {
  const params = new URLSearchParams(url.search);
  for (const key of PAGE_KEYS) params.delete(key);
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** The data endpoint takes the page's view. The chosen row and the sort are the page's alone. */
export async function mathsPatternsLoader({ request, params }: LoaderFunctionArgs): Promise<PatternsReport> {
  const path = `/attempts/maths/${encodeURIComponent(params.type ?? "")}${dataSearch(new URL(request.url))}`;
  return api<PatternsReport>(path, { page: pageOf(request), signal: request.signal });
}

/** Choosing a row or a sort changes only the address, so the data is not asked for again. */
export function mathsPatternsShouldRevalidate({ currentUrl, nextUrl, defaultShouldRevalidate }: ShouldRevalidateFunctionArgs) {
  if (currentUrl.pathname === nextUrl.pathname && dataSearch(currentUrl) === dataSearch(nextUrl)) return false;
  return defaultShouldRevalidate;
}

function QuestionText({ question }: { question: PatternQuestion }) {
  return question.layout === "maths" ? <Maths latex={question.latex} /> : <span className="patterns-words">{question.text}</span>;
}

/** The chosen row's questions, newest first, each linking to its attempt's page. */
function RowQuestions({ row, attempts }: { row: PatternRow; attempts: Record<string, { started: string; task: string }> }) {
  return (
    <section className="patterns-chosen" aria-labelledby="patterns-chosen-heading">
      <h2 id="patterns-chosen-heading">{row.label}</h2>
      <table className="records" aria-label={`Questions for ${row.label}`}>
        <thead>
          <tr>
            <th scope="col">Attempt</th>
            <th scope="col">Task</th>
            <th scope="col">Question</th>
            <th scope="col">Outcome</th>
            <th scope="col">Tries</th>
          </tr>
        </thead>
        <tbody>
          {row.questions.map((question) => {
            const attempt = attempts[String(question.attempt)];
            return (
              <tr key={`${question.attempt}-${question.number}`}>
                <td>
                  <Link to={`/attempts/${question.attempt}`}>{attempt?.started ?? `Attempt ${question.attempt}`}</Link> · question {question.number}
                </td>
                <td>{attempt?.task}</td>
                <td>
                  <QuestionText question={question} />
                </td>
                <td>{question.outcome_label}</td>
                <td>{question.form_tries > 0 ? `${question.tries} (${question.form_tries} wrong form)` : question.tries}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

/** One maths type's patterns across every attempt in the period: the table, and the chosen row's questions. */
export function MathsPatterns() {
  const report = useLoaderData() as PatternsReport;
  const location = useLocation();
  const navigate = useNavigate();
  const type = report.type;
  const noun = rowNoun(type.name);
  useTitle(`${type.label} patterns · Attempts`);

  const [held, setHeld] = useState(report);
  const [draft, setDraft] = useState<View>(report.view);
  if (held !== report) {
    setHeld(report);
    setDraft(report.view);
  }

  const choice = pageChoice(location.search);
  function change(patch: Partial<View>) {
    const next = { ...draft, ...patch };
    setDraft(next);
    // A new view keeps the page's own choices.
    const own = [...new URLSearchParams(location.search)].filter(([key]) => PAGE_KEYS.includes(key));
    navigate({ search: viewQuery(next, own) });
  }

  const data = report.patterns;
  const rows = data ? sortRows(data.rows, choice.sort, choice.dir) : [];
  const chosen = data?.rows.find((row) => row.key === choice.row) ?? null;
  const href = (row: PatternRow) => withChoice(location.search, { row: row.key });

  return (
    <>
      <ContextBar>
        <nav aria-label="Where you are" className="crumbs">
          <ol>
            <li>
              <Link to={{ pathname: "/attempts", search: viewQuery(report.view) }}>Attempts</Link>
            </li>
            {report.client && <li>{report.client}</li>}
            <li aria-current="page">
              <h1 className="bar-title">{type.label.charAt(0).toUpperCase() + type.label.slice(1)} patterns</h1>
            </li>
          </ol>
        </nav>
        <ViewFilters view={draft} period={report} onChange={change} />
      </ContextBar>

      <nav aria-label="Types" className="facts-operations">
        <ul>
          {report.types.map((each) => (
            <li key={each.name}>
              {each.name === type.name ? (
                <span aria-current="page">{each.label.charAt(0).toUpperCase() + each.label.slice(1)}</span>
              ) : (
                <Link to={mathsPatternsAddress(each.name, report.view)}>{each.label.charAt(0).toUpperCase() + each.label.slice(1)}</Link>
              )}
            </li>
          ))}
        </ul>
      </nav>

      {report.message !== null && <p>{report.message}</p>}
      {data !== null && (
        <>
          <div className="facts-list-box">
            <table className="records patterns-list" aria-label={`${type.label} ${noun.toLowerCase()}s`}>
              <thead>
                <tr>
                  {COLUMNS.map(({ key, label }) => {
                    const active = choice.sort === key;
                    const arrow = active ? (choice.dir === "asc" ? " ↑" : " ↓") : "";
                    return (
                      <th
                        key={key}
                        scope="col"
                        className={key === "label" ? "facts-list-text" : undefined}
                        aria-sort={active ? (choice.dir === "asc" ? "ascending" : "descending") : "none"}
                      >
                        <button type="button" className="records-sort" onClick={() => navigate({ search: sortedBy(location.search, key) }, { preventScrollReset: true })}>
                          <span className="records-sort-label">{key === "label" ? noun : label}</span>
                          {arrow && (
                            <span className="records-sort-arrow" aria-hidden="true">
                              {arrow}
                            </span>
                          )}
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const search = href(row);
                  return (
                    <tr
                      key={row.key}
                      data-chosen={row.key === choice.row || undefined}
                      onClick={(event) => {
                        if (!(event.target instanceof Element) || !event.target.closest("a")) navigate({ search }, { preventScrollReset: true });
                      }}
                    >
                      <td className="facts-list-text">
                        <Link to={{ search }} preventScrollReset aria-current={row.key === choice.row ? "true" : undefined}>
                          {row.label}
                        </Link>
                      </td>
                      <td>{row.asked}</td>
                      <td>{row.first}</td>
                      <td>{row.later}</td>
                      <td>{row.form}</td>
                      <td>
                        {row.missed} ({row.missed_percent}%)
                      </td>
                      <td>{medianText(row)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {chosen !== null && <RowQuestions row={chosen} attempts={data.attempts} />}
        </>
      )}

      <StatusBar>
        {report.notes.map((note) => (
          <span key={note}>{note}</span>
        ))}
        {data !== null && <span>{rows.length === 1 ? `1 ${noun.toLowerCase()}.` : `${rows.length} ${noun.toLowerCase()}s.`}</span>}
        <span>{report.range ? `${report.range}. ${report.times}` : report.times}</span>
      </StatusBar>
    </>
  );
}

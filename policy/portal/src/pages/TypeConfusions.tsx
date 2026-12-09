import { useState } from "react";
import { Link, useLoaderData, useLocation, useNavigate, type LoaderFunctionArgs } from "react-router";
import { api, pageOf } from "../api";
import { labelsOf, toggledIn, valueOf, viewQuery, type View } from "../attempts";
import { ConfusionGrid, type PointedCell } from "../components/ConfusionGrid";
import { MultiSelect } from "../components/MultiSelect";
import { ViewFilters } from "../components/ViewFilters";
import { PAGE_KEYS, dataSearch, filtersIn, pageChoice, withChoice } from "../confusions";
import {
  TRIES,
  typeCellText,
  typeConfusionsAddress,
  typePlacements,
  type TypeConfusionsData,
  type TypeConfusionsReport,
  type TypeFilters,
} from "../sentenceTypeConfusions";
import { ContextBar, StatusBar, useTitle } from "../slots";
import { ShareKey } from "./Confusions";

/** The data endpoint takes the view and the Task and Try filters. The chosen cell is the page's alone. */
export async function typeConfusionsLoader({ request }: LoaderFunctionArgs): Promise<TypeConfusionsReport> {
  return api<TypeConfusionsReport>(`/attempts/sentence-types${dataSearch(new URL(request.url).search)}`, { page: pageOf(request), signal: request.signal });
}

/** The chosen cell's choices, newest first, each opening its attempt. */
function ChosenCell({ data, from, to }: { data: TypeConfusionsData; from: string; to: string }) {
  const row = data.rows.find(({ part }) => part === from);
  const column = data.columns.find(({ part }) => part === to);
  if (!row || !column) return null;
  const found = typePlacements(data, from, to);
  return (
    <section className="facts-chosen" aria-labelledby="confusion-pair-heading">
      <h2 id="confusion-pair-heading">{typeCellText(row, column, found.length)}</h2>
      {found.length === 0 ? (
        <p>No choices.</p>
      ) : (
        <div className="facts-list-box">
          <table className="records" aria-label={`${row.label} sentences chosen as ${column.label}`}>
            <thead>
              <tr>
                <th scope="col">Sentence</th>
                <th scope="col">Started</th>
                <th scope="col">Task</th>
                <th scope="col">Try</th>
              </tr>
            </thead>
            <tbody>
              {found.map(({ key, ask, try: number }) => (
                <tr key={key}>
                  <td>
                    <Link to={`/attempts/${ask.attempt}`}>{ask.text}</Link>
                  </td>
                  <td>{ask.started}</td>
                  <td>{ask.task}</td>
                  <td>{TRIES[number - 1]?.[1] ?? number}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** One client group's sentence type choices across its attempts in the period: the grid of the type he chose against the sentence's type, and the chosen cell's sentences. */
export function TypeConfusions() {
  const report = useLoaderData() as TypeConfusionsReport;
  const location = useLocation();
  const navigate = useNavigate();
  useTitle("Sentence types confusions · Attempts");

  const [held, setHeld] = useState(report);
  const [draft, setDraft] = useState<View>(report.view);
  const [pointed, setPointed] = useState<PointedCell | null>(null);
  if (held !== report) {
    setHeld(report);
    setDraft(report.view);
    setPointed(null);
  }

  const own = () => [...new URLSearchParams(location.search)].filter(([key]) => PAGE_KEYS.includes(key));
  function change(patch: Partial<View>) {
    const next = { ...draft, ...patch };
    setDraft(next);
    navigate({ search: viewQuery(next, [...filtersIn(location.search).filter(([key]) => key !== "pool"), ...own()]) });
  }
  const filters: TypeFilters = { task: report.choices.task, try: report.choices.try.map(String) };
  const filter = (patch: Partial<TypeFilters>) => navigate(typeConfusionsAddress(report.view, { ...filters, ...patch }, report, own()));
  const taskLabels: [string, string][] = report.tasks_offered.map(({ name, in_policy }) => [name, in_policy ? name : `${name} (not in the policy)`]);

  const choice = pageChoice(location.search);
  const data = report.confusions;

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
              <h1 className="bar-title">Sentence types confusions</h1>
            </li>
          </ol>
        </nav>
        <ViewFilters view={draft} period={report} onChange={change} />
        <div className="bar-filters">
          <MultiSelect
            label="Task"
            options={taskLabels.map(([, label]) => label)}
            selected={labelsOf(filters.task, taskLabels)}
            onToggle={(label) => filter({ task: toggledIn(filters.task, valueOf(label, taskLabels), taskLabels) })}
          />
          <MultiSelect
            label="Try"
            options={TRIES.map(([, label]) => label)}
            selected={labelsOf(filters.try, TRIES)}
            onToggle={(label) => filter({ try: toggledIn(filters.try, valueOf(label, TRIES), TRIES) })}
          />
        </div>
      </ContextBar>

      {report.message !== null && <p>{report.message}</p>}
      {data !== null && (
        <>
          <ShareKey right="Right: the type chosen is the sentence's type" />
          <div className="facts-top">
            <ConfusionGrid
              data={data}
              chosen={choice.pair}
              href={(row, column) => withChoice(location.search, { pair: { from: row.part, to: column.part } })}
              onPoint={setPointed}
            />
            <div className="facts-readout" aria-live="polite">
              {pointed === null ? <p>Point at a cell to see its choices.</p> : <strong>{typeCellText(pointed.row, pointed.column, pointed.count)}</strong>}
            </div>
          </div>
          {choice.pair !== null && <ChosenCell data={data} from={choice.pair.from} to={choice.pair.to} />}
        </>
      )}

      <StatusBar>
        {report.notes.map((note) => (
          <span key={note}>{note}</span>
        ))}
        <span>{report.range ? `${report.range}. ${report.times}` : report.times}</span>
      </StatusBar>
    </>
  );
}

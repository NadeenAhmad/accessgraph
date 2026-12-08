import { useContext, useRef, useState } from "react";
import { CourseEffectsContext, getCourseEffect, useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { GRADEBOOK, LIVE_SESSIONS } from "../data/content.js";

const CALENDAR_MESSAGES = {
  monday: "Monday lecture and lab added to your calendar.",
  wednesday: "Wednesday office hours added to your calendar.",
  friday: "Friday session added to your calendar.",
};

const G = COURSE_SUBJECTS.grades;
const TERMS = ["autumn", "spring"];
const TERM_SUBJECTS = { autumn: G.termAutumn, spring: G.termSpring };
const COLUMNS = [
  { key: "score", label: "Score" },
  { key: "weight", label: "Weight" },
  { key: "due", label: "Due date" },
  { key: "status", label: "Status" },
];
const CELL_SUBJECTS = {
  "quiz1:score": G.quiz1Score,
  "project:weight": G.projectWeight,
  "wednesday:afternoon": G.sessionWednesdayAfternoon,
};

export function GradesPage({ term, onTermChange }) {
  const tabRefs = useRef([]);

  function handleKeyDown(event, index) {
    let nextIndex = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % TERMS.length;
    if (event.key === "ArrowLeft") nextIndex = (index - 1 + TERMS.length) % TERMS.length;
    if (nextIndex === null) return;
    event.preventDefault();
    onTermChange(TERMS[nextIndex]);
    tabRefs.current[nextIndex]?.focus();
  }

  return (
    <>
      <h1 tabIndex={-1}>Grades</h1>
      <div role="tablist" aria-label="Term" className="term-tabs">
        {TERMS.map((key, index) => (
          <button
            key={key}
            ref={(node) => {
              tabRefs.current[index] = node;
            }}
            type="button"
            role="tab"
            id={`term-tab-${key}`}
            aria-selected={term === key}
            aria-controls="gradebook-panel"
            tabIndex={term === key ? 0 : -1}
            data-testid={TERM_SUBJECTS[key].testId}
            onClick={() => onTermChange(key)}
            onKeyDown={(event) => handleKeyDown(event, index)}
          >
            {GRADEBOOK[key].label}
          </button>
        ))}
      </div>
      <div
        id="gradebook-panel"
        role="tabpanel"
        aria-labelledby={`term-tab-${term}`}
        className="gradebook-panel"
      >
        <h2>{GRADEBOOK[term].label} grades</h2>
        <Gradebook term={term} />
      </div>
      <LiveSessions />
    </>
  );
}

function Gradebook({ term }) {
  const effects = useContext(CourseEffectsContext);
  const book = GRADEBOOK[term];
  const scoreHeaderId = useCourseEffect(G.scoreHeader, "id", "grade-col-score");
  const weightHeaderId = useCourseEffect(G.weightHeader, "id", "grade-col-weight");
  const totalRowHeaderId = useCourseEffect(G.totalRow, "rowHeaderId", "grade-row-total");
  const finalRowHeaderId = useCourseEffect(G.finalExamRow, "rowHeaderId", "grade-row-final");
  const headerIdFor = { score: scoreHeaderId, weight: weightHeaderId, due: "grade-col-due", status: "grade-col-status" };

  function cellHeaders(rowKey, columnKey) {
    const rowHeaderId = rowKey === "final" ? finalRowHeaderId : `grade-row-${rowKey}`;
    const clean = [rowHeaderId, `grade-col-${columnKey}`];
    const subject = CELL_SUBJECTS[`${rowKey}:${columnKey}`];
    return (subject ? getCourseEffect(effects, subject, "headerIds", clean) : clean).join(" ");
  }

  return (
    <table className="data-table" data-testid="gradebook-table">
      <caption>{book.caption}</caption>
      <thead>
        <tr>
          <th id="grade-col-assessment" scope="col">Assessment</th>
          {COLUMNS.map((column) => (
            <th
              key={column.key}
              id={headerIdFor[column.key]}
              scope="col"
              data-testid={`grade-header-${column.key}`}
            >
              {column.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {book.rows.map((row) => (
          <tr key={row.key} data-testid={`gradebook-row-${row.key}`}>
            <th id={`grade-row-${row.key}`} scope="row">{row.label}</th>
            {COLUMNS.map((column) => (
              <td
                key={column.key}
                headers={cellHeaders(row.key, column.key)}
                data-testid={`grade-cell-${row.key}-${column.key}`}
              >
                {row[column.key]}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr data-testid={G.totalRow.testId}>
          <th id="grade-row-total" scope="row">Course total</th>
          {COLUMNS.map((column) => (
            <td
              key={column.key}
              headers={`${totalRowHeaderId} grade-col-${column.key}`}
              data-testid={`grade-cell-total-${column.key}`}
            >
              {book.total[column.key]}
            </td>
          ))}
        </tr>
      </tfoot>
    </table>
  );
}

function LiveSessions() {
  const effects = useContext(CourseEffectsContext);
  const sessionsHeading = useCourseEffect(G.sessionsHeading, "text", "Live sessions");
  const wednesdayAdds = useCourseEffect(G.calendarWednesday, "addsSessionOf", "wednesday");
  const [calendarMessage, setCalendarMessage] = useState("");
  function cellHeaders(rowKey, columnKey) {
    const clean = [`sessions-row-${rowKey}`, `sessions-col-${columnKey}`];
    const subject = CELL_SUBJECTS[`${rowKey}:${columnKey}`];
    return (subject ? getCourseEffect(effects, subject, "headerIds", clean) : clean).join(" ");
  }
  return (
    <section aria-labelledby="sessions-heading" className="sessions">
      <h2 id="sessions-heading" data-testid={G.sessionsHeading.testId}>{sessionsHeading}</h2>
      <table className="data-table" data-testid="sessions-table">
        <caption>Weekly live sessions for Data Analysis Basics</caption>
        <thead>
          <tr>
            <th id="sessions-col-day" scope="col">Day</th>
            <th id="sessions-col-morning" scope="col">Morning (09:00)</th>
            <th id="sessions-col-afternoon" scope="col">Afternoon (14:00)</th>
          </tr>
        </thead>
        <tbody>
          {LIVE_SESSIONS.map((row) => (
            <tr key={row.key}>
              <th id={`sessions-row-${row.key}`} scope="row">{row.day}</th>
              {["morning", "afternoon"].map((column) => (
                <td
                  key={column}
                  headers={cellHeaders(row.key, column)}
                  data-testid={`session-cell-${row.key}-${column}`}
                >
                  {row[column]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="calendar-actions">
        {LIVE_SESSIONS.map((row) => (
          <li key={row.key}>
            <button
              type="button"
              data-testid={`calendar-add-${row.key}`}
              onClick={() => setCalendarMessage(CALENDAR_MESSAGES[row.key === "wednesday" ? wednesdayAdds : row.key])}
            >
              Add {row.day} session to calendar
            </button>
          </li>
        ))}
      </ul>
      <p role="status" className="inline-status" data-testid="calendar-status">{calendarMessage}</p>
    </section>
  );
}

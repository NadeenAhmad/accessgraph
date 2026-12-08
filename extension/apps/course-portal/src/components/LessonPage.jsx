import { useRef, useState } from "react";
import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { LESSONS, SYLLABUS_MODULES, lessonLabel } from "../data/content.js";
import { AppLink } from "./AppLink.jsx";
import { LessonVideo } from "./LessonVideo.jsx";

const L = COURSE_SUBJECTS.lesson;
const MODULE_SUBJECTS = [L.syllabusModule1, L.syllabusModule2, L.syllabusModule3];
const OUTLINE_SUBJECTS = [L.outlineLesson1, L.outlineLesson2, L.outlineLesson3, L.outlineLesson4];

export function LessonPage({ lessonNumber, onNavigate, completedLessons, onComplete }) {
  const lesson = LESSONS[lessonNumber - 1];
  return (
    <>
      <nav aria-label="Breadcrumb" className="breadcrumb">
        <ol>
          <li>
            <AppLink to="/catalog" onNavigate={onNavigate}>Catalogue</AppLink>
          </li>
          <li>
            <AppLink to="/course/data-analysis" onNavigate={onNavigate}>Data Analysis Basics</AppLink>
          </li>
          <li>
            <span aria-current="page">Lesson {lesson.number}</span>
          </li>
        </ol>
      </nav>
      <h1 tabIndex={-1}>{lessonLabel(lesson)}</h1>

      {lesson.video ? <LessonVideo lessonNumber={lesson.number} /> : (
        <p className="lead">This lesson opens on {lesson.number === 3 ? "28 September 2026" : "1 October 2026"}.</p>
      )}

      {lesson.number === 1 ? <LessonOneNotes /> : null}
      {lesson.number === 2 ? <LessonTwoNotes /> : null}

      <SyllabusAccordion />
      <CourseOutline currentLesson={lesson.number} onNavigate={onNavigate} />
      <LessonNavigation lessonNumber={lesson.number} onNavigate={onNavigate} />
      <LessonProgress
        lessonNumber={lesson.number}
        completedLessons={completedLessons}
        onComplete={onComplete}
      />
      {lesson.number === 1 ? <ChartExercise /> : null}
    </>
  );
}

function LessonOneNotes() {
  const chartAlt = useCourseEffect(L.studyHoursChart, "alt", "Weekly study hours rise from 2 to 8 over six weeks.");
  const diagramAlt = useCourseEffect(L.processDiagram, "alt", "Process: Collect, then Clean, then Analyze.");
  return (
    <section aria-labelledby="notes-heading">
      <h2 id="notes-heading">Lesson notes</h2>
      <p>
        Bar charts compare values across categories. The example in the video compares sales across four regions:
        North, South, East and West.
      </p>
      <figure>
        <img
          src="/images/study-hours-chart.svg"
          alt={chartAlt}
          width="480"
          height="300"
          data-testid={L.studyHoursChart.testId}
        />
        <figcaption>Figure 1. Weekly study hours of last year&apos;s learners rose steadily over the first six weeks.</figcaption>
      </figure>
      <p>Every analysis follows the same process: first collect the data, then clean it, then analyze it.</p>
      <figure>
        <img
          src="/images/process-diagram.svg"
          alt={diagramAlt}
          width="480"
          height="140"
          data-testid={L.processDiagram.testId}
        />
        <figcaption>Figure 2. The three steps of an analysis.</figcaption>
      </figure>
    </section>
  );
}

function LessonTwoNotes() {
  return (
    <section aria-labelledby="notes-heading">
      <h2 id="notes-heading">Lesson notes</h2>
      <p>
        The mean adds all values and divides by their number. The median is the middle value of the sorted data, so
        a few extreme values do not pull it away from the typical value.
      </p>
    </section>
  );
}

function SyllabusAccordion() {
  const [openPanels, setOpenPanels] = useState({});
  const [syllabusStatus, setSyllabusStatus] = useState("");
  const expandAllAction = useCourseEffect(L.syllabusExpandAll, "action", "expand");

  function expandAll() {
    const open = expandAllAction === "expand";
    setOpenPanels(Object.fromEntries(SYLLABUS_MODULES.map((module) => [module.number, open])));
    setSyllabusStatus(open ? "All syllabus modules expanded." : "All syllabus modules collapsed.");
  }
  const controlled = [
    useCourseEffect(MODULE_SUBJECTS[0], "controlsPanel", 1),
    useCourseEffect(MODULE_SUBJECTS[1], "controlsPanel", 2),
    useCourseEffect(MODULE_SUBJECTS[2], "controlsPanel", 3),
  ];

  return (
    <section aria-labelledby="syllabus-heading" className="syllabus">
      <h2 id="syllabus-heading">Syllabus</h2>
      <button type="button" data-testid={L.syllabusExpandAll.testId} onClick={expandAll}>
        Expand all
      </button>
      <p role="status" className="inline-status" data-testid="syllabus-status">{syllabusStatus}</p>
      {SYLLABUS_MODULES.map((module, index) => {
        const panelNumber = controlled[index];
        const expanded = Boolean(openPanels[panelNumber]);
        return (
          <div key={module.number} className="accordion-item">
            <h3>
              <button
                type="button"
                id={`syllabus-header-${module.number}`}
                aria-expanded={expanded}
                aria-controls={`syllabus-panel-${panelNumber}`}
                data-testid={MODULE_SUBJECTS[index].testId}
                onClick={() => {
                  setSyllabusStatus("");
                  setOpenPanels((current) => ({ ...current, [panelNumber]: !current[panelNumber] }));
                }}
              >
                {module.title}
              </button>
            </h3>
            <div
              id={`syllabus-panel-${module.number}`}
              role="region"
              aria-labelledby={`syllabus-header-${module.number}`}
              data-testid={`syllabus-panel-${module.number}`}
              hidden={!openPanels[module.number]}
            >
              <p>{module.body}</p>
            </div>
          </div>
        );
      })}
    </section>
  );
}

function CourseOutline({ currentLesson, onNavigate }) {
  const itemRefs = useRef([]);
  const selectedLesson = useCourseEffect(L.outline, "selectedLesson", currentLesson);
  const targets = [
    useCourseEffect(OUTLINE_SUBJECTS[0], "activationTargetRoute", LESSONS[0].path),
    useCourseEffect(OUTLINE_SUBJECTS[1], "activationTargetRoute", LESSONS[1].path),
    useCourseEffect(OUTLINE_SUBJECTS[2], "activationTargetRoute", LESSONS[2].path),
    useCourseEffect(OUTLINE_SUBJECTS[3], "activationTargetRoute", LESSONS[3].path),
  ];
  const names = [
    useCourseEffect(OUTLINE_SUBJECTS[0], "accessibleName", undefined),
    useCourseEffect(OUTLINE_SUBJECTS[1], "accessibleName", undefined),
    useCourseEffect(OUTLINE_SUBJECTS[2], "accessibleName", undefined),
    useCourseEffect(OUTLINE_SUBJECTS[3], "accessibleName", undefined),
  ];

  function handleKeyDown(event, index) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const delta = event.key === "ArrowDown" ? 1 : -1;
      itemRefs.current[(index + delta + LESSONS.length) % LESSONS.length]?.focus();
    } else if (event.key === "Enter") {
      event.preventDefault();
      onNavigate(targets[index]);
    }
  }

  return (
    <section aria-labelledby="outline-heading" className="outline">
      <h2 id="outline-heading">Course outline</h2>
      <ul role="tree" aria-labelledby="outline-heading" data-testid={L.outline.testId}>
        {LESSONS.map((lesson, index) => (
          <li
            key={lesson.number}
            ref={(node) => {
              itemRefs.current[index] = node;
            }}
            role="treeitem"
            aria-selected={lesson.number === selectedLesson}
            className={lesson.number === currentLesson ? "current-lesson" : undefined}
            aria-label={names[index]}
            tabIndex={lesson.number === currentLesson ? 0 : -1}
            data-testid={OUTLINE_SUBJECTS[index].testId}
            onClick={() => onNavigate(targets[index])}
            onKeyDown={(event) => handleKeyDown(event, index)}
          >
            {lessonLabel(lesson)}
          </li>
        ))}
      </ul>
    </section>
  );
}

function LessonNavigation({ lessonNumber, onNavigate }) {
  const navName = useCourseEffect(L.lessonNavigation, "accessibleName", "Lesson navigation");
  const nextDisabled = useCourseEffect(L.nextLesson, "ariaDisabled", undefined);
  const previousOpens = useCourseEffect(L.previousLesson, "opens", "previous");
  const previous = LESSONS[lessonNumber - 2];
  const next = LESSONS[lessonNumber];
  return (
    <nav aria-label={navName} className="lesson-nav" data-testid={L.lessonNavigation.testId}>
      {previous ? (
        <AppLink
          to={previous.path}
          activationTarget={previousOpens === "following" && next ? next.path : previous.path}
          onNavigate={onNavigate}
          data-testid={L.previousLesson.testId}
        >
          Previous lesson
        </AppLink>
      ) : (
        <span className="pager-end">Previous lesson</span>
      )}
      {next ? (
        <AppLink
          to={next.path}
          onNavigate={onNavigate}
          aria-disabled={nextDisabled}
          data-testid={L.nextLesson.testId}
        >
          Next lesson
        </AppLink>
      ) : (
        <span className="pager-end">Next lesson</span>
      )}
    </nav>
  );
}

function LessonProgress({ lessonNumber, completedLessons, onComplete }) {
  const required = LESSONS.filter((lesson) => lesson.required);
  const remaining = required.filter((lesson) => !completedLessons.includes(lesson.number));
  const tracksCompletion = useCourseEffect(L.progressHeading, "tracksCompletion", true);
  const initialCount = useRef(remaining.length);
  const headingCount = tracksCompletion ? remaining.length : initialCount.current;
  const isComplete = completedLessons.includes(lessonNumber);
  return (
    <section aria-labelledby="progress-heading" className="progress">
      <h2 id="progress-heading" data-testid={L.progressHeading.testId}>
        {headingCount} {headingCount === 1 ? "lesson" : "lessons"} remaining
      </h2>
      <ul data-testid="remaining-lessons">
        {remaining.map((lesson) => (
          <li key={lesson.number}>{lessonLabel(lesson)}</li>
        ))}
      </ul>
      <p>Lesson 4: Correlation is optional and does not count towards completion.</p>
      <button
        type="button"
        data-testid={L.markComplete.testId}
        disabled={isComplete}
        onClick={() => onComplete(lessonNumber)}
      >
        {isComplete ? "Lesson completed" : "Mark lesson complete"}
      </button>
    </section>
  );
}

function ChartExercise() {
  const labelText = useCourseEffect(L.exerciseUpload, "labelText", "Upload your exercise (PDF or DOCX)");
  const [message, setMessage] = useState("");
  return (
    <section aria-labelledby="exercise-heading" className="exercise">
      <h2 id="exercise-heading">Submit chart exercise</h2>
      <p>Due Friday, 25 September 2026. Upload your bar chart with a short explanation of what it shows.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const input = event.currentTarget.elements.namedItem("exercise-file");
          setMessage(input?.files?.length ? "Exercise uploaded." : "Choose a file to upload.");
        }}
      >
        <label htmlFor="exercise-file" data-testid="exercise-upload-label">{labelText}</label>
        <input
          id="exercise-file"
          name="exercise-file"
          type="file"
          accept=".pdf,.docx"
          data-testid={L.exerciseUpload.testId}
        />
        <button type="submit">Submit exercise</button>
        <p className="form-message">{message}</p>
      </form>
    </section>
  );
}

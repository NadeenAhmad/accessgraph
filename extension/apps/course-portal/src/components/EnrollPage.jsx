import { useEffect, useRef, useState } from "react";
import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { COURSES, COURSE_LANGUAGES, ENROLLED_EMAIL, MONTHS } from "../data/content.js";

const E = COURSE_SUBJECTS.enroll;
const OPTION_SUBJECTS = { en: E.languageOptionEnglish, es: E.languageOptionSpanish, de: E.languageOptionGerman };
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const FIELD_ORDER = ["fullName", "email", "studentId", "codeOfConduct"];
const FIELD_IDS = {
  fullName: "full-name",
  email: "email",
  studentId: "student-id",
  codeOfConduct: "code-of-conduct",
};
export const ENROLL_DETAILS_SAVED_MESSAGE = "Details saved.";

export function EnrollPage({ onNavigate, initialState = null }) {
  const formName = useCourseEffect(E.form, "accessibleName", "Enrollment details");
  const emailFormatMessage = useCourseEffect(E.email, "formatMessage", "Enter an email address like name@example.com.");
  const emailDuplicateMessage = useCourseEffect(E.email, "duplicateMessage", "This email is already enrolled.");
  const studentIdMessage = useCourseEffect(E.studentIdValidation, "formatMessage", "Enter 8 digits, for example 20261234.");
  const studentIdLabelledBy = useCourseEffect(E.studentId, "labelledBy", undefined);
  const birthDayAutocomplete = useCourseEffect(E.birthDay, "autocomplete", "bday-day");
  const birthMonthAutocomplete = useCourseEffect(E.birthMonth, "autocomplete", "bday-month");
  const birthYearAutocomplete = useCourseEffect(E.birthYear, "autocomplete", "bday-year");
  const conductLabel = useCourseEffect(E.codeOfConduct, "labelText", "I agree to the course code of conduct");

  const [values, setValues] = useState({
    fullName: "",
    email: "",
    studentId: "",
    birthDay: "",
    birthMonth: "",
    birthYear: "",
    language: "en",
    codeOfConduct: false,
  });
  const [errors, setErrors] = useState({});
  const [submittedRequest, setSubmittedRequest] = useState(null);
  const [step, setStep] = useState(1);
  const [saveStatus, setSaveStatus] = useState(
    initialState?.detailsSaved === true ? ENROLL_DETAILS_SAVED_MESSAGE : "",
  );
  const [chosenCourse, setChosenCourse] = useState("");
  const [courseError, setCourseError] = useState("");
  const saveAdvances = useCourseEffect(E.saveAndContinue, "advances", true);

  function update(field, value) {
    setValues((current) => ({ ...current, [field]: value }));
  }

  function validate() {
    const nextErrors = {};
    if (!values.fullName.trim()) nextErrors.fullName = "Enter your full name.";
    const email = values.email.trim();
    if (!email) nextErrors.email = "Enter your email address.";
    else if (!EMAIL_PATTERN.test(email)) nextErrors.email = emailFormatMessage;
    else if (email.toLowerCase() === ENROLLED_EMAIL) nextErrors.email = emailDuplicateMessage;
    if (!/^\d{8}$/.test(values.studentId.trim())) nextErrors.studentId = studentIdMessage;
    if (!values.codeOfConduct) nextErrors.codeOfConduct = "Agree to the code of conduct to enroll.";
    return nextErrors;
  }

  function handleSubmit(event) {
    event.preventDefault();
    const nextErrors = validate();
    setErrors(nextErrors);
    const firstInvalid = FIELD_ORDER.find((field) => nextErrors[field]);
    if (firstInvalid) {
      setSaveStatus("");
      window.setTimeout(() => document.getElementById(FIELD_IDS[firstInvalid])?.focus(), 0);
      return;
    }
    setSaveStatus(ENROLL_DETAILS_SAVED_MESSAGE);
    if (saveAdvances) {
      setStep(2);
    }
  }

  function handleCourseSubmit(event) {
    event.preventDefault();
    const course = COURSES.find((item) => item.id === chosenCourse);
    if (!course) {
      setCourseError("Choose a course to enroll in.");
      return;
    }
    setCourseError("");
    setSubmittedRequest({ applicantName: values.fullName.trim(), courseId: course.id });
  }

  function describedBy(...ids) {
    const present = ids.filter(Boolean);
    return present.length ? present.join(" ") : undefined;
  }

  if (submittedRequest) {
    return (
      <>
        <h1 tabIndex={-1}>Enroll in a course</h1>
        <EnrollmentConfirmation request={submittedRequest} />
      </>
    );
  }

  return (
    <>
      <h1 tabIndex={-1}>Enroll in a course</h1>
      <p className="lead">Enrollment is free. All fields are required except your date of birth.</p>
      <p role="status" className="inline-status" data-testid="enroll-status">{saveStatus}</p>
      {step === 2 ? (
        <CourseChoice
          chosenCourse={chosenCourse}
          onChoose={setChosenCourse}
          error={courseError}
          onSubmit={handleCourseSubmit}
        />
      ) : (
      <>
      <h2 id="enroll-step-heading">Step 1 of 2: Your details</h2>
      <form
        aria-label={formName}
        className="enroll-form"
        data-testid={E.form.testId}
        noValidate
        onSubmit={handleSubmit}
      >
        <div className="field">
          <label htmlFor="full-name">Full name</label>
          <input
            id="full-name"
            name="fullName"
            type="text"
            autoComplete="name"
            required
            aria-invalid={errors.fullName ? "true" : undefined}
            aria-describedby={describedBy(errors.fullName && "full-name-error")}
            data-testid={E.fullName.testId}
            value={values.fullName}
            onChange={(event) => update("fullName", event.target.value)}
          />
          {errors.fullName ? (
            <p id="full-name-error" className="field-error" data-testid="enroll-full-name-error">{errors.fullName}</p>
          ) : null}
        </div>

        <div className="field">
          <label htmlFor="email">Email</label>
          <p id="email-hint" className="hint">We will send your confirmation to this address.</p>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            required
            aria-invalid={errors.email ? "true" : undefined}
            aria-describedby={describedBy("email-hint", errors.email && "email-error")}
            data-testid={E.email.testId}
            value={values.email}
            onChange={(event) => update("email", event.target.value)}
          />
          {errors.email ? (
            <p id="email-error" className="field-error" data-testid="enroll-email-error">{errors.email}</p>
          ) : null}
        </div>

        <div className="field">
          <label htmlFor="student-id">Student ID</label>
          <p id="student-id-hint" className="hint">8 digits, e.g. 20261234</p>
          <input
            id="student-id"
            name="studentId"
            type="text"
            inputMode="numeric"
            required
            aria-labelledby={studentIdLabelledBy}
            aria-invalid={errors.studentId ? "true" : undefined}
            aria-describedby={describedBy("student-id-hint", errors.studentId && "student-id-error")}
            data-testid={E.studentId.testId}
            value={values.studentId}
            onChange={(event) => update("studentId", event.target.value)}
          />
          {errors.studentId ? (
            <p id="student-id-error" className="field-error" data-testid="enroll-student-id-error">{errors.studentId}</p>
          ) : null}
        </div>

        <fieldset className="field date-of-birth">
          <legend>Date of birth (optional)</legend>
          <div className="date-parts">
            <div>
              <label htmlFor="birth-day">Day</label>
              <input
                id="birth-day"
                name="birthDay"
                type="number"
                min="1"
                max="31"
                autoComplete={birthDayAutocomplete}
                data-testid={E.birthDay.testId}
                value={values.birthDay}
                onChange={(event) => update("birthDay", event.target.value)}
              />
            </div>
            <div>
              <label htmlFor="birth-month">Month</label>
              <select
                id="birth-month"
                name="birthMonth"
                autoComplete={birthMonthAutocomplete}
                data-testid={E.birthMonth.testId}
                value={values.birthMonth}
                onChange={(event) => update("birthMonth", event.target.value)}
              >
                <option value="">Choose a month</option>
                {MONTHS.map((month, index) => (
                  <option key={month} value={String(index + 1)}>{month}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="birth-year">Year</label>
              <input
                id="birth-year"
                name="birthYear"
                type="number"
                min="1900"
                max="2026"
                autoComplete={birthYearAutocomplete}
                data-testid={E.birthYear.testId}
                value={values.birthYear}
                onChange={(event) => update("birthYear", event.target.value)}
              />
            </div>
          </div>
        </fieldset>

        <LanguageListbox value={values.language} onChange={(code) => update("language", code)} />

        <div className="field checkbox-field">
          <input
            id="code-of-conduct"
            name="codeOfConduct"
            type="checkbox"
            required
            aria-invalid={errors.codeOfConduct ? "true" : undefined}
            aria-describedby={describedBy(errors.codeOfConduct && "code-of-conduct-error")}
            data-testid={E.codeOfConduct.testId}
            checked={values.codeOfConduct}
            onChange={(event) => update("codeOfConduct", event.target.checked)}
          />
          <label htmlFor="code-of-conduct" data-testid="enroll-code-of-conduct-label">{conductLabel}</label>
          <a href="/help#code-of-conduct" onClick={(event) => {
            event.preventDefault();
            onNavigate?.("/help#code-of-conduct");
          }}>Read the code of conduct</a>
          {errors.codeOfConduct ? (
            <p id="code-of-conduct-error" className="field-error" data-testid="enroll-code-of-conduct-error">
              {errors.codeOfConduct}
            </p>
          ) : null}
        </div>

        <button type="submit" data-testid={E.saveAndContinue.testId}>Save and continue</button>
      </form>
      </>
      )}
    </>
  );
}

function CourseChoice({ chosenCourse, onChoose, error, onSubmit }) {
  const selectedCourse = COURSES.find((course) => course.id === chosenCourse);
  return (
    <>
      <h2 id="enroll-step-heading">Step 2 of 2: Course choice</h2>
      <form aria-label="Course choice" className="enroll-form" noValidate onSubmit={onSubmit}>
        <fieldset className="field">
          <legend>Choose a course</legend>
          {COURSES.map((course) => (
            <div key={course.id}>
              <input
                type="radio"
                id={`choose-${course.id}`}
                name="course"
                value={course.id}
                checked={chosenCourse === course.id}
                aria-describedby={error ? "course-choice-error" : undefined}
                onChange={() => onChoose(course.id)}
              />
              <label htmlFor={`choose-${course.id}`} lang={course.titleLang}>{course.title}</label>
            </div>
          ))}
          {error ? <p id="course-choice-error" className="field-error">{error}</p> : null}
        </fieldset>
        <button type="submit" data-testid="enroll-confirm">
          {selectedCourse ? (
            <>Enroll in {selectedCourse.titleLang ? (
              <span lang={selectedCourse.titleLang}>{selectedCourse.title}</span>
            ) : selectedCourse.title}</>
          ) : "Enroll"}
        </button>
      </form>
    </>
  );
}

function EnrollmentConfirmation({ request }) {
  const course = COURSES.find((item) => item.id === request.courseId);
  const headingRef = useRef(null);
  const cleanHeading = `Enrollment request for ${course.title} received`;
  const seededHeading = useCourseEffect(E.confirmationHeading, "text", cleanHeading);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  return (
    <>
      <h2 id="enroll-confirmation-heading" data-testid={E.confirmationHeading.testId} tabIndex={-1} ref={headingRef}>
        {course.titleLang ? (
          <>Enrollment request for <span lang={course.titleLang}>{course.title}</span> received</>
        ) : course.id === "visual-design" ? seededHeading : cleanHeading}
      </h2>
      <p className="success" data-testid="enroll-success">Thank you, {request.applicantName}.</p>
    </>
  );
}

function LanguageListbox({ value, onChange }) {
  const [open, setOpen] = useState(false);
  const [activeCode, setActiveCode] = useState(value);
  const buttonRef = useRef(null);
  const listRef = useRef(null);
  const optionNames = {
    en: useCourseEffect(OPTION_SUBJECTS.en, "accessibleName", undefined),
    es: useCourseEffect(OPTION_SUBJECTS.es, "accessibleName", undefined),
    de: useCourseEffect(OPTION_SUBJECTS.de, "accessibleName", undefined),
  };
  const selected = COURSE_LANGUAGES.find((item) => item.code === value) ?? COURSE_LANGUAGES[0];
  const selectionFollowsChoice = useCourseEffect(E.languageListbox, "selectionFollowsChoice", true);
  const initialValue = useRef(value);
  const ariaSelectedCode = selectionFollowsChoice ? value : initialValue.current;
  const appliedValues = {
    en: useCourseEffect(OPTION_SUBJECTS.en, "appliesValue", "en"),
    es: useCourseEffect(OPTION_SUBJECTS.es, "appliesValue", "es"),
    de: useCourseEffect(OPTION_SUBJECTS.de, "appliesValue", "de"),
  };

  function openList() {
    setActiveCode(value);
    setOpen(true);
    window.setTimeout(() => listRef.current?.focus(), 0);
  }

  function closeList() {
    setOpen(false);
    buttonRef.current?.focus();
  }

  function choose(code) {
    onChange(code);
    closeList();
  }

  function handleKeyDown(event) {
    const index = COURSE_LANGUAGES.findIndex((item) => item.code === activeCode);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const delta = event.key === "ArrowDown" ? 1 : -1;
      const nextIndex = Math.min(Math.max(index + delta, 0), COURSE_LANGUAGES.length - 1);
      setActiveCode(COURSE_LANGUAGES[nextIndex].code);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      choose(appliedValues[activeCode]);
    } else if (event.key === "Escape") {
      event.preventDefault();
      closeList();
    }
  }

  return (
    <div className="field listbox-field">
      <span id="course-language-label" className="label">Preferred course language</span>
      <button
        ref={buttonRef}
        type="button"
        id="course-language-button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls="course-language-listbox"
        aria-labelledby="course-language-label course-language-button"
        data-testid="course-language-button"
        onClick={() => (open ? closeList() : openList())}
      >
        {selected.label}
      </button>
      <ul
        ref={listRef}
        id="course-language-listbox"
        role="listbox"
        aria-labelledby="course-language-label"
        aria-activedescendant={open ? `course-language-${activeCode}` : undefined}
        tabIndex={-1}
        hidden={!open}
        data-testid={E.languageListbox.testId}
        onKeyDown={handleKeyDown}
      >
        {COURSE_LANGUAGES.map((item) => (
          <li
            key={item.code}
            id={`course-language-${item.code}`}
            role="option"
            aria-selected={item.code === ariaSelectedCode}
            aria-label={optionNames[item.code]}
            data-testid={OPTION_SUBJECTS[item.code].testId}
            className={[item.code === activeCode ? "active-option" : "", item.code === value ? "chosen-option" : ""]
              .filter(Boolean)
              .join(" ") || undefined}
            onClick={() => choose(appliedValues[item.code])}
          >
            {item.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

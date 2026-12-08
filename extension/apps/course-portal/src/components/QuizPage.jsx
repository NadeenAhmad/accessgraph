import { useState } from "react";
import { AppLink } from "./AppLink.jsx";

export function QuizPage({ onNavigate }) {
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState("");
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
            <span aria-current="page">Module 1 quiz</span>
          </li>
        </ol>
      </nav>
      <h1 tabIndex={-1}>Module 1 quiz</h1>
      <p className="lead">Question 1 of 3. The quiz takes about ten minutes.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setFeedback(answer ? "Answer saved." : "Choose an answer to continue.");
        }}
      >
        <fieldset>
          <legend>Where should the vertical axis of a bar chart start?</legend>
          {["At zero", "At the smallest value", "At the largest value"].map((option, index) => (
            <div key={option}>
              <input
                type="radio"
                id={`quiz-option-${index + 1}`}
                name="quiz-question-1"
                value={option}
                checked={answer === option}
                onChange={() => setAnswer(option)}
              />
              <label htmlFor={`quiz-option-${index + 1}`}>{option}</label>
            </div>
          ))}
        </fieldset>
        <button type="submit">Save answer</button>
        <p className="form-message">{feedback}</p>
      </form>
    </>
  );
}

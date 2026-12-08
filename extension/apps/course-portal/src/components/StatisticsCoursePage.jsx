import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { AppLink } from "./AppLink.jsx";

const T = COURSE_SUBJECTS.statistics;

export function StatisticsCoursePage({ onNavigate }) {
  const bannerAlt = useCourseEffect(T.banner, "alt", "Statistics for Research course banner");
  return (
    <>
      <nav aria-label="Breadcrumb" className="breadcrumb">
        <ol>
          <li>
            <AppLink to="/catalog" onNavigate={onNavigate}>Catalogue</AppLink>
          </li>
          <li>
            <span aria-current="page">Statistics for Research</span>
          </li>
        </ol>
      </nav>
      <img
        className="banner"
        src="/images/statistics-banner.svg"
        alt={bannerAlt}
        width="960"
        height="200"
        data-testid={T.banner.testId}
      />
      <h1 tabIndex={-1}>Statistics for Research</h1>
      <p className="lead">
        Design studies, test hypotheses and report statistical results with confidence. Taught by Daniel Weber.
        Starts 17 August 2026.
      </p>
      <section aria-labelledby="stats-topics-heading">
        <h2 id="stats-topics-heading">What you will learn</h2>
        <ul>
          <li>Planning a study and choosing a sample size</li>
          <li>Hypothesis tests and confidence intervals</li>
          <li>Reporting results in tables and charts</li>
        </ul>
      </section>
    </>
  );
}

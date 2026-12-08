import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";

const H = COURSE_SUBJECTS.help;

export function HelpPage() {
  const deadlineHeading = useCourseEffect(H.faqDeadlineHeading, "text", "When is the enrollment deadline?");
  const screenshotAlt = useCourseEffect(H.screenshot, "alt", "Screenshot of the enrollment form");
  const emailHref = useCourseEffect(H.emailSupport, "href", "mailto:support@halden.example");
  return (
    <>
      <h1 tabIndex={-1}>Help</h1>
      <p className="lead">Answers to common questions about courses, enrollment and support.</p>

      <section aria-labelledby="faq-heading">
        <h2 id="faq-heading">Frequently asked questions</h2>
        <h3 data-testid={H.faqDeadlineHeading.testId}>{deadlineHeading}</h3>
        <p data-testid="faq-deadline-answer">
          Enrollment for the autumn term closes on 31 August 2026. Requests that arrive after the deadline are
          reviewed by the course team.
        </p>
        <h3>Can I download lessons?</h3>
        <p>Yes. On a course page, select the lessons you want to download for offline use.</p>
      </section>

      <section aria-labelledby="how-to-enroll-heading">
        <h2 id="how-to-enroll-heading">How to enroll</h2>
        <p>
          Open the Enroll page, fill in your full name, email, student ID and date of birth, choose a course
          language and agree to the code of conduct.
        </p>
        <figure>
          <img
            src="/images/enrollment-form-screenshot.svg"
            alt={screenshotAlt}
            width="480"
            height="360"
            data-testid={H.screenshot.testId}
          />
        </figure>
      </section>

      <section aria-labelledby="code-of-conduct" className="conduct">
        <h2 id="code-of-conduct" tabIndex={-1}>Code of conduct</h2>
        <p>Treat other learners and staff with respect, submit your own work and keep shared materials private.</p>
      </section>

      <section aria-labelledby="contact-heading">
        <h2 id="contact-heading">Contact support</h2>
        <ul className="contact-links">
          <li>
            <a href={emailHref} data-testid={H.emailSupport.testId}>Email support</a>
          </li>
          <li>
            <a href="tel:+497115550100" data-testid={H.phoneSupport.testId}>Call support: +49 711 555 0100</a>
          </li>
        </ul>
      </section>
    </>
  );
}

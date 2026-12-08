import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { AppLink } from "./AppLink.jsx";

const T = COURSE_SUBJECTS.spanish;

export function SpanishCoursePage({ onNavigate }) {
  const sentenceLang = useCourseEffect(T.exampleSentence, "lang", "es");
  const termLang = useCourseEffect(T.vocabLibraryTerm, "lang", "es");
  const glossLang = useCourseEffect(T.vocabLibraryGloss, "lang", undefined);
  return (
    <>
      <nav aria-label="Breadcrumb" className="breadcrumb">
        <ol>
          <li>
            <AppLink to="/catalog" onNavigate={onNavigate}>Catalogue</AppLink>
          </li>
          <li>
            <span aria-current="page">Conversational Spanish</span>
          </li>
        </ol>
      </nav>
      <h1 tabIndex={-1} lang="es">Español conversacional A1</h1>
      <p className="lead">
        A conversational Spanish course for complete beginners. You will practise greetings, asking for directions
        and talking about your studies. Taught by Carmen Ruiz. Starts 2 November 2026.
      </p>

      <section aria-labelledby="example-heading">
        <h2 id="example-heading">Example from the first unit</h2>
        <p>
          You will learn to ask where places are on campus. For example,{" "}
          <q lang={sentenceLang} data-testid={T.exampleSentence.testId}>¿Dónde está la biblioteca?</q> means
          &ldquo;Where is the library?&rdquo;
        </p>
      </section>

      <section aria-labelledby="vocabulary-heading">
        <h2 id="vocabulary-heading">Key vocabulary</h2>
        <ul className="vocabulary">
          <li>
            <span lang={termLang} data-testid={T.vocabLibraryTerm.testId}>la biblioteca</span>:{" "}
            <span lang={glossLang} data-testid={T.vocabLibraryGloss.testId}>the library</span>
          </li>
          <li>
            <span lang="es">el horario</span>: <span>the timetable</span>
          </li>
          <li>
            <span lang="es">la tarea</span>: <span>the homework</span>
          </li>
        </ul>
      </section>

      <p>
        <AppLink to="/course/spanish/intro" onNavigate={onNavigate} data-testid="spanish-intro-link">
          Read the course introduction (in Spanish)
        </AppLink>
      </p>
    </>
  );
}

export function SpanishIntroPage({ onNavigate }) {
  const sayingLang = useCourseEffect(T.introEnglishSaying, "lang", "en");
  return (
    <>
      <h1 tabIndex={-1}>Introducción al curso</h1>
      <p>
        Bienvenidos al curso de español conversacional. En esta primera unidad aprenderás a saludar, a presentarte y
        a preguntar dónde están los lugares del campus.
      </p>
      <p>
        Cada semana hay una clase en directo y ejercicios cortos. Si tienes preguntas, escribe a tu profesora, Carmen
        Ruiz.
      </p>
      <p>
        Como dice un refrán inglés, <q lang={sayingLang} data-testid={T.introEnglishSaying.testId}>Practice makes perfect</q>:
        practica un poco cada día.
      </p>
      <p>
        <AppLink to="/course/spanish" onNavigate={onNavigate}>Volver a la página del curso</AppLink>
      </p>
    </>
  );
}

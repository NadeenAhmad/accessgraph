import { AppLink } from "./AppLink.jsx";

export function VisualDesignCoursePage({ onNavigate }) {
  return (
    <>
      <nav aria-label="Breadcrumb" className="breadcrumb">
        <ol>
          <li>
            <AppLink to="/catalog" onNavigate={onNavigate}>Catalogue</AppLink>
          </li>
          <li>
            <span aria-current="page">Visual Design Foundations</span>
          </li>
        </ol>
      </nav>
      <h1 tabIndex={-1}>Visual Design Foundations</h1>
      <p className="lead">
        Learn layout, colour and typography basics for clear visual communication. Taught by Lena Fischer. Starts 5
        October 2026.
      </p>
      <section aria-labelledby="design-topics-heading">
        <h2 id="design-topics-heading">What you will learn</h2>
        <ul>
          <li>Grids, alignment and white space</li>
          <li>Colour contrast and palettes</li>
          <li>Choosing and pairing typefaces</li>
        </ul>
      </section>
    </>
  );
}

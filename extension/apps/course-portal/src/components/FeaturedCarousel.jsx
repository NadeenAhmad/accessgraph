import { useRef, useState } from "react";
import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { FEATURED_SLIDES } from "../data/content.js";

const C = COURSE_SUBJECTS.catalog;
const TAB_SUBJECTS = [C.carouselTab1, C.carouselTab2, C.carouselTab3];

export function FeaturedCarousel() {
  const [current, setCurrent] = useState(0);
  const tabRefs = useRef([]);
  const count = FEATURED_SLIDES.length;
  const previousName = useCourseEffect(C.carouselPrevious, "accessibleName", "Previous slide");
  const nextName = useCourseEffect(C.carouselNext, "accessibleName", "Next slide");
  const tabNames = [
    useCourseEffect(TAB_SUBJECTS[0], "accessibleName", cleanTabName(0)),
    useCourseEffect(TAB_SUBJECTS[1], "accessibleName", cleanTabName(1)),
    useCourseEffect(TAB_SUBJECTS[2], "accessibleName", cleanTabName(2)),
  ];

  function handleTabKeyDown(event, index) {
    let nextIndex = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % count;
    if (event.key === "ArrowLeft") nextIndex = (index - 1 + count) % count;
    if (nextIndex === null) return;
    event.preventDefault();
    setCurrent(nextIndex);
    tabRefs.current[nextIndex]?.focus();
  }

  return (
    <section
      className="carousel"
      aria-roledescription="carousel"
      aria-labelledby="featured-heading"
      data-testid="featured-carousel"
    >
      <h2 id="featured-heading">Featured courses</h2>
      {FEATURED_SLIDES.map((slide, index) => (
        <div
          key={slide.courseId}
          id={`featured-slide-${index + 1}`}
          role="tabpanel"
          aria-roledescription="slide"
          aria-labelledby={`carousel-tab-${index + 1}`}
          className="carousel-slide"
          hidden={index !== current}
        >
          <h3>{slide.title}</h3>
          <p>{slide.blurb}</p>
        </div>
      ))}
      <div className="carousel-controls">
        <button
          type="button"
          className="icon-button"
          aria-label={previousName}
          data-testid={C.carouselPrevious.testId}
          onClick={() => setCurrent((index) => (index - 1 + count) % count)}
        >
          <ArrowIcon direction="left" />
        </button>
        <div role="tablist" aria-label="Featured course slides" className="carousel-tabs">
          {FEATURED_SLIDES.map((slide, index) => (
            <button
              key={slide.courseId}
              ref={(node) => {
                tabRefs.current[index] = node;
              }}
              type="button"
              role="tab"
              id={`carousel-tab-${index + 1}`}
              aria-selected={index === current}
              aria-controls={`featured-slide-${index + 1}`}
              aria-label={tabNames[index]}
              tabIndex={index === current ? 0 : -1}
              data-testid={TAB_SUBJECTS[index].testId}
              onClick={() => setCurrent(index)}
              onKeyDown={(event) => handleTabKeyDown(event, index)}
            >
              {index + 1}
            </button>
          ))}
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label={nextName}
          data-testid={C.carouselNext.testId}
          onClick={() => setCurrent((index) => (index + 1) % count)}
        >
          <ArrowIcon direction="right" />
        </button>
      </div>
    </section>
  );
}

function cleanTabName(index) {
  return `Slide ${index + 1} of ${FEATURED_SLIDES.length}: ${FEATURED_SLIDES[index].title}`;
}

function ArrowIcon({ direction }) {
  const points = direction === "left" ? "15,4 7,12 15,20" : "9,4 17,12 9,20";
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="3" />
    </svg>
  );
}

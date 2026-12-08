import { useRef, useState } from "react";
import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { COURSE_CATEGORIES, COURSES, SORT_OPTIONS, sortCourses } from "../data/content.js";
import { AppLink } from "./AppLink.jsx";
import { FeaturedCarousel } from "./FeaturedCarousel.jsx";

const C = COURSE_SUBJECTS.catalog;
const SORT_SUBJECTS = { newest: C.sortNewest, rating: C.sortRating, title: C.sortTitle };
const CARD_HEADING_SUBJECTS = {
  "data-analysis": C.cardHeadingDataAnalysis,
  "visual-design": C.cardHeadingVisualDesign,
  statistics: C.cardHeadingStatistics,
  spanish: C.cardHeadingSpanish,
};

export function CatalogPage({ onNavigate, category = null }) {
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [sortKey, setSortKey] = useState("title");
  const [sortLabel, setSortLabel] = useState("A–Z");
  const searchName = useCourseEffect(C.search, "accessibleName", "Course search");

  const normalizedQuery = appliedQuery.trim().toLowerCase();
  const courses = sortCourses(COURSES, sortKey).filter(
    (course) =>
      (!category || course.category === category) &&
      (!normalizedQuery ||
      course.title.toLowerCase().includes(normalizedQuery) ||
      course.description.toLowerCase().includes(normalizedQuery)),
  );

  return (
    <>
      <h1 tabIndex={-1}>Course catalogue</h1>
      <p className="lead">Browse the courses Halden Academy offers this year.</p>

      <form
        role="search"
        aria-label={searchName}
        className="course-search"
        data-testid={C.search.testId}
        onSubmit={(event) => {
          event.preventDefault();
          setAppliedQuery(query);
        }}
      >
        <label htmlFor="course-search-input">Search courses</label>
        <input
          id="course-search-input"
          name="q"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <button type="submit">Search</button>
      </form>

      <FeaturedCarousel />

      <section aria-labelledby="all-courses-heading" className="all-courses">
        <h2 id="all-courses-heading">All courses</h2>
        <CategoryFilters category={category} onNavigate={onNavigate} />
        <SortMenu
          sortLabel={sortLabel}
          onSort={(nextKey, label) => {
            setSortKey(nextKey);
            setSortLabel(label);
          }}
        />
        <ul className="course-list">
          {courses.map((course) => (
            <li key={course.id}>
              <CourseCard course={course} onNavigate={onNavigate} />
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function CategoryFilters({ category, onNavigate }) {
  const designTarget = useCourseEffect(C.categoryDesign, "activationTargetRoute", "/catalog?category=design");
  const links = [
    { key: null, label: "All categories", href: "/catalog", testId: "category-link-all" },
    ...COURSE_CATEGORIES.map((item) => ({
      key: item.key,
      label: item.label,
      href: `/catalog?category=${item.key}`,
      testId: `category-link-${item.key}`,
    })),
  ];
  return (
    <nav aria-label="Course categories" className="category-filters">
      <ul>
        {links.map((item) => (
          <li key={item.testId}>
            <AppLink
              to={item.href}
              activationTarget={item.key === "design" ? designTarget : item.href}
              onNavigate={onNavigate}
              aria-current={category === item.key ? "true" : undefined}
              data-testid={item.testId}
            >
              {item.label}
            </AppLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function CourseCard({ course, onNavigate }) {
  const headingSubject = CARD_HEADING_SUBJECTS[course.id];
  const headingText = useCourseEffect(headingSubject, "text", course.title);
  const statisticsTarget = useCourseEffect(C.cardLinkStatistics, "activationTargetRoute", "/course/statistics");
  const activationTarget = course.id === "statistics" ? statisticsTarget : course.path;
  return (
    <article className="course-card" data-testid={`course-card-${course.id}`}>
      <h3 data-testid={headingSubject.testId} lang={course.titleLang}>
        {headingText}
      </h3>
      <img src={course.thumbnail} alt="" width="240" height="120" />
      <p>{course.description}</p>
      <dl className="course-facts">
        <div>
          <dt>Instructor</dt>
          <dd>{course.instructor}</dd>
        </div>
        <div>
          <dt>Start date</dt>
          <dd>
            <time dateTime={course.startDate}>{course.startLabel}</time>
          </dd>
        </div>
        <div>
          <dt>Rating</dt>
          <dd>{course.rating.toFixed(1)} out of 5</dd>
        </div>
      </dl>
      {course.path ? (
        <AppLink
          to={course.path}
          activationTarget={activationTarget}
          onNavigate={onNavigate}
          data-testid={`course-link-${course.id}`}
        >
          View <span lang={course.titleLang}>{course.title}</span>
        </AppLink>
      ) : (
        <p className="card-note">Course page available from 1 September 2026.</p>
      )}
    </article>
  );
}

function SortMenu({ sortLabel, onSort }) {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef(null);
  const itemRefs = useRef([]);
  const newestKey = useCourseEffect(C.sortNewest, "sortKey", "newest");
  const ratingKey = useCourseEffect(C.sortRating, "sortKey", "rating");
  const titleKey = useCourseEffect(C.sortTitle, "sortKey", "title");
  const ariaExpanded = useCourseEffect(C.sortButton, "ariaExpanded", open);
  const resolvedKeys = { newest: newestKey, rating: ratingKey, title: titleKey };

  function openMenu() {
    setOpen(true);
    window.setTimeout(() => itemRefs.current[0]?.focus(), 0);
  }

  function closeMenu() {
    setOpen(false);
    buttonRef.current?.focus();
  }

  function choose(option) {
    onSort(resolvedKeys[option.key], option.label);
    closeMenu();
  }

  function handleItemKeyDown(event, index, option) {
    const count = SORT_OPTIONS.length;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      itemRefs.current[(index + 1) % count]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      itemRefs.current[(index - 1 + count) % count]?.focus();
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      choose(option);
    } else if (event.key === "Escape") {
      event.preventDefault();
      closeMenu();
    }
  }

  return (
    <div className="sort-menu">
      <button
        ref={buttonRef}
        type="button"
        id="sort-menu-button"
        data-testid={C.sortButton.testId}
        aria-haspopup="menu"
        aria-expanded={ariaExpanded}
        aria-controls="sort-menu"
        onClick={() => (open ? closeMenu() : openMenu())}
      >
        Sort courses
      </button>
      <ul role="menu" id="sort-menu" aria-labelledby="sort-menu-button" hidden={!open}>
        {SORT_OPTIONS.map((option, index) => (
          <li
            key={option.key}
            role="menuitem"
            tabIndex={-1}
            data-testid={SORT_SUBJECTS[option.key].testId}
            ref={(node) => {
              itemRefs.current[index] = node;
            }}
            onClick={() => choose(option)}
            onKeyDown={(event) => handleItemKeyDown(event, index, option)}
          >
            {option.label}
          </li>
        ))}
      </ul>
      <p className="sort-summary">Sorted by: {sortLabel}</p>
    </div>
  );
}

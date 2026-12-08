import { COURSES } from "../data/content.js";
import { AppLink } from "./AppLink.jsx";

export function MyCoursesPage({ onNavigate, enrolledCourseIds }) {
  const enrolled = COURSES.filter((course) => enrolledCourseIds.includes(course.id));
  return (
    <>
      <h1 tabIndex={-1}>My courses</h1>
      <section aria-labelledby="enrolled-heading">
        <h2 id="enrolled-heading">Enrolled courses</h2>
        {enrolled.length ? (
          <ul data-testid="enrolled-courses">
            {enrolled.map((course) => (
              <li key={course.id} data-testid={`enrolled-course-${course.id}`}>
                <AppLink to={course.path} onNavigate={onNavigate}>{course.title}</AppLink> (starts {course.startLabel})
              </li>
            ))}
          </ul>
        ) : (
          <p>You are not enrolled in any courses.</p>
        )}
      </section>
    </>
  );
}

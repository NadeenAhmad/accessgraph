import { COURSE_CLEAN_PROFILE } from "../benchmark/profiles.js";

export const COURSE_CLEAN_INITIAL_STATE_GLOBAL =
  "__ACCESSGRAPH_COURSE_PORTAL_CLEAN_INITIAL_STATE__";
export const COURSE_RESOLVED_CLEAN_INITIAL_STATE_GLOBAL =
  "__ACCESSGRAPH_COURSE_PORTAL_RESOLVED_CLEAN_INITIAL_STATE__";

const SUPPORTED_ROUTE = "/enroll";

function requireExactKeys(value, expected, label) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${label} must be an object`);
  }
  const actual = Object.keys(value).sort();
  const wanted = [...expected].sort();
  if (actual.length !== wanted.length || actual.some((key, index) => key !== wanted[index])) {
    throw new Error(`${label} must contain exactly: ${wanted.join(", ")}`);
  }
}

export function getRequestedCourseCleanInitialState() {
  if (typeof window === "undefined") {
    return null;
  }
  return window[COURSE_CLEAN_INITIAL_STATE_GLOBAL] ?? null;
}

export function resolveCourseCleanInitialState(
  profileId,
  requested = getRequestedCourseCleanInitialState(),
) {
  if (requested === null || requested === undefined) {
    return null;
  }
  if (profileId !== COURSE_CLEAN_PROFILE) {
    throw new Error("Course clean initial state requires the course-portal-clean profile");
  }

  requireExactKeys(requested, ["route", "enroll"], "Course clean initial state");
  if (requested.route !== SUPPORTED_ROUTE) {
    throw new Error(`Unsupported Course clean initial-state route: ${String(requested.route)}`);
  }
  requireExactKeys(requested.enroll, ["detailsSaved"], "Enrollment clean initial state");
  if (requested.enroll.detailsSaved !== true) {
    throw new Error("Enrollment detailsSaved must be true");
  }

  return Object.freeze({
    route: SUPPORTED_ROUTE,
    enroll: Object.freeze({ detailsSaved: true }),
  });
}

export function publishResolvedCourseCleanInitialState(value) {
  if (typeof window !== "undefined") {
    window[COURSE_RESOLVED_CLEAN_INITIAL_STATE_GLOBAL] = value;
  }
}
